from django.urls import path
from . import people, views

urlpatterns = [
    # JWT Auth
    path('login/',           views.LoginView.as_view(),         name='auth-login'),
    path('logout/',          views.logout_view,                  name='auth-logout'),
    path('refresh/',         views.SessionRefreshView.as_view(), name='auth-refresh'),

    # User info
    path('me/',              views.me_view,                      name='auth-me'),
    path('ui-prefs/',        views.ui_prefs_view,                name='auth-ui-prefs'),
    path('roles/',           views.roles_view,                   name='auth-roles'),
    path('change-password/', views.change_password_view,         name='auth-change-password'),

    # Ma khoa man hinh (PIN) — tach biet mat khau dang nhap
    path('lock-pin/',        views.lock_pin_view,                name='auth-lock-pin'),
    path('lock-pin/verify/', views.lock_pin_verify_view,         name='auth-lock-pin-verify'),

    # User management (Management only)
    path('users-lite/', views.users_lite, name='user-lite'),
    path('users/',           people.users_view,                  name='user-list-create'),
    path('users/bulk/',      people.bulk_view),
    path('users/<int:pk>/',  people.user_view,                   name='user-detail'),
    path('users/<int:pk>/link/',     people.link_view),
    path('users/<int:pk>/give/',     people.give_view),
    path('users/<int:pk>/log/',      people.user_log),
    path('users/<int:pk>/holdings/', people.holdings_view),
    path('users/<int:pk>/lock/',     people.lock_view),
    path('users/<int:pk>/unlock/',   people.unlock_view),
    path('email/',           people.email_view),

    # Cong khai: dat mat khau qua link, quen mat khau
    path('link/check/',      people.link_check),
    path('link/accept/',     people.link_accept),
    path('forgot/',          people.forgot_view),
    path('forgot/check/',    people.forgot_check),

    # Clinics
    path('clinics/',          views.ClinicListCreateView.as_view(), name='clinic-list'),
    path('clinics/<int:pk>/', views.ClinicDetailView.as_view(),     name='clinic-detail'),
]
