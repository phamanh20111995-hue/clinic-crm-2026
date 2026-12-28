from django.urls import path

from . import views

urlpatterns = [
    path('', views.list_view),
    path('base/', views.base_view),
    path('count/', views.count_view),
    path('customers/', views.customers_view),
    path('phone/', views.phone_view),
    path('leads/', views.lead_view),
    path('report/', views.report_view),
    path('<int:pk>/', views.item_view),
    path('<int:pk>/<str:action>/', views.action_view),
]
