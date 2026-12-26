"""Tách người ghi và người xác nhận tiền (phiếu thu, phiếu cọc). Một chỗ quyết, mọi API gọi vào đây."""
from django.utils import timezone

from apps.audit.models import ActivityLog
from apps.cauhinh.services import get_setting
from apps.quyen.services import can


def _last_editor(obj):
    """Người sửa số gần nhất cũng coi như người ghi: sửa phiếu của người khác rồi tự xác nhận cũng bị chặn."""
    return (ActivityLog.objects.filter(target_type=obj._meta.label_lower, target_id=obj.pk, action__endswith='.edit')
            .values_list('actor_id', flat=True).first())


def is_recorder(user, obj):
    return user.id in (obj.received_by_id, _last_editor(obj))


def can_verify(user, obj, perm):
    return can(user, perm) and not (get_setting('pay.separate_verify') and is_recorder(user, obj))


def initial_status(user, recorder_id):
    """Trạng thái lúc tạo lần thu. user: người đang bấm (người ghi, hoặc người duyệt hợp đồng)."""
    ok = can(user, 'payments.verify') and not (get_setting('pay.separate_verify') and recorder_id == user.id)
    return {'verify_status': 'da_xac_nhan', 'verified_by': user, 'verified_at': timezone.now()} if ok else {
        'verify_status': 'cho_xac_nhan', 'verified_by': None, 'verified_at': None}


SELF_VERIFY = 'Không tự xác nhận phiếu mình ghi hoặc vừa sửa. Cần người khác xác nhận.'
