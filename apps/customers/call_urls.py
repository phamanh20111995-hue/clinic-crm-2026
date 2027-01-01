from django.urls import path

from . import call_views as v

urlpatterns = [
    path('', v.calls_view),
    path('viec/', v.work_view),
    path('nguoi/', v.staff_view),
    path('khach/<int:pk>/', v.customer_view),
    path('giao/', v.assign_view),
    path('nhac/', v.tick_view),
    path('return-request/', v.create_return_request),
    path('return-requests/', v.ReturnRequestListView.as_view()),
    path('return-request/<int:pk>/approve/', v.review_return_request),
]
