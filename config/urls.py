from django.contrib import admin
from django.urls import path, include

from apps.contracts.order_actions import adjustment_action, adjustments
from apps.contracts.views import (
    TreatmentCourseListCreateView, TreatmentCourseDetailView,
    TreatmentSessionListCreateView, TreatmentSessionDetailView, SessionEntryListView,
)
from config.media import media_view

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/auth/',         include('apps.accounts.urls')),
    path('api/customers/',    include('apps.customers.urls')),
    path('api/',              include('apps.customers.intake_urls')),
    path('api/photos/',       include('apps.customers.photo_urls')),
    path('api/complaints/',   include('apps.customers.complaint_urls')),
    path('api/calls/',        include('apps.customers.call_urls')),
    path('api/appointments/', include('apps.appointments.urls')),
    path('api/rooms/',        include('apps.clinics.urls')),
    path('api/contracts/',    include('apps.contracts.urls')),
    path('api/treatment-courses/', TreatmentCourseListCreateView.as_view()),
    path('api/treatment-courses/<int:pk>/', TreatmentCourseDetailView.as_view()),
    path('api/treatment-sessions/', TreatmentSessionListCreateView.as_view()),
    path('api/treatment-sessions/<int:pk>/', TreatmentSessionDetailView.as_view()),
    path('api/session-adjustments/', adjustments),
    path('api/session-adjustments/<int:pk>/<str:action>/', adjustment_action),
    path('api/session-entries/', SessionEntryListView.as_view()),
    path('api/services/', include('apps.services.urls')),
    path('api/attendance/',   include('apps.attendance.urls')),
    path('api/salary/',       include('apps.salary.urls')),
    path('api/chat/',         include('apps.chat.urls')),
    path('api/kpi/',          include('apps.kpi.urls')),
    path('api/integrations/', include('apps.integrations.urls')),
    path('api/inventory/',    include('apps.inventory.urls')),
    path('api/support/',      include('apps.support.urls')),
    path('api/charts/',       include('apps.charts.urls')),
    path('api/audit/',        include('apps.audit.urls')),
    path('api/cauhinh/',      include('apps.cauhinh.urls')),
    path('api/quyen/',        include('apps.quyen.urls')),
    path('api/marketing/',    include('apps.marketing.urls')),
    path('api/inbox/',        include('apps.inbox.urls')),
    path('api/duyet/',        include('apps.duyet.urls')),
    path('api/don/',          include('apps.attendance.don_urls')),
    path('media/<path:path>', media_view),
]
