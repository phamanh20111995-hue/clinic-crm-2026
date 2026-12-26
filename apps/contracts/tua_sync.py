"""Dong bo chia tua cho 1 buoi (Appointment) theo nguoi dang gan — maker-checker 2 lop.
Goi tu: checkout (tao lan dau) va updateAppointment khi doi nguoi tren buoi da check-out."""

import logging

from django.db import transaction

from apps.cauhinh.services import get_setting

logger = logging.getLogger(__name__)


def _after_commit(fn):
    """Tin nhan/thong bao chi gui khi du lieu da luu xong. Gui hong -> ghi log, khong huy viec chinh."""
    def run():
        try:
            fn()
        except Exception:
            logger.exception('Gui thong bao tua that bai')
    transaction.on_commit(run)


# (role TuaAllocation, field tren Appointment)
# BS tu van / BS dieu tri / KTV: co tien tua theo dich vu.
# SALE: van theo doi (tiep tua); co tinh tien hay khong theo Cai dat 'comm.sale_tua' (mac dinh khong, ho an doanh so).
ROLE_FIELDS = [
    ('BS_TU_VAN', 'doctor'),
    ('BS_DIEU_TRI', 'bs_dieu_tri'),
    ('KTV', 'ktv'),
    ('SALE', 'sale'),
]
# Tua DIEU TRI (BS dieu tri + KTV) chi chia khi luot DA sang chang dieu tri (khach chot -> chuyen dieu tri).
# Chang tu van chi chia Sale + BS tu van. Khach chua chot -> KHONG co tua dieu tri.
DIEU_TRI_ROLES = {'BS_DIEU_TRI', 'KTV'}
DIEU_TRI_STAGES = ('waiting_treat', 'in_progress', 'done')


def _notify(user, title, body, data=None):
    def send():
        from apps.chat.notifications import send_notification
        send_notification(user, 'general', title, body=body, data=data or {})
    _after_commit(send)


def _tua_msg(alloc):
    """Gửi tin tua (có nút Đồng ý/Từ chối) vào kênh Hệ thống của người nhận."""
    def send():
        from apps.chat.tua_messages import post_tua_message
        post_tua_message(alloc)
    _after_commit(send)


def _recall_msg(alloc):
    """Thu hồi tin tua khi phần tua bị hủy/điều chỉnh (như Zalo)."""
    def send():
        from apps.chat.tua_messages import recall_tua_message
        recall_tua_message(alloc)
    _after_commit(send)


def _log(alloc, event, reason=''):
    """Ghi nhật ký sự kiện tua vào kênh giám sát QL/CDN/KT."""
    def send():
        from apps.chat.tua_messages import log_tua
        log_tua(alloc, event, reason)
    _after_commit(send)


def _notify_mgrs(title, body, data=None):
    """Chuông nổi bật cho Quản lý + Kế toán (việc cần chú ý)."""
    def send():
        from apps.chat.notifications import send_notification_to_roles
        send_notification_to_roles(['QUAN_LY', 'CHU_DN', 'KE_TOAN'], 'general', title, body=body, data=data or {})
    _after_commit(send)


def sync_tua_allocations(appt, actor=None):
    """Dong bo TuaAllocation theo doctor/bs_dieu_tri/ktv/sale hien tai cua buoi.
    - Nguoi moi  -> tao dong 'cho_xac_nhan' + thong bao.
    - Doi nguoi  -> dong nguoi cu -> 'huy' + thong bao; nguoi moi -> dong moi.
    - Go nguoi   -> dong -> 'huy' + thong bao.
    KHONG dung so tua cua dong da co (de giu xac nhan); chi sua so qua endpoint edit."""
    from .models import TuaAllocation
    default_amount, svc_name = 0, ''
    if appt.service_id:
        try:
            default_amount = int(appt.service.tua_rate or 0)
            svc_name = appt.service.name
        except Exception:
            pass
    khach = (appt.customer.full_name if appt.customer_id else '') or ''
    created, cancelled = 0, 0
    reached_dt = appt.status in DIEU_TRI_STAGES   # da sang chang dieu tri chua
    no_work = appt.status == 'cancelled'          # huy / khong den -> khong ai lam -> HUY HET tua

    for role, field in ROLE_FIELDS:
        uid = getattr(appt, field + '_id', None)
        # Huy/khong den: khach khong toi -> huy het tua (ke ca tu van).
        # Chua chot: tu van ĐA dien ra -> giu tua tu van; chi huy tua dieu tri (chua toi dieu tri).
        if no_work:
            uid = None
        elif role in DIEU_TRI_ROLES and not reached_dt:
            uid = None
        qs = TuaAllocation.objects.filter(appointment=appt, role=role)
        role_label = dict(TuaAllocation.ROLE_CHOICES)[role]
        if uid:
            # Huy cac dong cung role nhung khac nguoi (chia nham -> chia lai)
            for a in qs.exclude(user_id=uid).exclude(status='huy'):
                a.status = 'huy'
                a.save(update_fields=['status'])
                cancelled += 1
                _recall_msg(a)
                _log(a, 'thu_hoi')
                _notify_mgrs('Tua bị thu hồi',
                             f'Phần tua {role_label} buổi "{khach}" đã được điều chỉnh/chia lại.',
                             {'appointment': appt.id, 'tua_id': a.id})
                _notify(a.user, 'Tua đã hủy',
                        f'Phần tua {role_label} buổi "{khach}" đã được điều chỉnh/hủy.',
                        {'appointment': appt.id})
            # Dong cho nguoi hien tai
            amt = 0 if role == 'SALE' and not get_setting('comm.sale_tua', appt.clinic_id) else default_amount
            alloc = qs.filter(user_id=uid).first()
            if alloc is None:
                alloc = TuaAllocation.objects.create(
                    appointment=appt, user_id=uid, role=role,
                    service_name=svc_name, amount=amt,
                    status='cho_xac_nhan', created_by=actor,
                )
                created += 1
                _tua_msg(alloc)
                _log(alloc, 'chia')
                _notify(alloc.user, 'Xác nhận tua',
                        f'Bạn được chia tua {role_label} buổi "{khach}". Vui lòng xác nhận.',
                        {'appointment': appt.id, 'tua_id': alloc.id})
            elif alloc.status == 'huy':
                # Chia lai dung nguoi cu da tung bi huy — gui tin moi
                alloc.status = 'cho_xac_nhan'
                alloc.save(update_fields=['status'])
                _tua_msg(alloc)
                _log(alloc, 'chia')
                _notify(alloc.user, 'Xác nhận tua',
                        f'Bạn được chia lại tua {role_label} buổi "{khach}". Vui lòng xác nhận.',
                        {'appointment': appt.id, 'tua_id': alloc.id})
        else:
            # Khong con ai o role nay -> huy het dong dang active
            for a in qs.exclude(status='huy'):
                a.status = 'huy'
                a.save(update_fields=['status'])
                cancelled += 1
                _recall_msg(a)
                _log(a, 'thu_hoi')
                _notify_mgrs('Tua bị thu hồi',
                             f'Phần tua {role_label} buổi "{khach}" của {(a.user.get_full_name() or a.user.email) if a.user_id else "—"} đã bị gỡ.',
                             {'appointment': appt.id, 'tua_id': a.id})
                _notify(a.user, 'Tua đã hủy',
                        f'Phần tua {role_label} buổi "{khach}" đã bị gỡ.',
                        {'appointment': appt.id})

    return {'created': created, 'cancelled': cancelled}
