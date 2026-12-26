"""Ai duoc mo ho so 1 khach — MOT CHO DUY NHAT, cac man lam sang dung chung (phieu TT51, so do, ho so 360)."""
from django.db.models import Q

from .models import Customer

def in_charge_q(user):
    """Lich hen gan cho nguoi nay (tu van / dieu tri / KTV)."""
    return Q(doctor=user) | Q(bs_dieu_tri=user) | Q(ktv=user)


def clinical_customer_ids(user):
    """ID khach ma BS/KTV co it nhat 1 lich gan cho minh."""
    from apps.appointments.models import Appointment
    return Appointment.objects.filter(in_charge_q(user)).values('customer_id')


def get_viewable_customer(user, customer_id):
    """Tra khach neu trong pham vi duoc xem (quyen 'customers.read'), nguoc lai None
    (view tra 404, khong lo khach co ton tai)."""
    from .views import _customer_queryset
    return _customer_queryset(user).filter(pk=customer_id).first()
