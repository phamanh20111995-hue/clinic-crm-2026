from django.urls import path

from . import views

urlpatterns = [
    path('team/', views.team_view),
    path('tasks/', views.tasks_view),
    path('tasks/preview/', views.preview_view),
    path('tasks/<int:pk>/', views.task_view),
    path('tasks/<int:pk>/<str:action>/', views.task_action),
    path('requests/', views.requests_view),
    path('requests/<int:pk>/', views.request_view),
]
