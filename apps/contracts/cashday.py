"""Chốt két từng ngày, bàn giao ca, phiếu thu ngoài đơn.

Chốt ngày: đếm theo mệnh giá, lệch phải ghi lý do, chốt xong thì mọi phiếu TIỀN MẶT của ngày đó bị khoá.
Mở lại cần quyền 'cashbook.reopen' và lý do. Mọi nơi ghi, sửa, xoá tiền mặt gọi check_open() trước."""
from datetime import date as date_cls, timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.scoping import accessible_clinic_ids
from apps.audit.models import ActivityLog
from apps.audit.services import diff, log, snapshot
from apps.cauhinh.codes import next_code
from apps.cauhinh.services import catalog_name, check_catalog_code, get_setting
from apps.chat.notifications import notify_event
from apps.quyen.services import can

from . import cashbook
from .models import CashDeposit, CashEntry, CashHandover, CashReconciliation

NOTES = (500000, 200000, 100000, 50000, 20000, 10000, 5000, 2000, 1000)
RECON_LOG_FIELDS = ('so_sach', 'tien_dem', 'lech', 'note', 'is_closed')
LOG_ACTIONS = ('cash_recon.', 'cash.', 'cash_entry.')


def _loi(msg, status=400):
    raise (PermissionDenied if status == 403 else ValidationError)({'detail': msg})


def _money(n):
    return f'{int(n):,}'.replace(',', '.') + 'đ'


def day_of(v, default=None):
    if not v and default:
        return default
    try:
        return date_cls.fromisoformat(v)
    except (TypeError, ValueError):
        _loi('Ngày không hợp lệ.')


def clinic_of(user, raw):
    """Cơ sở của két đang xem. Trống = cơ sở chính trong phạm vi được gán."""
    allowed = accessible_clinic_ids(user)
    try:
        cid = int(raw) if raw not in (None, '') else None
    except (TypeError, ValueError):
        _loi('Cơ sở không hợp lệ.')
    if cid is None:
        main = cashbook.main_clinic_id()
        return main if allowed is None or main in allowed or not allowed else user.home_clinic_id if user.home_clinic_id in allowed else allowed[0]
    if allowed is not None and cid not in allowed:
        _loi('Bạn không được gán cơ sở này.', 403)
    return cid


# ---- khoá ngày
def closed(clinic_id, day):
    cid = clinic_id or cashbook.main_clinic_id()
    return cashbook.recons(cid).filter(date=day, is_closed=True).exists()


def check_open(clinic_id, *days):
    """Báo lỗi khi đụng tới tiền mặt của ngày đã chốt két."""
    if not get_setting('cash.lock_day'):
        return
    for day in days:
        day = date_cls.fromisoformat(day) if isinstance(day, str) else day
        if day and closed(clinic_id, day):
            _loi(f'Két ngày {day:%d/%m/%Y} đã chốt nên không ghi, sửa tiền mặt của ngày đó được. Quản lý hoặc Chủ doanh nghiệp mở lại ngày rồi mới làm tiếp.')


def _counts(raw):
    if not raw:
        return {}
    if not isinstance(raw, dict):
        _loi('Số tờ không hợp lệ.')
    out = {}
    for n in NOTES:
        v = raw.get(str(n), 0) or 0
        if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 1_000_000:
            _loi('Số tờ phải là số nguyên từ 0.')
        if v:
            out[str(n)] = v
    return out


def _counted(data):
    """(tiền đếm được, số tờ). Có số tờ thì tiền tính từ số tờ."""
    counts = _counts(data.get('counts'))
    if counts or data.get('counts'):
        return sum(int(n) * k for n, k in counts.items()), counts
    try:
        v = int(round(float(data.get('tien_dem') if data.get('tien_dem') is not None else data.get('counted'))))
    except (TypeError, ValueError):
        _loi('Nhập tiền đếm được trong két.')
    if v < 0:
        _loi('Tiền đếm được không thể âm.')
    return v, {}


def recon_row(r):
    return {'id': r.id, 'date': r.date, 'clinic_id': r.clinic_id, 'clinic_name': r.clinic.name if r.clinic_id else '(Chung)',
            'so_sach': int(r.so_sach), 'tien_dem': int(r.tien_dem), 'lech': int(r.lech), 'counts': r.counts, 'is_closed': r.is_closed,
            'closed_at': r.closed_at, 'counted_by_name': r.counted_by.display_name if r.counted_by_id else '', 'note': r.note}


def _handover_row(h):
    return {'id': h.id, 'date': h.date, 'shift': h.shift, 'giver_name': h.giver.display_name if h.giver_id else '',
            'receiver_name': h.receiver.display_name if h.receiver_id else '', 'expected': int(h.expected), 'counted': int(h.counted),
            'counts': h.counts, 'note': h.note, 'created_at': h.created_at}


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def cash_recon(request):
    """GET ?date=&clinic_id=: số phải có, bản đếm đã lưu. GET không date: các lần đếm gần đây.
    POST {date, clinic_id, tien_dem | counts, note, close}: lưu số đếm; close = chốt và khoá ngày."""
    user = request.user
    if not can(user, 'cashbook.manage'):
        return Response({'detail': 'Bạn không có quyền xem két.'}, status=403)
    if request.method == 'GET':
        cid = clinic_of(user, request.query_params.get('clinic_id'))
        if not request.query_params.get('date'):
            return Response([recon_row(r) for r in cashbook.recons(cid).select_related('clinic', 'counted_by')[:60]])
        day = day_of(request.query_params['date'])
        items = cashbook.rows(cid, day, day)
        first = cashbook.opening(day, cid)[0]
        rec = cashbook.recons(cid).filter(date=day).select_related('clinic', 'counted_by').order_by('-clinic_id').first()
        wait = [r for r in items if r['wait']]
        return Response({'date': day, 'clinic_id': cid, 'dau_ngay': first, 'so_sach': first + cashbook.total(items),
                         'wait': {'count': len(wait), 'amount': sum(r['amount'] for r in wait)},
                         'existing': recon_row(rec) if rec else None, 'can_reopen': can(user, 'cashbook.reopen'),
                         'limit': get_setting('cash.limit', cid), 'lock': get_setting('cash.lock_day'),
                         'handovers': [_handover_row(h) for h in CashHandover.objects.filter(cashbook.clinic_q('clinic_id', cid), date=day).select_related('giver', 'receiver')]})
    data = request.data or {}
    day, cid = day_of(data.get('date')), clinic_of(user, data.get('clinic_id'))
    if day > timezone.localdate():
        _loi('Chưa tới ngày này.')
    counted, counts = _counted(data)
    note = str(data.get('note') or '').strip()
    with transaction.atomic():
        obj = cashbook.recons(cid).select_for_update().filter(date=day).order_by('-clinic_id').first()
        if obj and obj.is_closed:
            _loi('Ngày này đã chốt rồi. Muốn sửa thì mở lại ngày.')
        book = cashbook.balance(day, cid)
        lech = counted - book
        if lech and not note:
            _loi('Két lệch thì phải ghi lý do.')
        before = snapshot(obj, RECON_LOG_FIELDS) if obj else None
        obj = obj or CashReconciliation(clinic_id=cid, date=day)
        obj.so_sach, obj.tien_dem, obj.lech, obj.counts, obj.counted_by, obj.note = book, counted, lech, counts, user, note
        if data.get('close') is True:
            obj.is_closed, obj.closed_at = True, timezone.now()
        obj.save()
        if obj.is_closed:
            log(user, 'cash_recon.close', obj, summary=f'Chốt két ngày {day:%d/%m/%Y}' + (f', lệch {"+" if lech > 0 else "-"}{_money(abs(lech))}' if lech else ', khớp'),
                changes=diff(before, snapshot(obj, RECON_LOG_FIELDS)) if before else {}, reason=note)
        else:
            log(user, 'cash_recon.save', obj, summary=f'{"Sửa" if before else "Lưu"} đối soát két ngày {day:%d/%m/%Y}',
                changes=diff(before, snapshot(obj, RECON_LOG_FIELDS)) if before else {'lech': [0, lech]}, reason=note)
    return Response(recon_row(obj), status=201)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def cash_reopen(request):
    """Mở lại ngày đã chốt. Số đã đếm vẫn giữ, chốt lại thì ghi số mới."""
    if not can(request.user, 'cashbook.reopen'):
        return Response({'detail': 'Bạn không có quyền mở lại ngày đã chốt.'}, status=403)
    day, cid = day_of(request.data.get('date')), clinic_of(request.user, request.data.get('clinic_id'))
    reason = str(request.data.get('reason') or '').strip()
    if not reason:
        _loi('Vui lòng ghi lý do mở lại.')
    obj = cashbook.recons(cid).select_for_update().filter(date=day, is_closed=True).first()
    if not obj:
        _loi('Ngày này chưa chốt.')
    obj.is_closed, obj.closed_at = False, None
    obj.save(update_fields=['is_closed', 'closed_at'])
    log(request.user, 'cash_recon.reopen', obj, summary=f'Mở lại ngày {day:%d/%m/%Y} đã chốt két', reason=reason)
    transaction.on_commit(lambda: notify_event('cash_reopened', f'Ngày {day:%d/%m/%Y} đã được mở lại két', people=[obj.counted_by],
                                               body=f'{request.user.display_name}: {reason}', data={'cash_day': day.isoformat()}))
    return Response(recon_row(obj))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def cash_handover(request):
    """Bàn giao ca {date, clinic_id, shift, giver, receiver, counts | counted, note}."""
    user, data = request.user, request.data or {}
    if not can(user, 'cashbook.manage'):
        return Response({'detail': 'Bạn không có quyền ghi két.'}, status=403)
    day, cid = day_of(data.get('date'), timezone.localdate()), clinic_of(user, data.get('clinic_id'))
    people = get_user_model().objects.filter(is_active=True).in_bulk([x for x in (data.get('giver'), data.get('receiver')) if isinstance(x, int)])
    if data.get('giver') not in people or data.get('receiver') not in people:
        _loi('Chọn người giao và người nhận.')
    if data['giver'] == data['receiver']:
        _loi('Người giao và người nhận phải khác nhau.')
    counted, counts = _counted(data)
    note = str(data.get('note') or '').strip()[:255]
    with transaction.atomic():
        book = cashbook.balance(day, cid)
        if counted != book and not note:
            _loi('Két lệch thì phải ghi lý do.')
        h = CashHandover.objects.create(clinic_id=cid, date=day, shift=str(data.get('shift') or '')[:60], giver_id=data['giver'], receiver_id=data['receiver'],
                                        expected=book, counted=counted, counts=counts, note=note, created_by=user)
        log(user, 'cash.handover', h, summary=f'Bàn giao ca {h.shift}: {people[h.giver_id].display_name} giao {people[h.receiver_id].display_name}, {_money(counted)}', reason=note)
    return Response(_handover_row(h), status=201)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def cash_days(request):
    """Dòng tiền từng ngày. ?from=&to=&clinic_id=. open_days: ngày cũ có tiền mặt mà chưa chốt, tối đa 30 ngày gần đây."""
    if not can(request.user, 'cashbook.manage'):
        return Response({'detail': 'Bạn không có quyền xem sổ quỹ.'}, status=403)
    p, today = request.query_params, timezone.localdate()
    cid = clinic_of(request.user, p.get('clinic_id'))
    end = day_of(p.get('to'), today)
    start = day_of(p.get('from'), end - timedelta(days=30))
    if (end - start).days > 800:
        _loi('Chọn khoảng ngắn hơn 2 năm.')
    return Response(cashbook.by_day(cid, start, end))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def cash_log(request):
    """Nhật ký két: chốt, mở lại, bàn giao, nộp ngân hàng, phiếu thu khác."""
    from django.db.models import Q
    from apps.cauhinh.period import in_period
    if not can(request.user, 'cashbook.manage'):
        return Response({'detail': 'Bạn không có quyền xem sổ quỹ.'}, status=403)
    cid, q = clinic_of(request.user, request.query_params.get('clinic_id')), Q()
    for a in LOG_ACTIONS:
        q |= Q(action__startswith=a)
    qs = in_period(ActivityLog.objects.filter(q).filter(cashbook.clinic_q('clinic_id', cid)), request.query_params, 'created_at__date')
    return Response([{'id': x.id, 'at': x.created_at, 'who': x.actor_name, 'what': x.summary, 'changes': x.changes, 'reason': x.reason} for x in qs[:500]])


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def cash_entry(request, pk=None):
    """POST cash-entry/ {date, clinic_id, amount, kind, note}: phiếu thu ngoài đơn. POST cash-entry/<id>/void/ {reason}."""
    user, data = request.user, request.data or {}
    if not can(user, 'cashbook.manage'):
        return Response({'detail': 'Bạn không có quyền ghi sổ quỹ.'}, status=403)
    with transaction.atomic():
        if pk:
            e = CashEntry.objects.select_for_update().filter(pk=pk, void_at__isnull=True).first()
            if not e:
                return Response({'detail': 'Không tìm thấy phiếu, hoặc phiếu đã huỷ.'}, status=404)
            reason = str(data.get('reason') or '').strip()
            if not reason:
                _loi('Vui lòng ghi lý do.')
            clinic_of(user, e.clinic_id)
            check_open(e.clinic_id, e.date)
            e.void_at, e.void_reason = timezone.now(), reason[:255]
            e.save(update_fields=['void_at', 'void_reason'])
            log(user, 'cash_entry.void', e, summary=f'Huỷ phiếu thu khác {e.code}, {_money(e.amount)}', reason=reason)
            return Response({'ok': True})
        day, cid = day_of(data.get('date'), timezone.localdate()), clinic_of(user, data.get('clinic_id'))
        amount = data.get('amount')
        if isinstance(amount, bool) or not isinstance(amount, int) or not 0 < amount <= 10 ** 12:
            _loi('Số tiền phải lớn hơn 0.')
        if day > timezone.localdate():
            _loi('Ngày thu không được sau hôm nay.')
        check_open(cid, day)
        e = CashEntry.objects.create(code=next_code('cash_in', cid), clinic_id=cid, date=day, amount=amount, created_by=user,
                                     kind=check_catalog_code('cash_in', data.get('kind') or 'khac'), note=str(data.get('note') or '').strip()[:255])
        log(user, 'cash_entry.create', e, summary=f'Phiếu thu khác {e.code}, {catalog_name("cash_in", e.kind)}, {_money(amount)}', reason=e.note)
    return Response({'id': e.id, 'code': e.code}, status=201)
