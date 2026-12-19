from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.db import transaction

from .forms import PatientRegistrationForm, DoctorRegistrationForm
from Patient.models import PatientProfile
from Doctor.models import Doctor


def patient_register(request):
    if request.method == 'POST':
        form = PatientRegistrationForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                user = form.save(commit=False)
                user.role = 'patient'
                user.age = form.cleaned_data['age']
                user.gender = form.cleaned_data['gender']
                user.save()

                PatientProfile.objects.create(
                    user=user,
                    age=form.cleaned_data['age'],
                    gender=form.cleaned_data['gender'],
                    address=form.cleaned_data['address']
                )

            messages.success(request, 'Patient registered successfully. Please log in.')
            return redirect('login')
    else:
        form = PatientRegistrationForm()

    return render(request, 'Accounts/Register.html', {'form': form, 'reg_type': 'Patient'})


def doctor_register(request):
    if request.method == 'POST':
        form = DoctorRegistrationForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                user = form.save(commit=False)
                user.role = 'doctor'
                user.gender = form.cleaned_data['gender']
                user.is_active = True
                user.save()

                full_name = f"Dr. {user.first_name} {user.last_name}".strip()
                if full_name == "Dr.":
                    full_name = f"Dr. {user.username}"

                Doctor.objects.create(
                    user=user,
                    name=full_name,
                    mobile=user.mobile or 'N/A',
                    gender=form.cleaned_data['gender'],
                    degree=form.cleaned_data['qualification'],
                    specilization=form.cleaned_data['specialization'],
                    experience_years=form.cleaned_data['experience'],
                    bio=form.cleaned_data.get('bio') or 'Experienced healthcare specialist.'
                )

            messages.success(request, 'Doctor registration successful! You can now log in.')
            return redirect('login')
    else:
        form = DoctorRegistrationForm()

    return render(request, 'Accounts/Register.html', {'form': form, 'reg_type': 'Doctor'})


def user_login(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')

        user = authenticate(request, username=username, password=password)

        if user is not None:
            login(request, user)
            if user.is_superuser or (user.role == 'admin' and user.is_staff):
                return redirect('/admin/')
            elif user.role == 'patient':
                return redirect('patient_dashboard')
            elif user.role == 'doctor':
                return redirect('doctor_dashboard')
            else:
                return redirect('home')
        else:
            messages.error(request, 'Invalid username or password.')

    return render(request, 'Accounts/Login.html')


def user_logout(request):
    logout(request)
    messages.info(request, 'You have been logged out.')
    return redirect('home')
