"""Quyền của sơ đồ điều trị, đặt một chỗ duy nhất."""
from apps.accounts.models import MANAGEMENT_ROLES
from apps.customers.access import get_viewable_customer

from .models import TreatmentChart

CHART_WRITE_ROLES = frozenset(['BS', 'SALE', 'LEAD_SALE', 'QUAN_LY', 'CHU_DN'])
CHART_BLOCKED_ROLES = frozenset(['MKT', 'LEAD_MKT', 'TRUC_PAGE', 'LEAD_TRUC_PAGE'])
CATALOG_ADMIN_ROLES = MANAGEMENT_ROLES


def get_customer_for(user, customer_id):
    if user.role in CHART_BLOCKED_ROLES:
        return None
    return get_viewable_customer(user, customer_id)


def can_write(user):
    return user.role in CHART_WRITE_ROLES


def can_manage_catalog(user):
    return user.role in CATALOG_ADMIN_ROLES


def can_remove(user, owner_id):
    """Xoá sơ đồ / ảnh: người tạo (còn quyền ghi) hoặc quản lý."""
    return user.role in MANAGEMENT_ROLES or (can_write(user) and owner_id == user.id)


def get_chart_for(user, chart_id):
    chart = TreatmentChart.objects.filter(pk=chart_id, is_deleted=False).first()
    if chart and get_customer_for(user, chart.customer_id):
        return chart
    return None
