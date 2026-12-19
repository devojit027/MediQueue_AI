from django import forms
from django.contrib.auth.forms import UserCreationForm
from .models import CustomUser
from Patient.models import PatientProfile
from Doctor.models import Doctor


class PatientRegistrationForm(UserCreationForm):
    age = forms.IntegerField(
        min_value=1,
        max_value=120,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter your age'
        })
    )
    gender = forms.ChoiceField(
        choices=PatientProfile.GENDER_CHOICES,
        widget=forms.Select(attrs={
            'class': 'form-select'
        })
    )
    address = forms.CharField(
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
            'placeholder': 'Enter your address'
        })
    )

    class Meta:
        model = CustomUser
        fields = [
            'username',
            'first_name',
            'last_name',
            'email',
            'mobile',
            'age',
            'gender',
            'address',
            'password1',
            'password2'
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if name == 'gender':
                field.widget.attrs.update({'class': 'form-select'})
            else:
                field.widget.attrs.update({'class': 'form-control'})


class DoctorRegistrationForm(UserCreationForm):
    gender = forms.ChoiceField(
        choices=Doctor.GENDER_CHOICES,
        widget=forms.Select(attrs={
            'class': 'form-select'
        })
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
            'placeholder': 'Enter Doctor Experience (years)'
        })
    )
    bio = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
            'placeholder': 'Brief biography (optional)'
        })
    )

    class Meta:
        model = CustomUser
        fields = [
            'username',
            'first_name',
            'last_name',
            'email',
            'mobile',
            'gender',
            'specialization',
            'qualification',
            'experience',
            'bio',
            'password1',
            'password2'
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if name == 'gender':
                field.widget.attrs.update({'class': 'form-select'})
            else:
                field.widget.attrs.update({'class': 'form-control'})
