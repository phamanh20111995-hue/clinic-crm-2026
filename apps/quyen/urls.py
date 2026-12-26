from django.urls import path

from . import views

urlpatterns = [
    path('roles/', views.roles_view, name='role-list'),
    path('custom/', views.custom_role_create, name='custom-role-create'),
    path('custom/<str:role>/', views.custom_role_detail, name='custom-role-detail'),
    path('roles/<str:role>/', views.role_detail, name='role-detail'),
]
