from django.urls import path
from . import views

urlpatterns = [
    path('dashboard/', views.doctor_dashboard, name='doctor_dashboard'),
    path('departments/', views.department_list, name='department_list'),
    path('departments/<slug:slug>/', views.department_detail, name='department_detail'),
    path('all/', views.profile, name='profilepg'),
    path('<int:doctor_id>/', views.doctor_detail, name='doctor_detail'),
    path('<int:doctor_id>/slots/', views.slots_api, name='doctor_slots'),
    path('<int:doctor_id>/book/<int:schedule_id>/', views.book_appointment, name='book_appointment'),
    path('quick-book/', views.quick_book_appointment, name='quick_book_appointment'),
    path('appointments/', views.my_appointments, name='my_appointments'),
    path('appointments/<int:appointment_id>/cancel/', views.cancel_appointment, name='cancel_appointment'),
    path('appointments/<int:appointment_id>/status/<str:status>/',
         views.update_appointment_status, name='update_appointment_status'),
    path('profile/update/', views.update_profile, name='update_profile'),
    path('password/', views.change_password, name='change_password'),
    path('about/', views.about, name='abpage'),
    path('services/', views.service, name='servicepage'),
    path('contact/', views.contact, name='contpage'),
    path('chatbot', views.chatbot_api, name='chatbot_api'),
]
