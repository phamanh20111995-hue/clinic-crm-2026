from django.urls import path
from .views import ServiceBookingView, ServiceListView

urlpatterns = [
    path('', ServiceListView.as_view(), name='service-list'),
    path('<int:pk>/booking/', ServiceBookingView.as_view(), name='service-booking'),
]
