from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from Doctor import views as doctor_views

urlpatterns = [
    path('', doctor_views.home, name='home'),
    path('accounts/', include('Accounts.urls')),
    path('doctor/', include('Doctor.urls')),
    path('patient/', include('Patient.urls')),
    path('admin/', admin.site.urls),
]

if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.BASE_DIR / 'static')
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
