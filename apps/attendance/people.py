"""Ai thuộc bộ phận nào của công ty, ai nhận việc được nhờ. Danh sách bộ phận: Cài đặt > Bộ phận (danh mục work_dept)."""
from django.contrib.auth import get_user_model

from apps.cauhinh.services import catalog_items

OWNER = 'CHU_DN'


def dept_of(user):
    """Mã bộ phận. Vai tự tạo được xếp riêng thì theo nó, không thì theo vai gốc. Rỗng: chưa xếp."""
    items = catalog_items('work_dept')
    for key in dict.fromkeys((user.role_key, user.role)):
        for i in items:
            if key in i.data.get('roles', []):
                return i.code
    return ''


def active_users():
    return get_user_model().objects.filter(is_active=True).order_by('first_name', 'last_name', 'id')


def receivers(code, people=None):
    """Người nhận việc nhờ của một bộ phận: người chọn trong Cài đặt, không thì vai nhận việc, không có ai thì Quản lý, rồi Chủ doanh nghiệp."""
    people = list(active_users()) if people is None else people
    if code == 'mkt':
        from apps.quyen.services import can
        return [u for u in people if u.role != OWNER and can(u, 'mkt.manage') and dept_of(u) == 'mkt'] or [u for u in people if u.role in ('QUAN_LY', OWNER)]
    data = next((i.data for i in catalog_items('work_dept') if i.code == code), {})
    chosen = [u for u in people if u.pk == data.get('who')]
    return chosen or [u for u in people if u.role in data.get('take', []) or u.role_key in data.get('take', [])] \
        or [u for u in people if u.role == 'QUAN_LY'] or [u for u in people if u.role == OWNER]
