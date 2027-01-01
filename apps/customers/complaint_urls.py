from django.urls import path
from . import complaint_views as v

urlpatterns = [
    path('', v.list_view),
    path('options/', v.options_view),
    path('waiting/', v.waiting_view),
    path('stats/', v.stats_view),
    path('discounts/', v.discounts_view),
    path('offers/<int:pk>/<str:action>/', v.offer_view),
    path('<int:pk>/', v.one_view),
    path('<int:pk>/photo/', v.photo_view),
    path('<int:pk>/reminded/', v.reminded_view),
    path('<int:pk>/<str:action>/', v.act_view),
]
