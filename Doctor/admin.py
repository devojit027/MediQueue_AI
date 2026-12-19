from django.contrib import admin
from django.utils.html import format_html

from .models import Appointment, Department, Doctor, Message, Schedule


class ScheduleInline(admin.TabularInline):
    model = Schedule
    extra = 1


def _thumb(image, size=50, round_=False):
    if not image:
        return '-'
    radius = '50%' if round_ else '8px'
    return format_html(
        '<img src="{}" style="width:{}px;height:{}px;object-fit:cover;border-radius:{};">',
        image.url, size, size, radius)


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ('photo_thumb', 'name', 'doctor_count', 'is_active')
    list_display_links = ('photo_thumb', 'name')
    list_editable = ('is_active',)
    search_fields = ('name', 'description')
    prepopulated_fields = {'slug': ('name',)}
    readonly_fields = ('photo_preview',)
    fields = ('name', 'slug', 'photo', 'photo_preview', 'description', 'is_active')

    @admin.display(description='Photo')
    def photo_thumb(self, obj):
        return _thumb(obj.photo)

    @admin.display(description='Preview')
    def photo_preview(self, obj):
        return _thumb(obj.photo, 200)

    @admin.display(description='Doctors')
    def doctor_count(self, obj):
        return obj.doctors.count()


@admin.register(Doctor)
class DoctorAdmin(admin.ModelAdmin):
    list_display = ('photo_thumb', 'name', 'department', 'specilization', 'degree',
                    'experience_years', 'mobile')
    list_display_links = ('photo_thumb', 'name')
    list_filter = ('department',)
    search_fields = ('name', 'specilization', 'degree')
    readonly_fields = ('photo_preview',)
    fields = ('user', 'name', 'photo', 'photo_preview', 'department', 'specilization',
              'degree', 'experience_years', 'gender', 'mobile', 'bio')
    inlines = [ScheduleInline]

    @admin.display(description='Photo')
    def photo_thumb(self, obj):
        return _thumb(obj.photo, 45, True)

    @admin.display(description='Preview')
    def photo_preview(self, obj):
        return _thumb(obj.photo, 160, True)


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ('token_number', 'patient', 'doctor', 'appointment_date',
                    'appointment_time', 'status')
    list_filter = ('status', 'appointment_date', 'doctor')
    search_fields = ('patient__username', 'doctor__name')


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ('subject', 'name', 'email', 'created_at')
    readonly_fields = ('created_at',)
