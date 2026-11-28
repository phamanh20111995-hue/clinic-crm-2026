from django.urls import path
from . import intake_views

urlpatterns = [
    path('intake/<str:token>/', intake_views.intake_public, name='intake-public'),
]
