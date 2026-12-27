from datetime import timedelta, datetime
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.audit.services import diff, log, snapshot
from apps.cauhinh.period import in_period
from apps.cauhinh.services import catalog_items, check_methods
from apps.quyen.services import can, contract_q, scope
from .verify import SELF_VERIFY, can_verify, initial_status
from .models import Contract, Payment, Installment, ContractCredit, CashReconciliation
from .cashbook import balance, opening
from .money import order_debt, order_paid

RECON_LOG_FIELDS = ('so_sach', 'tien_dem', 'lech', 'note')
PAYMENT_LOG_FIELDS = ('total', 'cash_amount', 'transfer_amount', 'received_at', 'note', 'verify_status', 'verify_note')


def _day(v):
    try:
        return datetime.strptime(v, '%Y-%m-%d').date()
    except (ValueError, TypeError):
        raise serializers.ValidationError({'detail': 'Ngày không hợp lệ.'})


def _num(v):
    try:
        return int(round(float(v or 0)))
    except (TypeError, ValueError):
        return 0


def _disbursement_date(start, days, skip):
    """Ngày tiền về: đếm `days` ngày làm việc kể từ hôm sau, không đếm các thứ trong `skip`."""
    d = start
    while days or d.weekday() in skip:
        d += timedelta(days=1)
        if days and d.weekday() not in skip:
            days -= 1
    return d


def build_installment(payment, inst_payload, r_date):
    """Tao 1 Installment tu payload: tach phi/lai theo ben chiu, tinh pk_net, trang thai giai ngan.
    Dung chung cho luong THU TIEN (thu no) va luong DUYET HD (tra gop luc tao)."""
    name = (inst_payload.get('provider') or '').strip()
    partner = next((i.data for i in catalog_items('instal_partner') if i.name.lower() == name.lower()), {})
    provider_type = partner.get('type') or inst_payload.get('provider_type') or 'vay_tieu_dung'
    principal = _num(inst_payload.get('principal')) or int(payment.installment_amount)
    conversion_fee = _num(inst_payload.get('conversion_fee'))
    interest = _num(inst_payload.get('interest'))
    fee_bearer = inst_payload.get('fee_bearer', 'khach')
    interest_bearer = inst_payload.get('interest_bearer', 'khach')

    # Tach phi chuyen doi theo ben chiu
    if fee_bearer == 'pk':
        fee_pk, fee_khach = conversion_fee, 0
    elif fee_bearer == 'khach':
        fee_pk, fee_khach = 0, conversion_fee
    else:  # chia
        fee_pk = _num(inst_payload.get('fee_pk'))
        fee_khach = _num(inst_payload.get('fee_khach'))

    # Tach lai theo ben chiu (PK chiu lai = hoan lai cho khach)
    if interest_bearer == 'pk':
        interest_pk, interest_khach = interest, 0
    elif interest_bearer == 'khach':
        interest_pk, interest_khach = 0, interest
    else:  # chia
        interest_pk = _num(inst_payload.get('interest_pk'))
        interest_khach = _num(inst_payload.get('interest_khach'))

    pk_cost = fee_pk + interest_pk
    pk_net = principal - pk_cost

    if provider_type == 'the_tin_dung':
        inst_status, expected_date, actual_date = 'da_ve', r_date, r_date
    else:  # vay_tieu_dung -> cho giai ngan
        inst_status, expected_date, actual_date = 'cho_giai_ngan', _disbursement_date(r_date, partner.get('days', 1), partner.get('skip', (4, 5, 6))), None

    return Installment.objects.create(
        payment=payment,
        provider=name,
        ref_no=inst_payload.get('ref_no', ''),
        provider_type=provider_type,
        principal=principal,
        conversion_fee=conversion_fee,
        fee_bearer=fee_bearer, fee_pk=fee_pk, fee_khach=fee_khach,
        interest=interest, interest_bearer=interest_bearer,
        interest_pk=interest_pk, interest_khach=interest_khach,
        pk_net=pk_net, pk_cost=pk_cost,
        status=inst_status, expected_date=expected_date, actual_date=actual_date,
    )


class InstallmentOutSerializer(serializers.ModelSerializer):
    provider_type_display = serializers.CharField(source='get_provider_type_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    fee_bearer_display = serializers.CharField(source='get_fee_bearer_display', read_only=True)
    interest_bearer_display = serializers.CharField(source='get_interest_bearer_display', read_only=True)

    class Meta:
        model = Installment
        fields = [
            'id', 'provider', 'ref_no', 'provider_type', 'provider_type_display',
            'principal', 'conversion_fee', 'fee_bearer', 'fee_bearer_display', 'fee_pk', 'fee_khach',
            'interest', 'interest_bearer', 'interest_bearer_display', 'interest_pk', 'interest_khach',
            'pk_net', 'pk_cost', 'status', 'status_display',
            'expected_date', 'actual_date', 'created_at',
        ]
        read_only_fields = fields


class PaymentOutSerializer(serializers.ModelSerializer):
    received_by_name = serializers.CharField(source='received_by.display_name', read_only=True)
    installments = InstallmentOutSerializer(many=True, read_only=True)
    contract_no = serializers.CharField(source='contract.contract_no', read_only=True)
    verify_status_display = serializers.CharField(source='get_verify_status_display', read_only=True)
    verified_by_name = serializers.CharField(source='verified_by.display_name', read_only=True)
    void_by_name = serializers.CharField(source='void_by.display_name', read_only=True, default='')

    class Meta:
        model = Payment
        fields = [
            'id', 'contract', 'contract_no', 'total',
            'cash_amount', 'transfer_amount', 'card_amount', 'card_fee', 'card_ref', 'installment_amount',
            'received_at', 'received_by', 'received_by_name',
            'note', 'created_at', 'installments',
            'verify_status', 'verify_status_display', 'verified_by', 'verified_by_name', 'verified_at', 'verify_note',
            'void_at', 'void_by_name', 'void_reason',
        ]
        read_only_fields = fields


def _mark_payment_received(pay, actual):
    """Tra gop ve ket -> neu payment thuan tra gop (chua co received_at), ghi ngay ve lam received_at
    de thong ke doanh thu neo dung ky tien ve."""
    if pay.received_at is None and int(pay.cash_amount) == 0 and int(pay.transfer_amount) == 0:
        try:
            pay.received_at = datetime.strptime(actual, '%Y-%m-%d').date()
        except (ValueError, TypeError):
            pay.received_at = timezone.localdate()
        pay.save(update_fields=['received_at'])


def _recompute_payment_status(contract):
    back = sum(r.amount + r.fee for r in contract.paid_refunds)
    paid = sum(p.total for p in contract.payments.all()) - back
    if paid <= 0 and not back:
        contract.payment_status = 'pending'
    elif paid >= contract.net_amount:
        contract.payment_status = 'received'
    else:
        contract.payment_status = 'partial'
    contract.save(update_fields=['payment_status'])


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def contract_payments(request, pk):
    """GET: lich su thu cua HD. POST: thu tien (TM + CK + tra gop)."""
    sc = scope(request.user, 'contracts.read')
    if not sc:
        return Response({'detail': 'Bạn không có quyền xem phần tiền.'}, status=403)
    contract = Contract.objects.filter(contract_q(request.user, sc), pk=pk, is_deleted=False).first()
    if not contract:
        return Response({'detail': 'Khong tim thay hop dong.'}, status=404)

    if request.method == 'GET':
        qs = contract.payments.all().prefetch_related('installments')
        return Response(PaymentOutSerializer(qs, many=True).data)

    # POST -> thu tien
    if not can(request.user, 'payments.create'):
        return Response({'detail': 'Bạn không có quyền thu tiền.'}, status=403)

    if contract.active_refund:
        return Response({'detail': f'Đơn đang có phiếu hoàn tiền {contract.active_refund.code} chưa xong nên chưa thu thêm được.'}, status=400)
    if contract.approval_status != 'approved':
        return Response({'detail': f'Đơn đang ở trạng thái {contract.get_approval_status_display().lower()} nên chưa thu tiền được.'}, status=400)

    data = request.data or {}
    cash = _num(data.get('cash_amount'))
    transfer = _num(data.get('transfer_amount'))
    card = _num(data.get('card_amount'))
    card_info = data.get('card_info') or {}
    inst_amount = _num(data.get('installment_amount'))
    if cash < 0 or transfer < 0 or card < 0 or inst_amount < 0:
        return Response({'detail': 'So tien khong hop le.'}, status=400)
    total = cash + transfer + card + inst_amount
    if total <= 0:
        return Response({'detail': 'Tong tien thu phai lon hon 0.'}, status=400)

    check_methods(contract.clinic_id, {'cash': cash, 'transfer': transfer, 'card': card, 'installment': inst_amount})

    received_at = data.get('received_at') or timezone.localdate().isoformat()
    try:
        r_date = datetime.strptime(received_at, '%Y-%m-%d').date()
    except (ValueError, TypeError):
        r_date = timezone.localdate()

    inst_payload = data.get('installment') or None
    if inst_amount > 0 and not inst_payload:
        return Response({'detail': 'Thieu thong tin tra gop.'}, status=400)

    with transaction.atomic():
        payment = Payment.objects.create(
            contract=contract,
            total=total,
            cash_amount=cash,
            transfer_amount=transfer,
            card_amount=card,
            card_fee=_num(card_info.get('fee')),
            card_ref=card_info.get('ref', ''),
            installment_amount=inst_amount,
            received_at=r_date,
            received_by=request.user,
            note=data.get('note', ''),
            **initial_status(request.user, request.user.id),
        )

        if inst_amount > 0:
            build_installment(payment, inst_payload, r_date)

        _recompute_payment_status(contract)

    return Response(PaymentOutSerializer(payment).data, status=201)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def cong_no_list(request):
    """Danh sach HD da duyet con du no (final_amount - tong da thu > 0)."""
    sc = scope(request.user, 'customers.view_debt')
    if not sc:
        return Response({'detail': 'Bạn không có quyền xem phần tiền.'}, status=403)
    qs = (Contract.objects
          .filter(contract_q(request.user, sc), is_deleted=False, approval_status='approved')
          .select_related('customer')
          .prefetch_related('payments', 'applied_deposits', 'refunds'))
    data = []
    for c in qs:
        paid = order_paid(c)                # gom coc da tru, giong ho so khach
        remaining = order_debt(c)
        if remaining <= 0:
            continue
        data.append({
            'contract_id': c.id,
            'contract_no': c.contract_no,
            'customer_name': c.customer.full_name,
            'customer_phone': c.customer.phone,
            'final_amount': c.net_amount,
            'paid': int(paid),
            'remaining': remaining,
            'created_at': c.created_at,
        })
    return Response(data)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def installment_list(request):
    """Theo doi khoan tra gop. Loc ?status= & ?provider_type="""
    sc = scope(request.user, 'contracts.read')
    if not sc:
        return Response({'detail': 'Bạn không có quyền xem phần tiền.'}, status=403)
    qs = (Installment.objects
          .filter(contract_q(request.user, sc, 'payment__contract__'))
          .select_related('payment', 'payment__contract', 'payment__contract__customer')
          .all())
    status_f = request.query_params.get('status')
    if status_f:
        qs = qs.filter(status=status_f)
    provider_type = request.query_params.get('provider_type')
    if provider_type:
        qs = qs.filter(provider_type=provider_type)
    data = []
    for inst in qs:
        row = InstallmentOutSerializer(inst).data
        c = inst.payment.contract
        row['contract_id'] = c.id
        row['contract_no'] = c.contract_no
        row['customer_name'] = c.customer.full_name
        data.append(row)
    return Response(data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def confirm_installment(request, pk):
    """Xac nhan 1 khoan tra gop da ve ket."""
    if not can(request.user, 'payments.verify'):
        return Response({'detail': 'Ban khong co quyen xac nhan.'}, status=403)
    with transaction.atomic():
        inst = _settle_installment(request.user, pk, request.data.get('actual_date'))
    if inst is None:
        return Response({'detail': 'Không tìm thấy khoản trả góp, hoặc tiền đã ghi về rồi.'}, status=400)
    return Response(InstallmentOutSerializer(inst).data)


def _settle_installment(user, pk, actual):
    """Tien tra gop da ve. None = khong co hoac da ghi ve truoc do (bam hai lan)."""
    inst = Installment.objects.select_for_update().filter(pk=pk).exclude(status='da_ve').first()
    if not inst:
        return None
    try:
        day = datetime.strptime(actual, '%Y-%m-%d').date() if actual else timezone.localdate()
    except (ValueError, TypeError):
        day = timezone.localdate()
    inst.status, inst.actual_date = 'da_ve', day
    inst.save(update_fields=['status', 'actual_date'])
    _mark_payment_received(inst.payment, day.isoformat())
    log(user, 'installment.settle', inst, summary=f'Tiền trả góp đã về, đơn {inst.payment.contract.contract_no}, {inst.provider}', clinic_id=inst.payment.contract.clinic_id)
    return inst


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def confirm_installments_batch(request):
    """Xac nhan ve ket theo lo. Body: {"ids": [...], "actual_date": "YYYY-MM-DD"}"""
    if not can(request.user, 'payments.verify'):
        return Response({'detail': 'Bạn không có quyền xác nhận.'}, status=403)
    ids = request.data.get('ids') or []
    if not isinstance(ids, list) or not ids:
        return Response({'detail': 'Chưa chọn khoản nào.'}, status=400)
    with transaction.atomic():
        done = [x for x in ids if isinstance(x, int) and _settle_installment(request.user, x, request.data.get('actual_date'))]
    return Response({'updated': len(done)})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def payments_pending(request):
    """Hop thu doi soat: cac lan thu dang cho xac nhan (KT/QL)."""
    if not can(request.user, 'payments.verify'):
        return Response({'detail': 'Khong co quyen.'}, status=403)
    qs = (Payment.objects.filter(verify_status__in=['cho_xac_nhan', 'lech'])
          .select_related('contract', 'contract__customer', 'received_by')
          .prefetch_related('installments'))
    data = []
    for p in qs:
        row = PaymentOutSerializer(p).data
        row['customer_name'] = p.contract.customer.full_name
        row['final_amount'] = int(p.contract.final_amount)
        row['can_i_verify'] = can_verify(request.user, p, 'payments.verify')
        data.append(row)
    return Response(data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def verify_payment(request, pk):
    """QL/KT xac nhan hoac bao lech mot lan thu. Body: {action:'confirm'|'flag', note}."""
    if not can(request.user, 'payments.verify'):
        return Response({'detail': 'Ban khong co quyen doi soat.'}, status=403)
    payment = Payment.objects.select_for_update().filter(pk=pk).first()
    if not payment:
        return Response({'detail': 'Khong tim thay lan thu.'}, status=404)
    if payment.verify_status == 'da_xac_nhan':
        return Response({'detail': 'Lần thu này đã được xác nhận rồi.'}, status=400)
    if not can_verify(request.user, payment, 'payments.verify'):
        return Response({'detail': SELF_VERIFY}, status=403)
    action = (request.data or {}).get('action')
    if action == 'confirm':
        payment.verify_status = 'da_xac_nhan'
    elif action == 'flag':
        payment.verify_status = 'lech'
    else:
        return Response({'detail': "action phai la 'confirm' hoac 'flag'."}, status=400)
    payment.verified_by = request.user
    payment.verified_at = timezone.now()
    payment.verify_note = (request.data or {}).get('note', '')
    payment.save(update_fields=['verify_status', 'verified_by', 'verified_at', 'verify_note'])
    log(request.user, 'payment.verify', payment, clinic_id=payment.contract.clinic_id, reason=payment.verify_note,
        summary=f'{"Xác nhận" if action == "confirm" else "Báo lệch"} lần thu của đơn {payment.contract.contract_no}')
    return Response(PaymentOutSerializer(payment).data)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def payments_mine(request):
    """Cac lan thu do chinh minh ghi (received_by = user). Loc ?verify_status="""
    qs = (Payment.objects.filter(received_by=request.user)
          .select_related('contract', 'contract__customer')
          .prefetch_related('installments')
          .order_by('-received_at', '-created_at'))
    vs = request.query_params.get('verify_status')
    if vs:
        qs = qs.filter(verify_status=vs)
    qs = in_period(qs, request.query_params, 'received_at', keep=Q(verify_status__in=('cho_xac_nhan', 'lech')))
    data = []
    for p in qs:
        row = PaymentOutSerializer(p).data
        row['customer_name'] = p.contract.customer.full_name
        row['final_amount'] = int(p.contract.final_amount)
        data.append(row)
    return Response(data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def edit_payment(request, pk):
    """Nguoi ghi sua lai lan thu (TM/CK) khi bi bao lech -> reset ve 'cho_xac_nhan'.
    V1: khong sua duoc lan thu co tra gop (de KT xu ly tay). Gia tri cu -> moi luu vao nhat ky."""
    payment = Payment.objects.select_for_update().filter(pk=pk).first()
    if not payment:
        return Response({'detail': 'Khong tim thay lan thu.'}, status=404)
    is_owner = payment.received_by_id == request.user.id
    if not (is_owner or can(request.user, 'payments.verify')):
        return Response({'detail': 'Chi nguoi ghi (hoac KT/QL) moi sua duoc.'}, status=403)
    if payment.verify_status not in ('cho_xac_nhan', 'lech'):
        return Response({'detail': 'Chi sua duoc lan thu dang cho xac nhan hoac bi bao lech.'}, status=400)
    if payment.installments.exists():
        return Response({'detail': 'Lan thu co tra gop, can Ke toan xu ly.'}, status=400)

    data = request.data or {}
    cash = _num(data.get('cash_amount'))
    transfer = _num(data.get('transfer_amount'))
    if cash < 0 or transfer < 0:
        return Response({'detail': 'So tien khong hop le.'}, status=400)
    total = cash + transfer + int(payment.card_amount)   # form nay khong sua phan quet the -> giu nguyen
    if total <= 0:
        return Response({'detail': 'Tong tien thu phai lon hon 0.'}, status=400)

    before = snapshot(payment, PAYMENT_LOG_FIELDS)
    received_at = data.get('received_at')
    if received_at:
        try:
            payment.received_at = datetime.strptime(received_at, '%Y-%m-%d').date()
        except (ValueError, TypeError):
            pass

    payment.cash_amount = cash
    payment.transfer_amount = transfer
    payment.installment_amount = 0
    payment.total = total
    if 'note' in data:
        payment.note = data.get('note', '')
    # reset ve cho xac nhan (Sale sua xong -> KT xac nhan lai)
    payment.verify_status = 'cho_xac_nhan'
    payment.verified_by = None
    payment.verified_at = None
    payment.verify_note = ''
    payment.save()
    log(request.user, 'payment.edit', payment, summary=f'Sửa lần thu của HĐ {payment.contract.contract_no}',
        changes=diff(before, snapshot(payment, PAYMENT_LOG_FIELDS)),
        reason=data.get('note', ''), clinic_id=payment.contract.clinic_id)

    _recompute_payment_status(payment.contract)
    return Response(PaymentOutSerializer(payment).data)


REGION_LABELS = {'mien_bac': 'Miền Bắc', 'mien_trung': 'Miền Trung', 'mien_nam': 'Miền Nam'}


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def doanh_thu_chi_tiet(request):
    """Thong ke doanh thu chi tiet theo nguoi/vai tro/co so/mien (neo theo thuc thu).
    Query: from, to (loc Payment.received_at), role, user_id, clinic_id, region, group_by (user|role|clinic|region)."""
    if not can(request.user, 'reports.revenue'):
        return Response({'detail': 'Khong co quyen.'}, status=403)

    p = request.query_params
    d_from, d_to = p.get('from'), p.get('to')
    group_by = p.get('group_by') or 'user'
    if group_by not in ('user', 'role', 'clinic', 'region'):
        group_by = 'user'

    credits = (ContractCredit.objects
               .select_related('contract', 'contract__customer', 'user', 'clinic')
               .filter(contract__is_deleted=False, contract__approval_status='approved'))
    if p.get('role'):
        credits = credits.filter(role=p['role'])
    if p.get('user_id'):
        credits = credits.filter(user_id=p['user_id'])
    if p.get('clinic_id'):
        credits = credits.filter(clinic_id=p['clinic_id'])
    if p.get('region'):
        credits = credits.filter(region=p['region'])
    credits = list(credits)

    contract_ids = {c.contract_id for c in credits}
    pay_qs = Payment.objects.filter(contract_id__in=contract_ids).prefetch_related('installments')
    if d_from:
        pay_qs = pay_qs.filter(received_at__gte=d_from)
    if d_to:
        pay_qs = pay_qs.filter(received_at__lte=d_to)
    # Neo theo tien DA VE ket: tra gop chua giai ngan khong tinh vao thuc thu
    thuthu_map = {}
    for _p in pay_qs:
        thuthu_map[_p.contract_id] = thuthu_map.get(_p.contract_id, 0) + _p.settled_total

    rows, summary = [], {}
    for c in credits:
        tt = thuthu_map.get(c.contract_id, 0)
        if (d_from or d_to) and tt == 0:
            continue  # loc theo ky: bo HD khong co tien ve trong ky
        ct = c.contract
        region_lbl = REGION_LABELS.get(c.region, c.region) if c.region else ''
        rows.append({
            'contract_id': c.contract_id,
            'contract_no': ct.contract_no,
            'customer_name': ct.customer.full_name,
            'user_id': c.user_id,
            'user_name': c.user.display_name if c.user else '',
            'role': c.role,
            'role_display': c.get_role_display(),
            'clinic_name': c.clinic.name if c.clinic_id else '',
            'region': region_lbl,
            'final_amount': int(ct.final_amount),
            'thuc_thu': tt,
        })
        if group_by == 'user':
            key, label = c.user_id, (c.user.display_name if c.user else '—')
        elif group_by == 'role':
            key, label = c.role, c.get_role_display()
        elif group_by == 'clinic':
            key, label = (c.clinic_id or 0), (c.clinic.name if c.clinic_id else '(Chưa gán cơ sở)')
        else:
            key, label = (c.region or ''), (region_lbl or '(Chưa gán miền)')
        g = summary.setdefault(key, {'key': key, 'label': label, 'so_hd': 0, 'thuc_thu': 0})
        g['so_hd'] += 1
        g['thuc_thu'] += tt

    summary_list = sorted(summary.values(), key=lambda x: x['thuc_thu'], reverse=True)
    return Response({'rows': rows, 'summary': summary_list, 'group_by': group_by})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def bank_settlement_list(request):
    """Doi soat tien ve bank: khoan THE (card) chua/da ve bank + TRA GOP chua/da giai ngan.
    Loc ?status=cho|da ; ?kind=the|tragop."""
    if not can(request.user, 'cashbook.manage'):
        return Response({'detail': 'Khong co quyen.'}, status=403)
    status_f = request.query_params.get('status')
    kind_f = request.query_params.get('kind')
    rows = []

    if kind_f in (None, '', 'the'):
        card_qs = (Payment.objects.filter(card_amount__gt=0)
                   .select_related('contract', 'contract__customer', 'received_by'))
        if status_f == 'cho':
            card_qs = card_qs.filter(card_settled=False)
        elif status_f == 'da':
            card_qs = card_qs.filter(card_settled=True)
        for p in card_qs:
            c = p.contract
            rows.append({
                'kind': 'the', 'payment_id': p.id, 'installment_id': None,
                'contract_id': c.id, 'contract_no': c.contract_no, 'customer_name': c.customer.full_name,
                'provider': 'VNPAY', 'ref': p.card_ref,
                'gross': int(p.card_amount), 'phi': int(p.card_fee), 'net': p.card_net,
                'settled': p.card_settled, 'settled_at': p.card_settled_at, 'date': p.received_at,
            })

    if kind_f in (None, '', 'tragop'):
        inst_qs = (Installment.objects
                   .select_related('payment', 'payment__contract', 'payment__contract__customer'))
        if status_f == 'cho':
            inst_qs = inst_qs.exclude(status='da_ve')
        elif status_f == 'da':
            inst_qs = inst_qs.filter(status='da_ve')
        for i in inst_qs:
            c = i.payment.contract
            rows.append({
                'kind': 'tragop', 'payment_id': i.payment_id, 'installment_id': i.id,
                'contract_id': c.id, 'contract_no': c.contract_no, 'customer_name': c.customer.full_name,
                'provider': i.provider, 'ref': i.ref_no,
                'gross': int(i.principal), 'phi': int(i.fee_pk), 'net': int(i.pk_net),
                'settled': i.status == 'da_ve', 'settled_at': i.actual_date, 'date': i.expected_date,
            })

    cho = [r for r in rows if not r['settled']]
    da = [r for r in rows if r['settled']]
    summary = {
        'cho_ve_count': len(cho), 'cho_ve_net': sum(r['net'] for r in cho),
        'da_ve_count': len(da), 'da_ve_net': sum(r['net'] for r in da),
    }
    rows.sort(key=lambda r: (r['settled'], str(r['date'] or '')))
    return Response({'rows': rows, 'summary': summary})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def confirm_card_settled(request, pk):
    """Xac nhan khoan THE da ve bank (quet so du). Body tuy chon: {actual_date}."""
    if not can(request.user, 'cashbook.manage'):
        return Response({'detail': 'Khong co quyen xac nhan.'}, status=403)
    p = Payment.objects.select_for_update().filter(pk=pk, card_amount__gt=0, card_settled=False).first()
    if not p:
        return Response({'detail': 'Không tìm thấy khoản thẻ, hoặc tiền đã ghi về rồi.'}, status=400)
    actual = request.data.get('actual_date') or timezone.localdate().isoformat()
    p.card_settled = True
    try:
        p.card_settled_at = datetime.strptime(actual, '%Y-%m-%d').date()
    except (ValueError, TypeError):
        p.card_settled_at = timezone.localdate()
    p.save(update_fields=['card_settled', 'card_settled_at'])
    log(request.user, 'payment.card_settle', p, summary=f'Tiền thẻ đã về, đơn {p.contract.contract_no}', clinic_id=p.contract.clinic_id)
    return Response({'ok': True, 'id': p.id, 'settled_at': p.card_settled_at})


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def cash_recon(request):
    """Doi soat ket TM cuoi ngay.
    GET ?date=&clinic_id= -> tra so_sach (TM ghi) + ban doi soat da luu (neu co).
    GET (khong date) -> danh sach cac lan doi soat gan day.
    POST {date, clinic_id, tien_dem, note} -> luu, tinh lech = tien_dem - so_sach."""
    if not can(request.user, 'cashbook.manage'):
        return Response({'detail': 'Khong co quyen.'}, status=403)

    if request.method == 'GET':
        date = request.query_params.get('date')
        clinic_id = request.query_params.get('clinic_id') or None
        if date:
            day = _day(date)
            so_sach = balance(day, clinic_id)
            dau_ngay = opening(day, clinic_id)[0]
            ex = CashReconciliation.objects.filter(date=date, clinic_id=clinic_id).first()
            return Response({
                'date': date, 'clinic_id': clinic_id, 'so_sach': so_sach, 'dau_ngay': dau_ngay,
                'existing': ({
                    'id': ex.id, 'tien_dem': int(ex.tien_dem), 'lech': int(ex.lech),
                    'counted_by_name': ex.counted_by.display_name if ex.counted_by else '', 'note': ex.note,
                } if ex else None),
            })
        qs = CashReconciliation.objects.select_related('clinic', 'counted_by').all()[:60]
        return Response([{
            'id': r.id, 'date': r.date, 'clinic_id': r.clinic_id,
            'clinic_name': r.clinic.name if r.clinic_id else '(Chung)',
            'so_sach': int(r.so_sach), 'tien_dem': int(r.tien_dem), 'lech': int(r.lech),
            'counted_by_name': r.counted_by.display_name if r.counted_by else '', 'note': r.note,
        } for r in qs])

    # POST
    data = request.data or {}
    date = data.get('date')
    if not date:
        return Response({'detail': 'Thieu ngay doi soat.'}, status=400)
    clinic_id = data.get('clinic_id') or None
    tien_dem = _num(data.get('tien_dem'))
    day = _day(date)
    so_sach = balance(day, clinic_id)
    lech = tien_dem - so_sach
    if lech and not str(data.get('note') or '').strip():
        return Response({'detail': 'Két lệch thì phải ghi lý do.'}, status=400)
    with transaction.atomic():
        obj = CashReconciliation.objects.select_for_update().filter(clinic_id=clinic_id, date=day).first()
        before = snapshot(obj, RECON_LOG_FIELDS) if obj else None
        obj = obj or CashReconciliation(clinic_id=clinic_id, date=day)
        obj.so_sach, obj.tien_dem, obj.lech, obj.counted_by, obj.note = so_sach, tien_dem, lech, request.user, data.get('note', '')
        obj.save()
        log(request.user, 'cash_recon.save', obj, summary=f'{"Sửa" if before else "Lưu"} đối soát két ngày {day:%d/%m/%Y}',
            changes=diff(before, snapshot(obj, RECON_LOG_FIELDS)) if before else {'lech': [0, lech]}, reason=obj.note)
    return Response({'id': obj.id, 'date': date, 'clinic_id': clinic_id,
                     'so_sach': so_sach, 'tien_dem': tien_dem, 'lech': lech}, status=201)
