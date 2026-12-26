from django.urls import path

from . import views

urlpatterns = [
    path('bootstrap/', views.bootstrap, name='config-bootstrap'),
    path('settings/', views.settings_view, name='config-settings'),
    path('events/', views.events_view, name='config-events'),
    path('codes/', views.codes_view, name='config-codes'),
    path('care-rules/', views.care_rules, name='config-care-rules'),
    path('catalog/<str:kind>/', views.catalog_list, name='config-catalog'),
    path('catalog/<str:kind>/<int:pk>/', views.catalog_detail, name='config-catalog-item'),
]
