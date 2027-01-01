"""Một cửa đổi trạng thái lượt hẹn. Mọi nơi (danh sách, bảng, buổi khám, đón khách) đều gọi move().

Trừ hoặc hoàn buổi, chia tua, dọn phần điều trị và nhật ký đi cùng một giao dịch: hỏng một khâu thì không khâu nào được lưu."""
import logging

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.audit.services import log
from apps.cauhinh.services import get_setting

from . import visit
from .models import Appointment

logger = logging.getLogger(__name__)
ENDED = ('cancelled', 'chua_chot')


def sync_tua(appt, actor):
    """Chia tua. Hỏng thì báo rõ và huỷ cả thao tác, không lưu nửa vời."""
    from apps.contracts.tua_sync import sync_tua_allocations
    try:
        sync_tua_allocations(appt, actor=actor)
    except Exception:
        logger.exception('Chia tua that bai, lich hen %s', appt.pk)
        raise ValidationError({'detail': 'Không chia được tua nên chưa lưu gì. Thử lại, vẫn lỗi thì báo kỹ thuật.'})


def _label(status, reason=''):
    return 'Không đến' if status == 'cancelled' and reason == 'khong_den' else dict(Appointment.STATUS_CHOICES)[status]


@transaction.atomic
def move(appt, user, new, course_ids=None, no_session='', note='', workers=None):
    """Đổi trạng thái. Các trường khác của appt gán sẵn trước khi gọi. Trả về số buổi vừa trừ (chỉ có khi khách về)."""
    from apps.contracts.sessions import cancel_sessions, record_sessions
    from apps.inventory import visits as materials
    old, now, count, extra = Appointment.objects.select_for_update().values_list('status', flat=True).get(pk=appt.pk), timezone.now(), 0, ''
    held = list(appt.machines.all()) if old == 'in_progress' else []
    appt.status = new
    if new == 'done' and old != 'done':
        ids = appt.treatment_course_ids if course_ids is None else course_ids
        no_session = (no_session or '').strip()[:300]
        if appt.is_treatment and not ids and not no_session and get_setting('appt.session_reason', appt.clinic_id):
            raise ValidationError({'detail': 'Buổi điều trị này chưa chọn gói để trừ. Chọn gói, hoặc ghi lý do không trừ buổi.', 'need_reason': True})
        appt.checked_out_at, appt.no_session_reason = now, no_session
        if course_ids is not None:
            appt.treatment_course_ids = list(ids)
    if old == 'done' and new != 'done':
        extra = f', hoàn {cancel_sessions(appt, user, "Mở lại lượt đã về")} buổi'
        appt.checked_out_at, appt.no_session_reason = None, ''
        materials.undo(appt, user)
    if new in ENDED:                   # không tới chặng điều trị thì không giữ phần điều trị. Phần tư vấn vẫn giữ
        appt.treatment_room = appt.bs_dieu_tri = appt.ktv = None
        appt.machines.clear()
    appt.save()
    if new == 'done' and old != 'done':
        count = record_sessions(appt, appt.treatment_course_ids, date=timezone.localdate(now), actor=user, workers=workers)
        extra = (f', trừ {count} buổi' if count else '') + (f', không trừ buổi: {appt.no_session_reason}' if appt.no_session_reason else '')
        visit.chart_done(appt, user)
        materials.use(appt, user)
    if held and new != old:
        visit.tell_next(appt, held)
    sync_tua(appt, user)
    if old != new:
        why = appt.end_reason.name if new in ENDED and appt.end_reason else ''
        log(user, 'appointment.reopen' if old == 'done' else 'appointment.status', appt,
            summary=('Mở lại lượt đã về' if old == 'done' else _label(new, appt.cancel_reason)) + extra,
            changes={'status': [old, new]}, reason=', '.join(x for x in (why, appt.cancel_note if new in ENDED else '', note) if x))
    return count
