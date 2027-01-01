"""Khiếu nại, góp ý: ghi, giao người, ý kiến bác sĩ, đền bù, đóng phiếu, nhắc quá hạn, thống kê. Mọi luật ở đây.

Tình trạng chăm sóc 'khieu_nai' của khách đi theo phiếu: có phiếu đang mở thì bật, đóng hết thì trả về như cũ."""
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

from django.db import transaction
from django.db.models import Count, F, Q
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.audit.services import log
from apps.cauhinh.codes import next_code
from apps.cauhinh.services import catalog_items, catalog_name, get_setting
from apps.chat.notifications import notify_event, send_notification
from apps.duyet import services as duyet
from apps.quyen.services import can, customer_in_scope, customer_q, scope

from .models import Complaint, ComplaintLog, ComplaintOffer, Customer

FLOW = 'complaint'
LEVELS, VERDICTS, KINDS = dict(Complaint.LEVELS), dict(Complaint.VERDICTS), dict(Complaint.KINDS)
DAYS = {'nang': 'complaint.days_severe', 'vua': 'complaint.days_mid', 'nhe': 'complaint.days_light'}
REMIND = 'Hỏi lại khách về khiếu nại lần trước'


def bad(msg):
    raise ValidationError({'detail': msg})


def money(n):
    return f'{int(n):,}'.replace(',', '.') + 'đ'


def text(d, key, most=2000):
    return str(d.get(key) or '').strip()[:most]


def num(v):
    return int(v) if str(v or '').isdigit() and len(str(v)) < 15 else None


# ---- ai xem, ai làm ----
def visible(user):
    sc = scope(user, 'complaints.read')
    if sc is None:
        raise PermissionDenied('Bạn không có quyền xem khiếu nại.')
    qs = Complaint.objects.filter(deleted_at__isnull=True)
    if sc in ('all', 'team'):
        return qs
    q = Q(created_by=user) | Q(assignee=user) | Q(doctor=user)
    if can(user, 'complaints.opinion'):
        q |= Q(need_doctor=True, doctor__isnull=True)
    return qs.filter(q)


def get(user, pk, lock=False):
    """lock: gọi trong transaction, chạm ghi trước rồi mới đọc."""
    if lock:
        Complaint.objects.filter(pk=pk).update(updated_at=timezone.now())
    c = visible(user).select_related('customer', 'appointment__service', 'appointment__bs_dieu_tri', 'appointment__doctor', 'appointment__ktv', 'assignee', 'doctor', 'created_by', 'closed_by').filter(pk=pk).first()
    if c is None:
        raise PermissionDenied('Phiếu này không còn, hoặc ngoài phạm vi bạn được xem.')
    return c


def handles(user, c):
    return c.assignee_id == user.pk or can(user, 'complaints.assign')


def edits(user, c):
    return handles(user, c) or (c.created_by_id == user.pk and c.assignee_id is None)


def need(ok, msg='Việc này do người phụ trách phiếu hoặc Lead CSKH làm.'):
    if not ok:
        raise PermissionDenied(msg)


def opens(c):
    if c.status == 'xong':
        bad('Phiếu đã đóng. Mở lại rồi mới sửa được.')


def handlers():
    """Người được giao phiếu: CSKH, Lead CSKH, Quản lý."""
    from django.contrib.auth import get_user_model
    return get_user_model().objects.filter(role__in=('CSKH', 'LEAD_CSKH', 'QUAN_LY'), is_active=True, is_slot=False).order_by('first_name', 'pk')


def doctors():
    from django.contrib.auth import get_user_model
    return get_user_model().objects.filter(role='BS', is_active=True, is_slot=False).order_by('first_name', 'pk')


# ---- đọc ----
def type_data(codes):
    return [i for i in catalog_items('complaint_type') if i.code in (codes or [])]


def service_names(a):
    if a is None:
        return []
    return [s.name for s in a.services.all()] or ([a.service.name] if a.service_id else [])


def people_of(a):
    return [u for u in (a.bs_dieu_tri or a.doctor, a.ktv) if u] if a else []


def offer_state(o):
    """(trạng thái, chữ). Tặng buổi và hoàn tiền đi theo phiếu gốc của nó."""
    src = o.adjustment or o.refund
    if src is None:
        return o.status, 'Đã dùng cho đơn ' + o.contract.contract_no if used(o) else o.get_status_display()
    st = src.status
    return ('pending' if st == 'pending' else 'rejected' if st in ('rejected', 'withdrawn') else 'approved'), src.get_status_display()


def used(o):
    return bool(o.contract_id) and not o.contract.is_deleted and o.contract.approval_status != 'cancelled'


def offers_of(c):
    return c.offers.select_related('adjustment__course__service', 'refund', 'contract', 'user')


def missing(c, offers=None):
    """Những việc còn thiếu thì chưa đóng được phiếu."""
    if c.kind == 'gop_y':
        return []
    offers = offers_of(c) if offers is None else offers
    return [t for t, on in (
        ('chưa giao người', not c.assignee_id), ('chưa chọn loại', not c.types), ('chưa ghi lần liên hệ khách', not c.contacted_at),
        ('chờ ý kiến bác sĩ', c.need_doctor and not c.opinion_at and get_setting('complaint.need_doctor')),
        ('đền bù chưa duyệt', any(offer_state(o)[0] == 'pending' for o in offers)),
        ('chưa ghi kết quả', not c.result.strip()), ('chưa chọn nguyên nhân', not c.cause and get_setting('complaint.need_cause'))) if on]


def who(u):
    return {'id': u.pk, 'name': u.display_name} if u else None


def row(c, nth=1, offers=None):
    a, now = c.appointment, timezone.now()
    return {
        'id': c.pk, 'code': c.code, 'kind': c.kind, 'customer': c.customer and {'id': c.customer_id, 'name': c.customer.full_name}, 'contact': c.contact, 'nth': nth,
        'content': c.content, 'types': [{'code': i.code, 'name': i.name} for i in type_data(c.types)], 'level': c.level, 'level_name': LEVELS[c.level], 'status': c.status, 'status_name': c.get_status_display(),
        'visit': a and {'id': a.pk, 'at': a.scheduled_at, 'services': service_names(a), 'people': [u.display_name for u in people_of(a)]}, 'channel': c.channel, 'channel_name': catalog_name('complaint_channel', c.channel) if c.channel else '',
        'received_at': c.received_at, 'due_at': c.due_at, 'late': c.status != 'xong' and bool(c.due_at) and c.due_at < now, 'closed_at': c.closed_at, 'contacted_at': c.contacted_at,
        'assignee': who(c.assignee), 'doctor': who(c.doctor), 'need_doctor': c.need_doctor, 'wait_doctor': c.need_doctor and not c.opinion_at, 'verdict': c.verdict, 'verdict_name': VERDICTS.get(c.verdict, ''), 'opinion': c.opinion,
        'missing': missing(c, offers) if c.status != 'xong' else [],
    }


def rows(qs):
    l = list(qs.select_related('customer', 'appointment__service', 'appointment__bs_dieu_tri', 'appointment__doctor', 'appointment__ktv', 'assignee', 'doctor').prefetch_related(
        'appointment__services', 'offers__adjustment', 'offers__refund', 'offers__contract')[:500])
    ids = defaultdict(list)
    for cid, pk in Complaint.objects.filter(customer__in={c.customer_id for c in l if c.customer_id}, kind='khieu_nai', deleted_at__isnull=True).order_by('pk').values_list('customer_id', 'pk'):
        ids[cid].append(pk)
    return [row(c, max(1, sum(x <= c.pk for x in ids[c.customer_id])), c.offers.all()) for c in l]


def offer_row(o, user):
    st, label = offer_state(o)
    what = f'{o.adjustment.change} buổi {o.adjustment.course.service.name}' if o.adjustment else f'{money(o.refund.amount)}, phiếu {o.refund.code}' if o.refund else f'{money(o.amount)}' + (f', {o.note}' if o.note else '')
    return {'id': o.pk, 'kind': o.kind, 'kind_name': o.get_kind_display(), 'what': what, 'state': st, 'status': label, 'close_note': o.close_note or (o.adjustment.close_note if o.adjustment else o.refund.close_note if o.refund else ''),
            'by': o.user.display_name if o.user else '', 'can_withdraw': o.kind == 'giam' and o.status == 'pending' and o.user_id == user.pk}


def detail(user, c, photos=None):
    full = handles(user, c) or scope(user, 'complaints.read') in ('all', 'team')
    offers = list(offers_of(c))
    nth = Complaint.objects.filter(customer=c.customer, kind='khieu_nai', deleted_at__isnull=True, pk__lte=c.pk).count() if c.customer_id else 1
    return {**row(c, nth, offers), 'type_codes': c.types, 'result': c.result, 'cause': c.cause, 'cause_name': catalog_name('complaint_cause', c.cause) if c.cause else '',
            'remind': c.remind, 'remind_text': c.remind_text, 'reminded_at': c.reminded_at, 'follow_on': c.follow_on, 'followed_at': c.followed_at, 'opinion_at': c.opinion_at,
            'by': who(c.created_by), 'phone': c.customer.phone if c.customer_id and handles(user, c) else '', 'offers': [offer_row(o, user) for o in offers] if full else None,
            'photos': photos or [], 'logs': [{'id': x.pk, 'at': x.at, 'who': x.user.display_name if x.user else 'Phần mềm', 'text': x.text, 'by_hand': x.by_hand} for x in c.logs.select_related('user')[:200]],
            'can': {'handle': handles(user, c), 'edit': edits(user, c), 'assign': can(user, 'complaints.assign'), 'opinion': may_opine(user, c), 'delete': can(user, 'complaints.delete'),
                    'sessions': can(user, 'sessions.adjust'), 'refund': can(user, 'refunds.create')}}


# ---- ghi dòng, báo ----
def note(c, user, words, by_hand=False):
    ComplaintLog.objects.create(complaint=c, user=user, text=words[:1000], by_hand=by_hand)


def name_of(c):
    return c.customer.full_name if c.customer_id else c.contact or 'Khách chưa có hồ sơ'


def tell(code, c, title, body='', people=(), actor=None):
    data = {'complaint_id': c.pk}
    people = [u for u in people if u is not None and (actor is None or u.pk != actor.pk)]
    transaction.on_commit(lambda: notify_event(code, title, body=body or c.content[:200], data=data, people=people))


def tell_new(c, actor):
    if c.kind == 'gop_y':
        return
    if c.level == 'nang':
        tell('complaint_severe', c, f'Khiếu nại nghiêm trọng {c.code}: {name_of(c)}')
    else:
        tell('complaint_new', c, f'Khiếu nại mới {c.code}: {name_of(c)}')


def ask_doctor(c, actor):
    if c.doctor_id and not c.opinion_at:
        tell('complaint_doctor', c, f'Cho ý kiến về khiếu nại {c.code}: {name_of(c)}', people=[c.doctor], actor=actor)


# ---- tình trạng chăm sóc đi theo phiếu ----
def sync_care(customer, user, before=None):
    if customer is None:
        return
    is_open = customer.complaints.filter(kind='khieu_nai', deleted_at__isnull=True).exclude(status='xong').exists()
    now = customer.care_status
    if is_open and now != 'khieu_nai':
        new = 'khieu_nai'
    elif not is_open and now == 'khieu_nai':
        new = before if before and before != 'khieu_nai' else 'dang_theo'
    else:
        return
    customer.care_status = new
    customer.save(update_fields=['care_status', 'updated_at'])
    log(user, 'customer.care', customer, summary='Có khiếu nại đang xử lý' if is_open else 'Khiếu nại đã xong', changes={'care_status': [now, new]})


def due_of(level, at):
    return at + timedelta(days=get_setting(DAYS[level]))


# ---- ghi, sửa ----
def _customer(user, pk):
    c = Customer.objects.filter(pk=pk, is_deleted=False).first() if pk else None
    if c is None or not (can(user, 'appointments.reception') or can(user, 'complaints.assign') or customer_in_scope(user, c, scope(user, 'customers.read'))):
        bad('Chọn khách trong phạm vi của bạn.')
    return c


def _clean(user, d, c=None):
    """Các ô của form. c: phiếu đang sửa."""
    kind = d.get('kind') or (c.kind if c else 'khieu_nai')
    if kind not in KINDS:
        bad('Loại phiếu không hợp lệ.')
    out = {'kind': kind, 'content': text(d, 'content', 4000)}
    if not out['content']:
        bad('Ghi lại khách nói gì.')
    pk = num(d.get('customer'))
    cust = c.customer if c and c.customer_id and pk == c.customer_id else _customer(user, pk) if pk else None
    out['customer'], out['contact'] = cust, '' if cust else text(d, 'contact', 200)
    if not cust and not out['contact']:
        bad('Chọn khách, hoặc ghi tên khách chưa có hồ sơ.')
    appt = num(d.get('appointment'))
    out['appointment'] = cust.appointments.filter(pk=appt).first() if cust and appt else None
    if appt and not out['appointment']:
        bad('Buổi này không phải của khách đã chọn.')
    types, old = d.get('types') or [], c.types if c else []
    known = {i.code: i for i in catalog_items('complaint_type')}
    if not isinstance(types, list) or any(t not in known or not (known[t].is_active or t in old) for t in types):
        bad('Loại khiếu nại không hợp lệ.')
    if kind == 'khieu_nai' and not types:
        bad('Chọn ít nhất một loại khiếu nại.')
    out['types'] = types
    out['level'] = d.get('level') or (c.level if c else 'vua')
    if out['level'] not in LEVELS:
        bad('Chọn mức độ.')
    out['channel'] = d.get('channel') or ''
    if out['channel'] and not any(i.code == out['channel'] and (i.is_active or (c and c.channel == i.code)) for i in catalog_items('complaint_channel')):
        bad('Chọn kênh tiếp nhận.')
    return out


def _doctor_of(appointment, customer):
    a = appointment or (customer.appointments.filter(status='done').order_by('-scheduled_at').first() if customer else None)
    return (a.bs_dieu_tri or a.doctor) if a else None


def _need_doctor(types):
    return any(i.data.get('doctor') for i in type_data(types))


@transaction.atomic
def create(user, d, call=False):
    """call: ghi từ cuộc gọi hỏi thăm, chưa có loại; người gọi bổ sung ở form sửa mở ngay sau đó."""
    if not call:
        need(can(user, 'complaints.create'), 'Bạn không có quyền ghi khiếu nại.')
    v, now = d if call else _clean(user, d), timezone.now()
    if v.get('customer'):
        Customer.objects.filter(pk=v['customer'].pk).update(updated_at=now)
        v['customer'].refresh_from_db()
    clinic = v['appointment'].clinic_id if v.get('appointment') else user.home_clinic_id
    c = Complaint(**v, created_by=user, clinic_id=clinic, received_at=now)
    c.code = next_code('complaint', None)
    if c.kind == 'khieu_nai':
        c.due_at = due_of(c.level, now)
        c.need_doctor = _need_doctor(c.types)
        c.doctor = _doctor_of(c.appointment, c.customer) if c.need_doctor else None
        c.care_before = c.customer.care_status if c.customer else ''
        if c.care_before == 'khieu_nai':
            c.care_before = c.customer.complaints.exclude(care_before='').order_by('-pk').values_list('care_before', flat=True).first() or 'dang_theo'
    person = num(d.get('assignee')) if not call else None
    if person and can(user, 'complaints.assign'):
        c.assignee = next((u for u in handlers() if u.pk == person), None) or bad('Chọn người phụ trách đang làm việc.')
        c.status = 'dang'
    c.save()
    note(c, user, f'Ghi {"khiếu nại" if c.kind == "khieu_nai" else "góp ý"}' + (f', kênh {catalog_name("complaint_channel", c.channel)}' if c.channel else ''))
    log(user, 'complaint.create', c, summary=f'Ghi {KINDS[c.kind].lower()} {c.code}, {name_of(c)}')
    sync_care(c.customer, user)
    if not call:                                       # ghi từ cuộc gọi thì báo lúc bổ sung xong loại, mức độ (hoặc sau 10 phút, xem run_due)
        c.told_new = True
        tell_new(c, user)
    if c.assignee_id:
        note(c, user, f'Giao cho {c.assignee.display_name}')
        tell('complaint_mine', c, f'Bạn được giao khiếu nại {c.code}: {name_of(c)}', people=[c.assignee], actor=user)
    ask_doctor(c, user)
    c.save(update_fields=['told_new'])
    return c


@transaction.atomic
def update(user, pk, d):
    c = get(user, pk, lock=True)
    need(edits(user, c))
    opens(c)
    v, old, old_cust = _clean(user, d, c), c.level, c.customer
    changes = {k: [str(getattr(c, k) or ''), str(v[k] or '')] for k in ('kind', 'content', 'contact', 'types', 'level', 'channel') if getattr(c, k) != v[k]}
    if (c.customer_id, c.appointment_id) != (v['customer'] and v['customer'].pk, v['appointment'] and v['appointment'].pk):
        changes['customer'] = [name_of(c), v['customer'].full_name if v['customer'] else v['contact']]
        if c.offers.exists() and c.customer_id != (v['customer'] and v['customer'].pk):
            bad('Phiếu đã có đền bù nên không đổi sang khách khác được.')
    for k, x in v.items():
        setattr(c, k, x)
    if c.kind == 'khieu_nai':
        c.due_at = due_of(c.level, c.received_at)
        if c.level != old or changes.get('kind'):
            c.told_late_at = None
        if _need_doctor(c.types) and not c.need_doctor:
            c.need_doctor = True
        if c.need_doctor and not c.doctor_id:
            c.doctor = _doctor_of(c.appointment, c.customer)
            ask_doctor(c, user)
        if c.customer_id != (old_cust and old_cust.pk):
            c.care_before = c.customer.care_status if c.customer and c.customer.care_status != 'khieu_nai' else ''
    else:
        c.due_at, c.need_doctor, c.doctor = None, False, None
    if c.kind == 'khieu_nai' and (not c.told_new or (c.level == 'nang' and old != 'nang')):
        tell_new(c, user)
        c.told_new = True
    c.save()
    if changes:
        note(c, user, 'Sửa phiếu' + (f', đổi mức {LEVELS[old]} thành {LEVELS[c.level]}' if old != c.level else ''))
        log(user, 'complaint.update', c, changes=changes, summary=f'Sửa {c.code}')
    if old_cust and old_cust.pk != c.customer_id:
        sync_care(old_cust, user)
    sync_care(c.customer, user, c.care_before)
    return c


@transaction.atomic
def set_fields(user, pk, d):
    """Ô sửa tại chỗ trong khung phiếu: kết quả, nguyên nhân, lưu ý khi khách quay lại."""
    c = get(user, pk, lock=True)
    need(handles(user, c))
    opens(c)
    fields = []
    if 'result' in d:
        c.result = text(d, 'result', 4000)
        fields.append('result')
    if 'cause' in d:
        if d['cause'] and not any(i.code == d['cause'] and (i.is_active or i.code == c.cause) for i in catalog_items('complaint_cause')):
            bad('Chọn nguyên nhân.')
        c.cause = d['cause'] or ''
        fields.append('cause')
    if 'remind' in d:
        c.remind, c.reminded_at = bool(d['remind']), None
        c.remind_text = c.remind_text or REMIND
        fields += ['remind', 'reminded_at', 'remind_text']
    if 'remind_text' in d:
        c.remind_text = text(d, 'remind_text', 300) or REMIND
        fields.append('remind_text')
    if fields:
        c.save(update_fields=[*set(fields), 'updated_at'])
    return c


# ---- các bước xử lý ----
@transaction.atomic
def assign(user, pk, person):
    need(can(user, 'complaints.assign'), 'Bạn không có quyền giao khiếu nại.')
    c = get(user, pk, lock=True)
    opens(c)
    u = next((x for x in handlers() if x.pk == num(person)), None) or bad('Chọn người phụ trách đang làm việc.')
    if u.pk == c.assignee_id:
        return c
    old = c.assignee
    c.assignee = u
    if c.status == 'moi':
        c.status = 'dang'
    c.save(update_fields=['assignee', 'status', 'updated_at'])
    note(c, user, f'Giao cho {u.display_name}')
    log(user, 'complaint.assign', c, changes={'assignee': [old.display_name if old else None, u.display_name]}, summary=f'Giao {c.code} cho {u.display_name}')
    tell('complaint_mine', c, f'Bạn được giao khiếu nại {c.code}: {name_of(c)}', people=[u], actor=user)
    return c


@transaction.atomic
def contacted(user, pk, words=''):
    c = get(user, pk, lock=True)
    need(handles(user, c))
    opens(c)
    if not c.contacted_at:
        c.contacted_at = timezone.now()
        c.save(update_fields=['contacted_at', 'updated_at'])
        note(c, user, 'Đã liên hệ khách' + (f'. {words}' if words else ''))
    return c


@transaction.atomic
def add_log(user, pk, words):
    c = get(user, pk, lock=True)
    if not words:
        bad('Ghi nội dung cập nhật trước.')
    note(c, user, words, True)
    if c.assignee_id and c.assignee_id != user.pk:
        tell('complaint_mine', c, f'{c.code} có cập nhật mới từ {user.display_name}', body=words[:200], people=[c.assignee], actor=user)
    return c


@transaction.atomic
def want_opinion(user, pk, doctor):
    c = get(user, pk, lock=True)
    need(handles(user, c))
    opens(c)
    u = next((x for x in doctors() if x.pk == num(doctor)), None) or bad('Chọn bác sĩ đang làm việc.')
    c.need_doctor, c.doctor, c.opinion_at, c.opinion, c.verdict = True, u, None, '', ''
    c.save(update_fields=['need_doctor', 'doctor', 'opinion_at', 'opinion', 'verdict', 'updated_at'])
    note(c, user, f'Xin ý kiến {u.display_name}')
    ask_doctor(c, user)
    return c


def may_opine(user, c):
    return c.status != 'xong' and c.need_doctor and can(user, 'complaints.opinion') and (c.doctor_id in (None, user.pk) or user.role == 'CHU_DN')


@transaction.atomic
def opine(user, pk, d):
    c = get(user, pk, lock=True)
    need(may_opine(user, c), 'Phiếu này không chờ ý kiến của bạn.')
    if d.get('verdict') not in VERDICTS:
        bad('Chọn đánh giá.')
    words = text(d, 'opinion')
    if not words:
        bad('Ghi hướng xử lý, lời dặn khách.')
    c.verdict, c.opinion, c.opinion_at, c.doctor = d['verdict'], words, timezone.now(), c.doctor if user.role == 'CHU_DN' and c.doctor_id else user
    c.save(update_fields=['verdict', 'opinion', 'opinion_at', 'doctor', 'updated_at'])
    note(c, user, f'Cho ý kiến: {VERDICTS[c.verdict]}. {words}')
    title = f'{c.code} đã có ý kiến bác sĩ: {VERDICTS[c.verdict].lower()}'
    tell('complaint_mine', c, title, body=words[:200], people=[c.assignee or c.created_by], actor=user)
    return c


@transaction.atomic
def close(user, pk):
    c = get(user, pk, lock=True)
    need(handles(user, c))
    opens(c)
    left = missing(c)
    if left:
        bad('Còn ' + ', '.join(left) + '.')
    now, days = timezone.now(), get_setting('complaint.follow_days')
    c.status, c.closed_at, c.closed_by, c.followed_at = 'xong', now, user, None
    c.follow_on = timezone.localdate() + timedelta(days=days) if days and c.customer_id and c.kind == 'khieu_nai' else None
    c.save()
    note(c, user, 'Đánh dấu xong')
    log(user, 'complaint.close', c, summary=f'Đóng {c.code}')
    sync_care(c.customer, user, c.care_before)
    return c


@transaction.atomic
def reopen(user, pk):
    c = get(user, pk, lock=True)
    need(handles(user, c))
    if c.status != 'xong':
        bad('Phiếu đang mở.')
    c.status, c.closed_at, c.closed_by, c.follow_on, c.told_late_at = 'dang' if c.assignee_id else 'moi', None, None, None, None
    if c.kind == 'khieu_nai':                           # tính hạn lại từ lúc mở lại
        c.due_at = due_of(c.level, timezone.now())
        if c.customer and c.customer.care_status != 'khieu_nai':
            c.care_before = c.customer.care_status
    c.save()
    note(c, user, 'Mở lại phiếu')
    log(user, 'complaint.reopen', c, summary=f'Mở lại {c.code}')
    sync_care(c.customer, user)
    return c


@transaction.atomic
def remove(user, pk, reason):
    need(can(user, 'complaints.delete'), 'Bạn không có quyền xoá khiếu nại.')
    c = get(user, pk, lock=True)
    if not reason:
        bad('Ghi lý do xoá.')
    if any(offer_state(o)[0] != 'rejected' for o in offers_of(c)):
        bad('Phiếu đã có đền bù nên không xoá được.')
    c.deleted_at = timezone.now()
    c.save(update_fields=['deleted_at', 'updated_at'])
    log(user, 'complaint.delete', c, reason=reason, summary=f'Xoá {c.code}, {name_of(c)}')
    sync_care(c.customer, user, c.care_before)


# ---- lưu ý khi khách quay lại ----
def reminders(ids):
    """{khách: [lưu ý chưa làm]} cho lịch hẹn, lễ tân, buổi khám."""
    out = defaultdict(list)
    for c in Complaint.objects.filter(customer__in=ids, remind=True, reminded_at__isnull=True, deleted_at__isnull=True).order_by('pk'):
        out[c.customer_id].append({'id': c.pk, 'code': c.code, 'text': c.remind_text or REMIND})
    return out


@transaction.atomic
def reminded(user, pk):
    """Ai đang tiếp khách cũng bấm được, không cần là người phụ trách phiếu."""
    Complaint.objects.filter(pk=pk).update(updated_at=timezone.now())
    c = Complaint.objects.filter(pk=pk, deleted_at__isnull=True, customer__isnull=False).select_related('customer', 'assignee').first()
    ok = c and (handles(user, c) or ((can(user, 'appointments.update') or can(user, 'appointments.create')) and
                                     (can(user, 'appointments.reception') or customer_in_scope(user, c.customer, scope(user, 'customers.read')))))
    need(ok, 'Bạn không có quyền với khách này.')
    if c.remind and not c.reminded_at:
        c.reminded_at = timezone.now()
        c.save(update_fields=['reminded_at', 'updated_at'])
        note(c, user, f'Đã làm theo lưu ý: {c.remind_text}')
        if c.status != 'xong':
            tell('complaint_mine', c, f'{user.display_name} đã làm theo lưu ý của {c.code}', body=c.remind_text, people=[c.assignee], actor=user)
    return c


# ---- đền bù ----
@transaction.atomic
def add_offer(user, pk, d):
    from apps.contracts.models import Refund
    from apps.contracts.order_actions import make_adjustment
    c = get(user, pk, lock=True)
    need(handles(user, c))
    opens(c)
    if not c.customer_id or c.kind != 'khieu_nai':
        bad('Chỉ đền bù cho khiếu nại của khách đã có hồ sơ.')
    kind, words = d.get('kind'), text(d, 'note', 200)
    o = ComplaintOffer(complaint=c, kind=kind, user=user, clinic_id=c.clinic_id, note=words)
    if kind == 'buoi':
        n = d.get('count')
        if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= 20:
            bad('Tặng từ 1 đến 20 buổi.')
        o.adjustment = make_adjustment(user, d.get('course'), n, f'Đền bù {c.code}' + (f': {words}' if words else ''), customer=c.customer)
        o.status = 'approved' if o.adjustment.status == 'approved' else 'pending'
    elif kind == 'giam':
        n = d.get('amount')
        if isinstance(n, bool) or not isinstance(n, int) or not 1000 <= n <= 1_000_000_000:
            bad('Nhập số tiền giảm, từ 1.000đ.')
        o.amount = n
        duyet.start(o, FLOW, n)
        o.status = 'pending' if o.steps else 'approved'
    elif kind == 'hoan':
        r = Refund.objects.filter(pk=num(d.get('refund')), customer=c.customer, user=user, complaint_offer__isnull=True).first() or bad('Không tìm thấy phiếu hoàn vừa lập.')
        o.refund, o.amount, o.status = r, int(r.amount), 'pending' if r.status == 'pending' else 'approved'
    else:
        bad('Chọn hình thức đền bù.')
    o.save()
    if kind == 'giam' and o.status == 'pending':
        _tell_offer(o)
    words = offer_row(o, user)
    note(c, user, f'Xin {o.get_kind_display().lower()}: {words["what"]}')
    log(user, 'complaint.offer', c, summary=f'{c.code}: xin {o.get_kind_display().lower()} {words["what"]}')
    return c


def _tell_offer(o):
    step = duyet.current_step(o, FLOW)
    duyet.notify(FLOW, step['role'], o.user, o.clinic_id, 'complaint', f'Duyệt giảm {money(o.amount)} đền bù {o.complaint.code}', body=f'Khách {name_of(o.complaint)}: {o.complaint.content[:150]}',
                 data={'duyet': True})


@transaction.atomic
def act_offer(user, pk, action, reason=''):
    ComplaintOffer.objects.filter(pk=pk).update(note=F('note'))
    o = ComplaintOffer.objects.select_related('complaint__customer', 'user').filter(pk=pk, kind='giam').first()
    if not o:
        bad('Không tìm thấy yêu cầu.')
    if o.status != 'pending':
        bad(f'Yêu cầu này đã xử lý: {o.get_status_display().lower()}.')
    c, done = o.complaint, False
    if action == 'withdraw':
        need(o.user_id == user.pk, 'Chỉ người gửi rút lại được.')
        o.status, said = 'withdrawn', 'Rút yêu cầu'
    else:
        need(duyet.can_approve(user, o, FLOW), 'Yêu cầu này không chờ bạn duyệt.')
        ok = action == 'approve'
        if not ok and not reason:
            bad('Ghi lý do không duyệt.')
        done = duyet.sign(o, FLOW, user, ok, reason)
        if done:
            o.status, o.close_note = ('approved', '') if ok else ('rejected', reason[:255])
        else:
            _tell_offer(o)
        said = 'Duyệt' if ok else 'Không duyệt'
    o.save()
    note(c, user, f'{said} giảm giá {money(o.amount)}' + (f'. {reason}' if reason else ''))
    log(user, f'complaint.offer_{action}', c, reason=reason, summary=f'{said} giảm {money(o.amount)}, {c.code}')
    if done and o.user and o.user_id != user.pk:
        who_, title = o.user, f'{c.code}: giảm {money(o.amount)} ' + ('đã được duyệt' if o.status == 'approved' else 'không được duyệt')
        transaction.on_commit(lambda: send_notification(who_, 'complaint', title, body=reason, data={'complaint_id': c.pk}), robust=True)
    return o


def discounts(customer):
    """Mức giảm đền bù đã duyệt, chưa dùng cho đơn nào."""
    return [o for o in ComplaintOffer.objects.filter(complaint__customer=customer, kind='giam', status='approved', complaint__deleted_at__isnull=True).select_related('complaint', 'contract') if not used(o)]


def use_discount(user, customer, pk, contract, discount):
    """Gọi trong transaction tạo đơn."""
    o = next((x for x in discounts(customer) if x.pk == pk), None)
    if o is None:
        bad('Mức giảm đền bù này đã dùng hoặc không còn.')
    if int(discount or 0) < o.amount:
        bad(f'Đơn chưa trừ đủ {money(o.amount)} giảm đền bù.')
    o.contract = contract
    o.save(update_fields=['contract'])
    note(o.complaint, user, f'Dùng mức giảm {money(o.amount)} cho đơn {contract.contract_no}')


# ---- nối với cuộc gọi hỏi thăm ----
def from_call(user, customer, words, channel='goi', how='Gọi hỏi thăm', told=False):
    """Khách đang có phiếu mở thì ghi tiếp vào phiếu đó, chưa có thì lập phiếu. told: nơi gọi đã tự báo Lead CSKH."""
    c = customer.complaints.filter(kind='khieu_nai', deleted_at__isnull=True).exclude(status='xong').order_by('-pk').first()
    if c:
        note(c, user, f'{how}, khách nói: {words}', True)
        if c.assignee_id and told:
            tell('complaint_mine', c, f'{c.code}: khách nhắn thêm', body=words[:200], people=[c.assignee], actor=user)
        return c
    a = customer.appointments.filter(status='done').order_by('-scheduled_at').first()
    channel = channel if any(i.code == channel for i in catalog_items('complaint_channel')) else ''
    c = create(user, {'kind': 'khieu_nai', 'customer': customer, 'appointment': a, 'content': words, 'channel': channel}, call=True)
    if told:
        c.told_new = True
        c.save(update_fields=['told_new'])
    return c


def to_follow(ids=None):
    """Phiếu đã xong, tới ngày hỏi lại khách."""
    qs = Complaint.objects.filter(status='xong', follow_on__lte=timezone.localdate(), followed_at__isnull=True, deleted_at__isnull=True)
    return qs if ids is None else qs.filter(customer__in=ids)


def followed(customer, user, words):
    for c in to_follow([customer.pk]):
        c.followed_at = timezone.now()
        c.save(update_fields=['followed_at', 'updated_at'])
        note(c, user, f'Hỏi lại khách: {words}')


# ---- nhắc ----
def run_due(now):
    """Báo phiếu ghi từ cuộc gọi chưa bổ sung, quá giờ chưa liên hệ khách, quá hạn xử lý. Mỗi phiếu báo một lần."""
    live = Complaint.objects.filter(kind='khieu_nai', deleted_at__isnull=True).exclude(status='xong').select_related('customer', 'assignee')
    for c in live.filter(told_new=False, received_at__lte=now - timedelta(minutes=10))[:100]:
        if Complaint.objects.filter(pk=c.pk, told_new=False).update(told_new=True):
            tell_new(c, None)
    hours = get_setting('complaint.contact_hours')
    if hours:
        for c in live.filter(contacted_at__isnull=True, told_contact_at__isnull=True, received_at__lte=now - timedelta(hours=hours))[:100]:
            if Complaint.objects.filter(pk=c.pk, told_contact_at__isnull=True).update(told_contact_at=now):
                tell('complaint_contact', c, f'{c.code} quá {hours} giờ chưa liên hệ khách {name_of(c)}', people=[c.assignee])
    if get_setting('complaint.tell_late'):
        for c in live.filter(due_at__lt=now, told_late_at__isnull=True)[:100]:
            if Complaint.objects.filter(pk=c.pk, told_late_at__isnull=True).update(told_late_at=now):
                tell('complaint_late', c, f'{c.code} quá hạn xử lý, khách {name_of(c)}', body='Còn ' + ', '.join(missing(c)) + '.' if missing(c) else 'Đủ điều kiện đóng, chưa ai đánh dấu xong.', people=[c.assignee])


# ---- thống kê ----
def _month(first):
    nxt = (first.replace(day=28) + timedelta(days=4)).replace(day=1)
    tz = timezone.get_current_timezone()
    return datetime(first.year, first.month, 1, tzinfo=tz), datetime(nxt.year, nxt.month, 1, tzinfo=tz)


def _pct(a, b):
    return round(a * 100 / b) if b else None


def _numbers(first):
    from apps.appointments.models import Appointment
    lo, hi = _month(first)
    now, hours = timezone.now(), get_setting('complaint.contact_hours')
    l = list(Complaint.objects.filter(kind='khieu_nai', deleted_at__isnull=True, received_at__gte=lo, received_at__lt=hi).select_related(
        'appointment__service', 'appointment__bs_dieu_tri', 'appointment__doctor', 'appointment__ktv').prefetch_related('appointment__services', 'offers__refund', 'offers__adjustment'))
    done = Appointment.objects.filter(status='done', scheduled_at__gte=lo, scheduled_at__lt=hi)
    visits = done.count()
    limit = timedelta(hours=hours)
    touch = [c for c in l if c.contacted_at or c.received_at + limit < now] if hours else []
    due = [c for c in l if c.due_at and (c.status == 'xong' or c.due_at < now)]
    people = {c.customer_id: min(x.received_at for x in l if x.customer_id == c.customer_id) for c in l if c.customer_id}
    came = defaultdict(list)
    for cid, at in Appointment.objects.filter(status='done', customer__in=people).values_list('customer_id', 'scheduled_at'):
        came[cid].append(at)
    offers = [o for c in l for o in c.offers.all()]
    return l, done, {
        'count': len(l), 'visits': visits, 'per100': round(len(l) * 100 / visits, 1) if visits else None,
        'contact': _pct(sum(bool(c.contacted_at) and c.contacted_at - c.received_at <= limit for c in touch), len(touch)), 'on_time': _pct(sum(c.status == 'xong' and c.closed_at <= c.due_at for c in due), len(due)),
        'back': _pct(sum(any(t > at for t in came[cid]) for cid, at in people.items()), len(people)),
        'money': sum(o.amount for o in offers if o.kind == 'giam' and o.status == 'approved') + sum(int(o.refund.amount) for o in offers if o.refund and o.refund.status == 'paid'),
        'gifts': sum(o.adjustment.change for o in offers if o.adjustment and o.adjustment.status == 'approved')}


def stats(user, month):
    need(can(user, 'complaints.stats'), 'Bạn không có quyền xem thống kê khiếu nại.')
    try:
        first = date.fromisoformat(f'{month}-01') if month else timezone.localdate().replace(day=1)
    except ValueError:
        bad('Tháng không hợp lệ.')
    l, done, now = _numbers(first)
    old, _, before = _numbers((first - timedelta(days=1)).replace(day=1))
    causes, was = Counter(c.cause or '' for c in l), Counter(c.cause or '' for c in old)
    types = Counter(t for c in l for t in c.types)
    services = Counter(n for c in l for n in set(service_names(c.appointment)))
    per = Counter()
    for a in done.select_related('service').prefetch_related('services'):
        per.update(set(service_names(a)))
    persons, did = defaultdict(int), Counter()
    for c in l:
        for u in people_of(c.appointment):
            persons[u] += 1
    for f in ('bs_dieu_tri', 'ktv'):
        did.update(dict(done.filter(**{f'{f}__isnull': False}).order_by().values_list(f).annotate(n=Count('pk'))))
    return {'month': f'{first:%Y-%m}', 'now': now, 'before': before,
            'causes': [{'name': catalog_name('complaint_cause', k) if k else 'Chưa chọn', 'n': n, 'more': n - was[k]} for k, n in causes.most_common()],
            'types': [{'name': catalog_name('complaint_type', k), 'n': n} for k, n in types.most_common()],
            'services': [{'name': k, 'n': n, 'of': per[k]} for k, n in services.most_common(15)],
            'people': [{'name': u.display_name, 'role': u.get_role_display(), 'n': n, 'of': did[u.pk]} for u, n in sorted(persons.items(), key=lambda x: -x[1])],
            'repeats': repeats()}


def repeats():
    """Cùng dịch vụ, cùng nguyên nhân lặp lại trong 30 ngày."""
    most, seen = get_setting('complaint.repeat'), defaultdict(list)
    for c in Complaint.objects.filter(kind='khieu_nai', deleted_at__isnull=True, received_at__gte=timezone.now() - timedelta(days=30)).exclude(cause='').select_related('appointment__service').prefetch_related('appointment__services'):
        for n in set(service_names(c.appointment)):
            seen[(n, c.cause)].append(c.code)
    return [{'service': s, 'cause': catalog_name('complaint_cause', k), 'n': len(codes), 'codes': sorted(codes)} for (s, k), codes in seen.items() if len(codes) >= most]


def take_old(sender=None, using='default', **kwargs):
    """Sau migrate: khách đang để tình trạng Khiếu nại từ bản cũ mà chưa có phiếu thì lập phiếu, để không ai bị bỏ quên."""
    from .models import CallHistory
    for c in Customer.objects.using(using).filter(care_status='khieu_nai', is_deleted=False, complaints__isnull=True):
        k = CallHistory.objects.using(using).filter(customer=c, consult_result='khieu_nai').order_by('-called_at').first()
        now = timezone.now()
        x = Complaint.objects.using(using).create(code=next_code('complaint', None), customer=c, content=(k and k.notes) or 'Khách đang để tình trạng Khiếu nại từ trước, chưa ghi nội dung.',
                                                  appointment=c.appointments.filter(status='done').order_by('-scheduled_at').first(), created_by=k.tele if k else None,
                                                  received_at=now, due_at=due_of('vua', now), care_before='dang_theo', told_new=True)
        note(x, None, 'Phần mềm lập phiếu từ tình trạng Khiếu nại đã có')
