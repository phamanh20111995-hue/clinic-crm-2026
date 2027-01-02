from django.urls import path

from . import views

urlpatterns = [
    path('home/', views.home_view),
    path('base/', views.base_view),
    path('report/<str:tab>/', views.report_view),
    path('person/<str:dept>/<int:pk>/', views.person_view),
    path('rows/<str:key>/', views.rows_view),
    path('goals/', views.goals_view),
]
