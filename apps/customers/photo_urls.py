from django.urls import path
from . import photo_views as v

urlpatterns = [
    path('', v.photos_view),
    path('bulk/', v.bulk_view),
    path('today/', v.today_view),
    path('waiting/', v.waiting_view),
    path('need/<int:pk>/', v.need_view),
    path('sets/', v.sets_view),
    path('link/', v.link_create),
    path('link/<str:token>/', v.link_public),
    path('consent/<int:pk>/', v.consent_view),
    path('consent/<int:pk>/revoke/', v.consent_revoke),
    path('library/', v.library_view),
    path('library/<int:pk>/<str:action>/', v.request_action),
    path('<int:pk>/', v.photo_view),
    path('<int:pk>/download/', v.download_view),
]
