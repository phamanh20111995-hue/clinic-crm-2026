from django.urls import path

from . import views

urlpatterns = [
    path('flows/', views.flows_view, name='approval-flows'),
    path('flows/<str:code>/', views.flow_detail, name='approval-flow-detail'),
    path('preview/', views.preview, name='approval-preview'),
]
