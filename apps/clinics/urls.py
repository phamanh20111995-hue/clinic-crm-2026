from django.urls import path
from . import views

urlpatterns = [
    path('', views.RoomListView.as_view(), name='room-list'),
    path('manage/', views.RoomManageView.as_view(), name='room-manage'),
    path('manage/<int:pk>/', views.RoomDetailView.as_view(), name='room-detail'),
    path('floors/', views.FloorListCreateView.as_view(), name='floor-list'),
    path('floors/<int:pk>/', views.FloorDetailView.as_view(), name='floor-detail'),
    path('machines/', views.MachineListCreateView.as_view(), name='machine-list'),
    path('machines/<int:pk>/', views.MachineDetailView.as_view(), name='machine-detail'),
]
