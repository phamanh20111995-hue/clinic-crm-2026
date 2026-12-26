from django.urls import path

from . import views

urlpatterns = [
    path('roles/', views.roles_view, name='role-list'),
    path('roles/<str:role>/', views.role_detail, name='role-detail'),
]
