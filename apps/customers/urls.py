from django.urls import path
from . import views
from . import intake_views
from . import consent_views

from .care import care_view
from .health import health_view

urlpatterns = [
    path('',                    views.CustomerListCreateView.as_view(), name='customer-list-create'),
    path('check-phone/',        views.check_phone,                      name='customer-check-phone'),
    path('letan-search/',       views.letan_search,                     name='customer-letan-search'),
    path('page-stats/', views.page_stats, name='customer-page-stats'),
    path('cskh-stats/', views.cskh_stats, name='customer-cskh-stats'),
    path('sale-stats/', views.sale_stats, name='customer-sale-stats'),
    path('customers-stats/', views.customers_stats, name='customer-customers-stats'),
    path('<int:pk>/',           views.CustomerDetailView.as_view(),     name='customer-detail'),
    path('<int:pk>/booking-context/', views.booking_context,           name='customer-booking-context'),
    path('<int:pk>/assign/',      views.assign_customer,                name='customer-assign'),
    path('<int:pk>/assign-cskh/', views.assign_cskh,                   name='customer-assign-cskh'),
    path('<int:pk>/merge/',       views.merge_customer,               name='customer-merge'),
    path('<int:pk>/health/',      health_view,                          name='customer-health'),
    path('<int:pk>/care/',        care_view,                            name='customer-care'),
    path('<int:pk>/intake/',      intake_views.customer_intake,         name='customer-intake'),
    path('intake-form/<int:pk>/', intake_views.intake_detail,           name='customer-intake-detail'),
    path('<int:pk>/images/',      views.upload_image,                   name='customer-upload-image'),
    path('notes/',              views.CustomerNoteListCreateView.as_view(), name='customer-note-list'),
    path('notes/<int:pk>/',     views.CustomerNoteDeleteView.as_view(),     name='customer-note-delete'),
    # E5 — Bieu mau TT51 (consent forms)
    path('<int:pk>/consents/',     consent_views.consent_list_create, name='consent-list-create'),
    path('consents/<int:pk>/',     consent_views.consent_detail,      name='consent-detail'),
    path('consents/<int:pk>/sign/', consent_views.consent_sign,       name='consent-sign'),
]