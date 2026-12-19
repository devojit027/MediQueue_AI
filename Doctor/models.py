from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils.text import slugify

class Department(models.Model):
    name = models.CharField(max_length=150, unique=True)
    slug = models.SlugField(max_length=170, unique=True, blank=True)
    photo = models.ImageField(upload_to='departments/', blank=True, null=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True, help_text='Show this department on the website.')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name) or 'department'
            slug, n = base, 2
            while Department.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug, n = f"{base}-{n}", n + 1
            self.slug = slug
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse('department_detail', args=[self.slug])

    def __str__(self):
        return self.name


class Doctor(models.Model):
    GENDER_CHOICES = (
        ('Male', 'Male'),
        ('Female', 'Female'),
        ('Other', 'Other'),
    )

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=255)
    photo = models.ImageField(upload_to='doctors/', blank=True, null=True)
    department = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='doctors',
    )
    mobile = models.CharField(max_length=15)
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES)
    degree = models.CharField(max_length=255)
    # NOTE: the misspelling is kept on purpose; it is the existing DB column
    # name and is used by the templates.
    specilization = models.CharField(max_length=255)
    experience_years = models.PositiveIntegerField()
    bio = models.TextField()

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Schedule(models.Model):
    doctors = models.ForeignKey(Doctor, on_delete=models.CASCADE)
    days = models.CharField(
        max_length=255,
        help_text='Days the doctor sits, e.g. "Mon, Wed, Fri", "Monday to Friday" or "Any day".')
    time_slot = models.CharField(
        max_length=255,
        help_text='Working hours on those days, e.g. "10:00 AM - 01:00 PM" or "14:00-17:30".')
    slot_minutes = models.PositiveSmallIntegerField(
        default=30,
        validators=[MinValueValidator(5), MaxValueValidator(240)],
        help_text='Length of one appointment in minutes. The time slot is split into '
                  'slots of this length and each slot can hold only one appointment.')

    def clean(self):
        from .scheduling import parse_days, parse_time_range
        errors = {}
        if parse_days(self.days) is None:
            errors['days'] = ('Could not understand these days. Use e.g. "Mon, Wed, Fri", '
                              '"Mon-Sat" or "Any day".')
        if parse_time_range(self.time_slot) is None:
            errors['time_slot'] = ('Could not understand this time range. Use e.g. '
                                   '"10:00 AM - 01:00 PM" (start must be before end).')
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"{self.doctors.name}: {self.days} ({self.time_slot})"


class Appointment(models.Model):
    STATUS_PENDING = 'Pending'
    STATUS_APPROVED = 'Approved'
    STATUS_COMPLETED = 'Completed'
    STATUS_CANCELLED = 'Cancelled'
    STATUS_CHOICES = (
        (STATUS_PENDING, 'Pending'),
        (STATUS_APPROVED, 'Approved'),
        (STATUS_COMPLETED, 'Completed'),
        (STATUS_CANCELLED, 'Cancelled'),
    )

    patient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='appointments',
    )
    doctor = models.ForeignKey(
        Doctor,
        on_delete=models.CASCADE,
        related_name='appointments',
    )
    schedule = models.ForeignKey(
        Schedule,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    appointment_date = models.DateField()
    appointment_time = models.TimeField()
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_PENDING,
    )
    reason = models.TextField(null=True, blank=True)
    token_number = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['appointment_date', 'appointment_time', 'token_number']
        constraints = [
            # One live appointment per doctor, per day, per time slot. Cancelled
            # appointments free their slot again.
            models.UniqueConstraint(
                fields=['doctor', 'appointment_date', 'appointment_time'],
                condition=~models.Q(status='Cancelled'),
                name='unique_active_doctor_slot',
                violation_error_message=(
                    'This doctor already has an appointment in that time slot.'),
            ),
        ]

    def __str__(self):
        return f"#{self.token_number} {self.patient} -> {self.doctor} on {self.appointment_date}"


class Message(models.Model):
    name = models.CharField(max_length=255)
    email = models.CharField(max_length=255)
    subject = models.CharField(max_length=255)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.subject} - {self.name}"
