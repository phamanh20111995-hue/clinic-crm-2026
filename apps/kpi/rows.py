"""Cách tính và dòng gốc của từng ô số, và danh sách Cần xử lý. Ô số và danh sách đọc cùng một chỗ nên luôn khớp."""
from datetime import timedelta

from django.db.models import Exists, OuterRef, Sum
from django.utils import timezone

from apps.appointments.models import Appointment
from apps.cauhinh.services import catalog_name, get_setting
from apps.contracts.models import Deposit, Payment, Refund, TreatmentCourse, TreatmentSession
from apps.customers.models import Complaint, Customer
from apps.inventory.models import Product, StockMovement

from .base import day_of, don, fail, kh, state, table

CAP = 300
KH, NG = ('Khách', 't'), ('Ngày', 'D')


def idle(v):
    """Khách còn buổi mà lâu chưa đến, chưa có lịch sắp tới: [(khách, số buổi, ngày đến gần nhất)]"""
    limit, seen = v.today - timedelta(days=get_setting('report.idle_days')), v.seen()
    ahead = set(Appointment.objects.filter(scheduled_at__date__gte=v.today).exclude(status='cancelled').values_list('customer', flat=True))
    old = {c for c, d in seen.items() if d[-1] <= limit and c not in ahead}
    left = {}
    for k in TreatmentCourse.objects.filter(customer__in=old, is_deleted=False, contract__approval_status='approved', contract__is_deleted=False).select_related('contract', 'customer').prefetch_related('contract__refunds', 'contract__payments', 'contract__applied_deposits').annotate(du=Sum('entries__change')):
        n = (k.so_du if k.du is None else k.du) - k.locked          # như TreatmentCourse.buoi_con_lai, cộng sẵn để không hỏi từng gói
        if n > 0 and k.usable:
            left.setdefault(k.customer, [0])[0] += n
    return sorted(((c, n[0], seen[c.pk][-1]) for c, n in left.items()), key=lambda x: x[2])


def late_leads(v):
    from apps.customers.calling import minutes_between, start_of
    hours = get_setting('lead.late_hours')
    if not hours:
        return []
    now = timezone.now()
    qs = Customer.objects.filter(is_deleted=False, is_customer=False, status='chua_goi', call_count=0, created_at__lte=now - timedelta(hours=hours)).exclude(Exists(Appointment.objects.filter(customer=OuterRef('pk')).exclude(status='cancelled'))).select_related('tele')
    out = [(c, minutes_between(start_of(c), now)) for c in qs.order_by('created_at')[:2000]]
    return sorted(((c, n) for c, n in out if n >= hours * 60), key=lambda x: -x[1])


def low_stock(v):
    out = []
    from apps.inventory import stock
    for p in Product.objects.filter(is_deleted=False, is_active=True):
        for c in v.clinics:
            low = p.min_at(c.pk)
            if low:
                n = stock.usable(p, c.pk)
                if n <= low:
                    out.append((p, c, n, low))
    return sorted(out, key=lambda x: x[2] - x[3])


def waiting_money(v):
    pays = Payment.objects.filter(v.q('contract__clinic'), contract__is_deleted=False, verify_status='cho_xac_nhan').select_related('contract__customer', 'received_by')
    deps = Deposit.objects.filter(v.q(), is_deleted=False, verify_status='cho_xac_nhan').exclude(status='hoan').select_related('customer', 'received_by')
    who = lambda u: u.display_name if u else ''       # noqa: E731
    return sorted([(x.received_at or day_of(x.created_at), don(x.contract_id, x.contract.contract_no), x.contract.customer, int(x.total), who(x.received_by)) for x in pays]
                  + [(x.received_at or day_of(x.created_at), x.code, x.customer, int(x.amount), who(x.received_by)) for x in deps], key=lambda x: x[0])


def late_complaints(v):
    return Complaint.objects.filter(v.q(), kind='khieu_nai', deleted_at__isnull=True, due_at__lt=timezone.now()).exclude(status='xong').select_related('customer', 'assignee').order_by('due_at')


# ---- từng ô số: (tên, cách tính, cột, hàm lấy dòng, nơi mở)
def _cash(v, a=None, b=None):
    a, b, out = a or v.a, b or v.b, []
    for x in Payment.objects.filter(v.q('contract__clinic'), contract__is_deleted=False, received_at__range=(a, b)).select_related('contract__customer'):
        out.append((x.received_at, x.created_at, [don(x.contract_id, x.contract.contract_no), kh(x.contract.customer_id, x.contract.customer.full_name), x.received_at, 'Thu đơn', int(x.total)]))
    for x in Deposit.objects.filter(v.q(), is_deleted=False, received_at__range=(a, b)).select_related('customer'):
        out.append((x.received_at, x.created_at, [x.code, kh(x.customer_id, x.customer.full_name), x.received_at, 'Nhận cọc', int(x.amount)]))
    for x in Refund.objects.filter(v.q(), status='paid', paid_at__range=(a, b)).select_related('customer'):
        out.append((x.paid_at, x.created_at, [x.code, kh(x.customer_id, x.customer.full_name), x.paid_at, 'Hoàn khách', -int(x.amount)]))
    return [r[2] for r in sorted(out, key=lambda r: r[:2], reverse=True)]


def _orders(v, f):
    return [f(c) for c in v.orders(v.a, v.b).select_related('customer', 'nguoi_ban', 'created_by').order_by('-approved_at')]


def _order(c):
    u = c.nguoi_ban or c.created_by
    return [don(c.pk, c.contract_no), kh(c.customer_id, c.customer.full_name), day_of(c.approved_at), u.display_name if u else '']


def _visits(want):
    def rows(v):
        out = []
        for a in v.visits(v.a, v.b).select_related('customer', 'service', 'end_reason').prefetch_related('services').order_by('-scheduled_at'):
            k = state(a.status, a.cancel_reason, day_of(a.scheduled_at) < v.today)
            if want is None or k == want:
                out.append([kh(a.customer_id, a.customer.full_name), a.scheduled_at, ', '.join(s.name for s in a.services.all()) or (a.service.name if a.service else ''),
                            {'den': 'Đã đến', 'huy': 'Huỷ', 'khong': 'Không đến', 'cho': 'Chưa tới giờ'}[k], a.end_reason.name if a.end_reason else ''])
        return out
    return rows


def _customers(v, days, label=None):
    """days: {khách: ngày}"""
    who = {c.pk: c for c in Customer.objects.filter(pk__in=days)}
    return [[kh(c, who[c].full_name), d, catalog_name('source', who[c].source)] for c, d in sorted(days.items(), key=lambda x: str(x[1]), reverse=True) if c in who]


def _back(v):
    n = timedelta(days=get_setting('report.back_days'))
    base = {c: d for c, d in v.seen().items() if v.a - n <= d[0] <= min(v.b, v.today) - n}
    who = dict(Customer.objects.filter(pk__in=base).values_list('pk', 'full_name'))
    return [[kh(c, who[c]), d[0], d[1] if len(d) > 1 and d[1] <= d[0] + n else None, {'v': 'Đã quay lại', 'tone': 'ok'} if len(d) > 1 and d[1] <= d[0] + n else 'Chưa'] for c, d in sorted(base.items(), key=lambda x: x[1][0], reverse=True) if c in who]


def _profit(v):
    c, paid = v.costs(v.a, v.b), v.paid(v.a, v.b)
    return [['Thực thu', paid]] + [[t, -c[k]] for k, t in (('tua', 'Tiền tua'), ('vt', 'Vật tư đã dùng'), ('gv', 'Giá vốn hàng bán'), ('phi', 'Phí thẻ, trả góp'))] + [[{'v': 'Còn lại', 'b': 1}, {'v': paid - sum(c.values()), 'b': 1}]]


def _group(k):
    def rows(v):
        from .reports import groups
        g, spend = groups(v)
        seen = v.seen()
        who = dict(Customer.objects.filter(pk__in=g[k]).values_list('pk', 'full_name'))
        return [[kh(c, who[c]), len(seen.get(c, ())), seen[c][-1] if c in seen else None, spend[c]] for c in sorted(g[k], key=lambda c: -spend[c]) if c in who]
    return rows


ORDER = [('Mã đơn', 't'), KH, ('Ngày duyệt', 'D'), ('Người bán', 't')]
VISIT = [KH, ('Giờ hẹn', 'T'), ('Dịch vụ', 't'), ('Kết quả', 't'), ('Lý do', 't')]
THU, NO, KHACH = ('/ketoan?tab=thu', 'Mở Sổ thu tiền'), ('/ketoan?tab=khach', 'Mở Khách nợ'), ('/customers', 'Mở Khách hàng')
DEF = {
    'ds': ('Doanh số', 'Cộng giá trị các đơn kế toán duyệt trong kỳ, trừ giá trị buổi khách trả lại trong kỳ. Chưa chắc đã thu đủ tiền.', ORDER + [('Giá trị', 'd')],
           lambda v: _orders(v, lambda c: _order(c) + [int(c.final_amount)]) + [[r.code, kh(r.customer_id, r.customer.full_name), r.paid_at, 'Khách trả lại', -int(r.value)] for r in Refund.objects.filter(v.q(), status='paid', contract__isnull=False, value__gt=0, paid_at__range=(v.a, v.b)).select_related('customer')],
           ('/ketoan?tab=tong', 'Mở Doanh thu')),
    'thu': ('Thực thu', 'Tiền khách trả và cọc nhận trong kỳ, trừ tiền đã hoàn. Tính theo ngày thu. Phần trừ từ cọc vào đơn không tính lần hai.', [('Mã', 't'), KH, NG, ('Loại', 't'), ('Số tiền', 'd')], _cash, THU),
    'nay': ('Thực thu hôm nay', 'Tiền thu từ đầu ngày tới lúc này, trừ tiền hoàn. Khi so với hôm qua thì chỉ lấy tiền hôm qua đã thu tới đúng giờ này.', [('Mã', 't'), KH, NG, ('Loại', 't'), ('Số tiền', 'd')], lambda v: _cash(v, v.today, v.today), THU),
    'lai': ('Lãi gộp ước tính', 'Thực thu trừ tiền tua, vật tư đã dùng, giá vốn hàng bán, phí thẻ và trả góp. Chưa trừ hoa hồng, lương, thuê nhà, quảng cáo.', [('Khoản', 't'), ('Số tiền', 'd')], _profit, None),
    'no': ('Khách còn nợ', 'Phần chưa trả của mọi đơn đã duyệt, tính tới hôm nay, không theo kỳ.', [('Mã đơn', 't'), KH, ('Hẹn trả', 'D'), ('Người bán', 't'), ('Còn nợ', 'd')],
           lambda v: [[don(x['id'], x['no']), kh(x['customer'], x['name']), x['due'], x['seller'], x['debt']] for x in v.debts()], NO),
    'giu': ('Tiền khách gửi trước', 'Cọc đang giữ cộng giá trị buổi khách đã trả tiền mà chưa làm, tính tới hôm nay. Đây là phần mình còn phải làm cho khách.', [('Mã', 't'), KH, ('Buổi chưa làm', 'n'), ('Số tiền', 'd')],
            lambda v: sorted([[don(r['contract'], r['no']), kh(r['customer'], r['name']), r['sessions'], r['value']] for r in v.held()['rows']] + [[d.code, kh(d.customer_id, d.customer.full_name), None, int(d.amount)] for d in Deposit.objects.filter(v.q(), status='giu', is_deleted=False).select_related('customer')], key=lambda r: -r[3]), None),
    'den': ('Lượt khách đến', 'Lịch có khách đến thật trong kỳ, gồm khách vãng lai. Một khách đến hai lần là hai lượt.', VISIT, _visits('den'), None),
    'lich': ('Lịch trong kỳ', 'Mọi lịch có giờ hẹn trong kỳ, kể cả đã huỷ và chưa tới giờ.', VISIT, _visits(None), None),
    'huy': ('Khách huỷ', 'Lịch bị huỷ có báo trước.', VISIT, _visits('huy'), None),
    'khong': ('Tỷ lệ không đến', 'Số lịch khách không đến chia cho số lịch đặt trước đã qua. Lịch của ngày đã qua mà chưa ai ghi kết quả cũng tính là không đến. Không tính khách vãng lai.', VISIT, _visits('khong'), None),
    'moi': ('Khách mới', 'Khách đến lần đầu trong kỳ. Data chưa đến thì không tính.', [KH, ('Đến lần đầu', 'D'), ('Nguồn', 't')], lambda v: _customers(v, v.fresh(v.a, v.b)), KHACH),
    've': ('Khách quay lại', 'Trong số khách đến lần đầu, bao nhiêu người đến lại trong {back_days} ngày. Phải chờ đủ {back_days} ngày mới biết, nên kỳ này xét những người đến lần đầu sớm hơn đúng {back_days} ngày.', [KH, ('Đến lần đầu', 'D'), ('Đến lại', 'D'), ('Kết quả', 't')], _back, None),
    'tb': ('Trung bình một đơn', 'Giá trị các đơn duyệt trong kỳ chia số đơn.', ORDER + [('Giá trị', 'd')], lambda v: _orders(v, lambda c: _order(c) + [int(c.final_amount)]), None),
    'giam': ('Đã giảm giá', 'Chênh lệch giữa giá gốc và giá bán của các đơn duyệt trong kỳ.', ORDER + [('Giá gốc', 'd'), ('Đã giảm', 'd')],
             lambda v: [r for r in _orders(v, lambda c: _order(c) + [int(c.total_amount), int(c.total_amount - c.final_amount)]) if r[5] > 0], None),
    'hoan': ('Đã hoàn khách', 'Tiền đã chi trả lại khách trong kỳ, gồm hoàn cọc.', [('Mã phiếu', 't'), KH, ('Ngày chi', 'D'), ('Lý do', 't'), ('Số tiền', 'd')],
             lambda v: [[r.code, kh(r.customer_id, r.customer.full_name), r.paid_at, r.reason, int(r.amount)] for r in Refund.objects.filter(v.q(), status='paid', paid_at__range=(v.a, v.b)).select_related('customer').order_by('-paid_at')], None),
    'buoi': ('Buổi đã làm', 'Buổi trong gói đã trừ cho khách trong kỳ.', [KH, NG, ('Dịch vụ', 't'), ('Người làm', 't')],
             lambda v: [[kh(s.course.customer_id, s.course.customer.full_name), s.date, s.course.service.name, ', '.join(dict.fromkeys(u.display_name for u in (s.appointment and s.appointment.bs_dieu_tri, s.appointment and s.appointment.ktv or s.ktv) if u))]
                        for s in TreatmentSession.objects.filter(v.q('appointment__clinic'), is_deleted=False, date__range=(v.a, v.b)).select_related('course__customer', 'course__service', 'appointment__bs_dieu_tri', 'appointment__ktv', 'ktv').order_by('-date', '-id')], None),
    'hao': ('Thất thoát kho', 'Hàng huỷ cộng hàng thiếu khi kiểm kho, tính theo giá vốn lúc đó.', [('Hàng', 't'), NG, ('Việc', 't'), ('Số lượng', 'n'), ('Giá trị', 'd')],
            lambda v: [[m.product.name, day_of(m.created_at), m.get_reason_display(), -m.change, int(-m.change * m.cost_at_time)] for m in StockMovement.objects.filter(v.q(), created_at__date__range=(v.a, v.b), reason__in=('huy', 'kiem_ke'), change__lt=0).select_related('product')], ('/ketoan?tab=sokho', 'Mở Sổ kho')),
    # việc cần xử lý
    'qua_han': ('Khách nợ quá hạn', 'Đơn còn nợ mà đã qua ngày hẹn trả.', [('Mã đơn', 't'), KH, ('Hẹn trả', 'D'), ('Người bán', 't'), ('Còn nợ', 'd')],
                lambda v: [[don(x['id'], x['no']), kh(x['customer'], x['name']), x['due'], x['seller'], x['debt']] for x in v.debts() if x['due'] and x['due'] < v.today], NO),
    'vang': ('Khách còn buổi, lâu chưa đến', 'Khách còn buổi chưa làm, quá {idle_days} ngày chưa đến và chưa có lịch sắp tới.', [KH, ('Buổi còn lại', 'n'), ('Đến gần nhất', 'D')], lambda v: [[kh(c.pk, c.full_name), n, d] for c, n, d in idle(v)], ('/cskh?tab=viec', 'Mở CSKH')),
    'data_cham': ('Data để quá {late_hours} giờ chưa gọi', 'Tính trong giờ gọi khách, từ lúc giao cho Tele đang giữ.', [KH, ('Tele đang giữ', 't'), ('Nhận lúc', 'T'), ('Đã chờ', 'm')],
                  lambda v: [[kh(c.pk, c.full_name), c.tele.display_name if c.tele else 'Chưa giao', c.tele_at or c.created_at, n] for c, n in late_leads(v)], ('/tele?tab=viec', 'Mở Tele')),
    'kn_han': ('Khiếu nại quá hạn', 'Phiếu chưa xong mà đã qua hạn xử lý.', [('Mã', 't'), KH, ('Hạn', 'T'), ('Phụ trách', 't')],
               lambda v: [[c.code, kh(c.customer_id, c.customer.full_name) if c.customer else c.contact, c.due_at, c.assignee.display_name if c.assignee else 'Chưa giao'] for c in late_complaints(v)], ('/cskh?tab=khieunai', 'Mở Khiếu nại')),
    'hang_thieu': ('Hàng dưới mức tối thiểu', 'Số dùng được, không tính lô đã hết hạn, bằng hoặc dưới mức tối thiểu của cơ sở.', [('Hàng', 't'), ('Cơ sở', 't'), ('Còn', 'n'), ('Tối thiểu', 'n')], lambda v: [[p.name, c.name, n, m] for p, c, n, m in low_stock(v)], ('/ketoan?tab=ton', 'Mở Tồn kho')),
    'cho_xn': ('Tiền chờ kế toán xác nhận', 'Lần thu, phiếu cọc đã ghi mà chưa ai xác nhận.', [NG, ('Mã', 't'), KH, ('Số tiền', 'd'), ('Người ghi', 't')], lambda v: [[d, code, kh(c.pk, c.full_name), n, u] for d, code, c, n, u in waiting_money(v)], ('/ketoan?tab=can', 'Mở Cần xử lý')),
    **{f'nhom.{k}': (t, 'Ngày đến và tiền tính trong các cơ sở đang xem. Tiền là 12 tháng gần nhất.', [KH, ('Số ngày đã đến', 'n'), ('Đến gần nhất', 'D'), ('Chi 12 tháng', 'd')], _group(k), KHACH)
       for k, t in (('than', 'Khách thân thiết'), ('chi', 'Khách chi nhiều'), ('mot', 'Khách mới đến một lần'), ('3t', '3 đến 6 tháng chưa đến'), ('6t', 'Trên 6 tháng chưa đến'))},
}
TODO = ('qua_han', 'vang', 'data_cham', 'kn_han', 'hang_thieu', 'cho_xn')
FREE = {'den', 'lich', 'huy', 'khong', 'moi', 've', 'buoi', 'vang', 'data_cham', 'kn_han', 'hang_thieu'}        # không có tiền


def fill(text):
    for k, s in {'{back_days}': 'report.back_days', '{idle_days}': 'report.idle_days', '{late_hours}': 'lead.late_hours'}.items():
        text = text.replace(k, str(get_setting(s)))
    return text


def may(v, key):
    return v.profit if key == 'lai' else key in FREE or v.money


def detail(v, key):
    if key not in DEF:
        fail('Không có số này.')
    name, how, cols, fn, go = DEF[key]
    rows = fn(v)
    i = len(cols) - 1
    total = sum(int((r[i]['v'] if isinstance(r[i], dict) else r[i]) or 0) for r in rows) if cols[i][1] == 'd' and key not in ('lai',) else None
    return {'title': fill(name), 'how': fill(how), 'card': table('', cols, rows[:CAP]), 'count': len(rows), 'cap': CAP, 'total': total, 'go': go}


def todo(v):
    """Việc cần xử lý của các cơ sở đang xem, tính tới lúc này."""
    out = []
    for k in TODO:
        if may(v, k):
            d = detail(v, k)
            out.append({'key': k, 'label': d['title'], 'count': d['count'], 'money': d['total'] if k in ('qua_han',) else None, 'tone': 'rd' if d['count'] and k in ('qua_han', 'kn_han', 'data_cham') else 'wa' if d['count'] else ''})
    return {'type': 'todo', 'title': 'Cần xử lý', 'rows': out}
