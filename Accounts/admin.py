from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import CustomUser, DoctorAccount, PatientAccount
from Doctor.models import Doctor
from Doctor.forms import DoctorAdminCreationForm


# Common User Admin
@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):

    list_display = (
        'username',
        'first_name',
        'last_name',
        'email',
        'role',
        'is_active',
        'is_staff'
    )

    fieldsets = UserAdmin.fieldsets + (
        ('Additional Information', {
            'fields': ('role', 'mobile')
        }),
    )


# Doctor Admin
@admin.register(DoctorAccount)
class DoctorAccountAdmin(UserAdmin):

    add_form = DoctorAdminCreationForm

    list_display = (
        'username',
        'first_name',
        'last_name',
        'email',
        'mobile',
        'is_active',
    )

    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': (
                'username',
                'first_name',
                'last_name',
                'email',
                'mobile',
                'gender',
                'department',
                'specialization',
                'qualification',
                'experience',
                'photo',
                'password1',
                'password2',
            ),
        }),
    )

    fieldsets = UserAdmin.fieldsets + (
        ('Additional Information', {
            'fields': ('role', 'mobile')
        }),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).filter(role='doctor')

    def save_model(self, request, obj, form, change):

        obj.role = 'doctor'
        if not change:
            obj.is_active = True

        super().save_model(request, obj, form, change)

        # Only present on the "add" form; the change form has no profile fields.
        if 'specialization' in form.cleaned_data:
            full_name = f"Dr. {obj.first_name} {obj.last_name}".strip()
            if full_name == 'Dr.':
                full_name = f"Dr. {obj.username}"

            Doctor.objects.update_or_create(
                user=obj,
                defaults={
                    'name': full_name,
                    'mobile': obj.mobile or 'N/A',
                    'gender': form.cleaned_data['gender'],
                    'degree': form.cleaned_data['qualification'],
                    'specilization': form.cleaned_data['specialization'],
                    'experience_years': form.cleaned_data['experience'],
                    'bio': 'Experienced healthcare specialist.',
                    'department': form.cleaned_data.get('department'),
                    'photo': form.cleaned_data.get('photo') or None,
                },
            )


# Patient Admin
@admin.register(PatientAccount)
class PatientAccountAdmin(UserAdmin):

    list_display = (
        'username',
        'first_name',
        'last_name',
        'email',
        'mobile',
        'is_active',
    )

    fieldsets = UserAdmin.fieldsets + (
        ('Additional Information', {
            'fields': ('role', 'mobile')
        }),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).filter(role='patient')

    def save_model(self, request, obj, form, change):

        obj.role = 'patient'
        if not change:
            obj.is_active = True

        super().save_model(request, obj, form, change)