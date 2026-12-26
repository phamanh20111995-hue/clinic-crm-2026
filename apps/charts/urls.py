from django.urls import path

from . import views

urlpatterns = [
    path('settings/', views.chart_settings, name='chart-settings'),
    path('catalog/', views.catalog, name='chart-catalog'),
    path('catalog/<str:kind>/', views.catalog_create, name='chart-catalog-create'),
    path('catalog/<str:kind>/<int:pk>/', views.catalog_item, name='chart-catalog-item'),
    path('customer/<int:customer_id>/', views.customer_charts, name='chart-customer'),
    path('customer/<int:customer_id>/zone-history/', views.zone_history, name='chart-zone-history'),
    path('media/<int:pk>/', views.chart_media_delete, name='chart-media-delete'),
    path('<int:pk>/', views.chart_detail, name='chart-detail'),
    path('<int:pk>/media/', views.chart_media_upload, name='chart-media-upload'),
]
