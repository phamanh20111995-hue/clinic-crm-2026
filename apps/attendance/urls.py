from django.urls import path
from . import holidays, views
from .schedule import schedule

urlpatterns = [
    # Chấm công
    path('today/', views.today_attendance, name='attendance-today'),
    path('monthly/', views.monthly_attendance, name='attendance-monthly'),
    path('sync/', views.sync_zkteco, name='attendance-sync'),
    path('manual/', views.manual_attendance, name='attendance-manual'),
    # Ca làm việc
    path('shifts/<int:pk>/', views.ShiftDetailView.as_view(), name='shift-detail'),
    path('shifts/', views.ShiftListCreateView.as_view(), name='shift-list-create'),
    path('shift-assignments/', views.ShiftAssignmentListCreateView.as_view(), name='shift-assignment-list-create'),
    path('shift-assignments/department-week/', views.department_week_shifts, name='department-week-shifts'),
    path('shift-assignments/<int:pk>/approve/', views.approve_shift, name='shift-assignment-approve'),
    path('shift-assignments/batch/', views.shift_batch),
    path('shift-assignments/batch/<int:gid>/', views.answer_batch),
    path('schedule/', schedule),
    # Ngày nghỉ chung
    path('holidays/', holidays.holidays_view),
    path('holidays/preview/', holidays.preview_view),
    path('holidays/<int:pk>/', holidays.holiday_view),
    path('closed/', holidays.closed_view),
    # Nghỉ phép
    path('leaves/preview/', holidays.leave_preview),
    path('leave-cancels/<int:pk>/', views.answer_cancel),
    path('leaves/', views.LeaveRequestListCreateView.as_view(), name='leave-list-create'),
    path('leaves/<int:pk>/approve/', views.approve_leave, name='leave-approve'),
    path('leaves/<int:pk>/withdraw/', views.withdraw_leave),
    path('leaves/<int:pk>/cancel/', views.cancel_leave),
    path('leaves/<int:pk>/resubmit/', views.resubmit_leave, name='leave-resubmit'),
]
