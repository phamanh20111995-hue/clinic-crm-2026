from django.urls import path
from . import views

urlpatterns = [
    path('issues/', views.IssueReportListCreateView.as_view(), name='issue-list-create'),
    path('issues/<int:pk>/', views.IssueReportDetailView.as_view(), name='issue-detail'),
]
