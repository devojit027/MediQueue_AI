from django.db import models
from django.contrib.auth.models import AbstractUser


class CustomUser(AbstractUser):
    ROLE_CHOICES = (
        ('patient', 'Patient'),
        ('doctor', 'Doctor'),
        ('admin', 'Admin'),
    )

    role = models.CharField(
        max_length=20,
        choices=ROLE_CHOICES,
        default='patient'
    )
    mobile = models.CharField(max_length=15, blank=True)
    gender = models.CharField(max_length=10, blank=True)
    age = models.PositiveIntegerField(null=True, blank=True)

    def __str__(self):
        full_name = f"{self.first_name} {self.last_name}".strip()
        return full_name if full_name else self.username


class DoctorAccount(CustomUser):
    """Admin-only view of users whose role is 'doctor'."""

    class Meta:
        proxy = True
        verbose_name = 'Doctor account'
        verbose_name_plural = 'Doctor accounts'


class PatientAccount(CustomUser):
    """Admin-only view of users whose role is 'patient'."""

    class Meta:
        proxy = True
        verbose_name = 'Patient account'
        verbose_name_plural = 'Patient accounts'
