"""MỘT nơi định nghĩa tiền của đơn. Bảng khách, hồ sơ, thẻ số, công nợ, đặt cọc đều gọi vào đây.

- Chỉ đơn ĐÃ DUYỆT mới tính. Nháp, chờ duyệt, từ chối, đã huỷ, đã xoá: không tính.
- Khách đã trả = các phiếu thu còn hiệu lực (gồm trả góp đã chốt) + cọc đã trừ vào đơn.
- Hoàn tiền: giá trị buổi trả lại bớt khỏi giá trị đơn, tiền hoàn (kèm phí) bớt khỏi phần đã trả.
- Còn nợ = giá trị đơn − khách đã trả.
"""
from django.db.models import Sum

from .models import Contract, Deposit, Payment, Refund


def sold(**where):
    return Contract.objects.filter(approval_status='approved', is_deleted=False, **where)


def order_paid(contract):
    return int(contract.held_amount)


def order_debt(contract):
    return contract.net_amount - order_paid(contract) if contract.approval_status == 'approved' else 0


def customer_orders(customer):
    """Đơn đã duyệt của khách, đọc một lần cho cả dòng."""
    if not hasattr(customer, '_sold_orders'):
        customer._sold_orders = list(sold(customer=customer).prefetch_related('payments', 'applied_deposits', 'refunds'))
    return customer._sold_orders


def totals(orders):
    """{'value', 'paid', 'debt'} của danh sách đơn đã duyệt."""
    value, paid = sum(o.net_amount for o in orders), sum(order_paid(o) for o in orders)
    return {'value': value, 'paid': paid, 'debt': value - paid}


def sums(qs):
    """Như totals nhưng cộng ngay trong cơ sở dữ liệu, dùng cho thẻ số."""
    ids = qs.order_by().values('pk')
    value = int(qs.aggregate(s=Sum('final_amount'))['s'] or 0)
    paid = int(Payment.objects.filter(contract__in=ids).aggregate(s=Sum('total'))['s'] or 0)
    back = Refund.objects.filter(contract__in=ids, status='paid').aggregate(v=Sum('value'), a=Sum('amount'), f=Sum('fee'))
    value -= int(back['v'] or 0)
    paid -= int((back['a'] or 0) + (back['f'] or 0))
    paid += int(Deposit.objects.filter(applied_contract__in=ids, status='da_dung', is_deleted=False).aggregate(s=Sum('amount'))['s'] or 0)
    return {'value': value, 'paid': paid, 'debt': value - paid}
