from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.utils import timezone

from Accounts.models import CustomUser
from Patient.models import PatientProfile
from . import scheduling
from .models import Appointment, Department, Doctor, Message


class DoctorAdminCreationForm(UserCreationForm):
    """Used by the admin 'Doctor accounts' add page."""

    gender = forms.ChoiceField(
        choices=Doctor.GENDER_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    specialization = forms.CharField(
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter Doctor specialization'
        })
    )
    qualification = forms.CharField(
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter Doctor qualification'
        })
    )
    experience = forms.IntegerField(
        min_value=0,
        max_value=60,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter Doctor Experience'
        })
    )
    department = forms.ModelChoiceField(
        queryset=Department.objects.all(),
        required=False,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    photo = forms.ImageField(required=False)

    class Meta:
        model = CustomUser
        fields = [
            'username', 'first_name', 'last_name', 'email', 'mobile',
            'gender', 'department', 'specialization', 'qualification', 'experience', 'photo',
            'password1', 'password2',
        ]

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = 'doctor'
        user.is_active = True
        if commit:
            user.save()
        return user


class AppointmentForm(forms.ModelForm):
    """Booking form for a doctor.

    The time must be one of the doctor's schedule slots on the chosen date and
    the slot must still be free. ``self.matched_schedule`` holds the Schedule
    row the chosen slot belongs to once the form is valid.
    """

    class Meta:
        model = Appointment
        fields = ['appointment_date', 'appointment_time', 'reason']
        widgets = {
            'appointment_date': forms.DateInput(
                attrs={'type': 'date', 'class': 'form-control'}),
            # Options are filled in by the page from /doctor/<id>/slots/.
            'appointment_time': forms.Select(
                attrs={'class': 'form-select'},
                choices=[('', 'Choose a date to see free slots')]),
            'reason': forms.Textarea(
                attrs={'rows': 3, 'class': 'form-control'}),
        }

    def __init__(self, *args, doctor=None, schedule=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.schedule = schedule
        self.doctor = doctor or (schedule.doctors if schedule else None)
        self.matched_schedule = None
        self.fields['appointment_date'].widget.attrs['min'] = \
            timezone.localdate().isoformat()
        self.fields['appointment_time'].label = 'Time slot'

    def clean_appointment_date(self):
        date = self.cleaned_data['appointment_date']
        if date < timezone.localdate():
            raise forms.ValidationError("Appointment date cannot be in the past.")
        return date

    def clean(self):
        cleaned = super().clean()
        date = cleaned.get('appointment_date')
        time = cleaned.get('appointment_time')
        if self.doctor is not None and date and time:
            matched, error = scheduling.validate_slot(
                self.doctor, date, time, self.schedule)
            if error:
                self.add_error('appointment_time', error)
            else:
                self.matched_schedule = matched
                cleaned['appointment_time'] = time.replace(second=0, microsecond=0)
        return cleaned


class ContactForm(forms.ModelForm):
    class Meta:
        model = Message
        fields = ['name', 'email', 'subject', 'message']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Your Name'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Your Email'}),
            'subject': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Subject'}),
            'message': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': 'Message'}),
        }


class ProfileUpdateForm(forms.Form):
    """Edits the user account plus the role-specific profile."""

    first_name = forms.CharField(max_length=150, required=False)
    last_name = forms.CharField(max_length=150, required=False)
    email = forms.EmailField(required=False)
    mobile = forms.CharField(max_length=15, required=False)

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.doctor = Doctor.objects.filter(user=user).first() if user.role == 'doctor' else None
        self.patient = PatientProfile.objects.filter(user=user).first() if user.role == 'patient' else None

        initial = {
            'first_name': user.first_name, 'last_name': user.last_name,
            'email': user.email, 'mobile': user.mobile,
        }

        if user.role == 'doctor':
            self.fields['degree'] = forms.CharField(max_length=255)
            self.fields['specilization'] = forms.CharField(max_length=255, label='Specialization')
            self.fields['experience_years'] = forms.IntegerField(
                min_value=0, max_value=60, label='Experience (years)')
            self.fields['bio'] = forms.CharField(
                required=False, widget=forms.Textarea(attrs={'rows': 3}))
            self.fields['department'] = forms.ModelChoiceField(
                queryset=Department.objects.filter(is_active=True), required=False)
            self.fields['photo'] = forms.ImageField(required=False, label='Profile photo')
            if self.doctor:
                initial.update(
                    department=self.doctor.department_id,
                    degree=self.doctor.degree,
                    specilization=self.doctor.specilization,
                    experience_years=self.doctor.experience_years,
                    bio=self.doctor.bio,
                )
        elif user.role == 'patient':
            self.fields['age'] = forms.IntegerField(min_value=1, max_value=120)
            self.fields['gender'] = forms.ChoiceField(choices=PatientProfile.GENDER_CHOICES)
            self.fields['address'] = forms.CharField(widget=forms.Textarea(attrs={'rows': 3}))
            if self.patient:
                initial.update(
                    age=self.patient.age,
                    gender=self.patient.gender,
                    address=self.patient.address,
                )

        for name, field in self.fields.items():
            css = 'form-select' if isinstance(field, (forms.ChoiceField, forms.ModelChoiceField)) else 'form-control'
            field.widget.attrs.update({'class': css})
            if name in initial and not self.is_bound:
                field.initial = initial[name]

    def save(self):
        data = self.cleaned_data
        user = self.user
        for attr in ('first_name', 'last_name', 'email', 'mobile'):
            setattr(user, attr, data[attr])

        if user.role == 'patient':
            user.age = data['age']
            user.gender = data['gender']
            PatientProfile.objects.update_or_create(
                user=user,
                defaults={
                    'age': data['age'],
                    'gender': data['gender'],
                    'address': data['address'],
                },
            )
        elif user.role == 'doctor':
            full_name = f"Dr. {user.first_name} {user.last_name}".strip()
            if full_name == 'Dr.':
                full_name = f"Dr. {user.username}"
            doctor, _ = Doctor.objects.update_or_create(
                user=user,
                defaults={
                    'name': full_name,
                    'mobile': user.mobile or 'N/A',
                    'gender': user.gender or 'Other',
                    'degree': data['degree'],
                    'specilization': data['specilization'],
                    'experience_years': data['experience_years'],
                    'bio': data.get('bio') or 'Experienced healthcare specialist.',
                    'department': data.get('department'),
                },
            )
            if data.get('photo'):
                doctor.photo = data['photo']
                doctor.save(update_fields=['photo'])
        user.save()
        return user
