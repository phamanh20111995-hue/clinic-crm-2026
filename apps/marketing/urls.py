from django.urls import path

from . import plan_views, views

urlpatterns = [
    path('team/', views.team_view),
    path('tasks/', views.tasks_view),
    path('tasks/preview/', views.preview_view),
    path('tasks/<int:pk>/', views.task_view),
    path('tasks/<int:pk>/<str:action>/', views.task_action),
    path('programs/', plan_views.programs_view),
    path('programs/<int:pk>/', plan_views.program_view),
    path('plans/', plan_views.plans_view),
    path('plans/<int:pk>/', plan_views.plan_view),
    path('plans/<int:pk>/<str:action>/', plan_views.plan_action),
    path('costs/', plan_views.costs_view),
    path('requests/', views.requests_view),
    path('requests/<int:pk>/', views.request_view),
]
