from django.urls import path
from . import views, visit

urlpatterns = [
    path('',                              views.AppointmentListCreateView.as_view(), name='appointment-list-create'),
    path('today/',                        views.today_appointments,                  name='appointment-today'),
    path('day-note/',                     views.day_note,                            name='appointment-day-note'),
    path('customers/',                    views.customers_view,                      name='appointment-customers'),
    path('customer/<int:pk>/',            views.customer_view,                       name='appointment-customer'),
    path('counts/',                       views.counts_view,                         name='appointment-counts'),
    path('book/',                         views.book_view,                           name='appointment-book'),
    path('check/',                        views.check_view,                          name='appointment-check'),
    path('slots/',                        views.slots_view,                          name='appointment-slots'),
    path('walkin/',                       views.walkin_create,                       name='appointment-walkin'),
    path('available-staff/',             views.available_staff,                     name='available-staff'),
    path('<int:pk>/',                     views.AppointmentDetailView.as_view(),     name='appointment-detail'),
    path('machines/',                     visit.machines_view,                     name='appointment-machines'),
    path('<int:pk>/visit/',               visit.visit_view,                        name='appointment-visit'),
    path('<int:pk>/materials/',           visit.material_view,                     name='appointment-materials'),
    path('<int:pk>/lines/',               visit.line_view,                         name='appointment-lines'),
    path('<int:pk>/checkin/',             views.checkin_view,                        name='appointment-checkin'),
    path('<int:pk>/assign-sale/', views.assign_sale, name='appointment-assign-sale'),
    path('<int:pk>/enqueue/',             views.enqueue,                             name='appointment-enqueue'),
    path('<int:pk>/assign-room/',         views.assign_room,                         name='appointment-assign-room'),
    path('<int:pk>/to-treatment/',        views.to_treatment,                        name='appointment-to-treatment'),
    path('<int:pk>/confirm-tua/',         views.confirm_tua,                         name='appointment-confirm-tua'),
    path('<int:pk>/checkout/',            views.checkout,                            name='appointment-checkout'),
]
