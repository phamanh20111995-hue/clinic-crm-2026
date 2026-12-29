"""Quyền của sơ đồ điều trị, đặt một chỗ duy nhất."""
from apps.customers.access import get_viewable_customer
from apps.quyen.services import can

from .models import TreatmentChart

def get_customer_for(user, customer_id):
    return get_viewable_customer(user, customer_id) if can(user, 'charts.read') else None


def can_write(user):
    return can(user, 'charts.update')


def sees_price(user):
    """Bác sĩ, KTV, lễ tân đánh dấu hoặc xem sơ đồ nhưng không thấy tiền."""
    return bool(can(user, 'customers.view_money'))


def can_manage_catalog(user):
    return can(user, 'charts.manage')


def can_remove(user, owner_id):
    """Xoá sơ đồ / ảnh: người tạo (còn quyền ghi) hoặc người có quyền quản lý sơ đồ."""
    return can(user, 'charts.manage') or (can_write(user) and owner_id == user.id)


def get_chart_for(user, chart_id):
    chart = TreatmentChart.objects.filter(pk=chart_id, is_deleted=False).first()
    if chart and get_customer_for(user, chart.customer_id):
        return chart
    return None
