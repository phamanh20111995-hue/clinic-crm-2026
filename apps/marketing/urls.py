from django.urls import path

from . import lead_views, plan_views, report_views, views, work_views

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
    path('choices/', lead_views.choices_view),
    path('touches/', lead_views.touch_view),
    path('leads/', lead_views.leads_view),
    path('leads/assign/', lead_views.assign_view),
    path('month/', report_views.month_view),
    path('month/close/', report_views.close_view),
    path('ads-report/', report_views.ads_view),
    path('expenses/', report_views.expenses_view),
    path('channels/', work_views.channels_view),
    path('capacity/', work_views.capacity_view),
    path('shoots/', work_views.shoots_view),
    path('shoots/check/', work_views.check_view),
    path('shoots/<int:pk>/', work_views.shoot_view),
    path('costs/', plan_views.costs_view),
    path('requests/', views.requests_view),
    path('requests/<int:pk>/', views.request_view),
]
