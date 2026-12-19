from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden
from django.shortcuts import render
from Doctor.models import Appointment
from Patient.models import PatientProfile

@login_required(login_url='login')
def patient_dashboard(request):
    if request.user.role != 'patient' and not request.user.is_superuser:
        return HttpResponseForbidden("You are not authorized to access the patient dashboard.")

    profile = PatientProfile.objects.filter(user=request.user).first()
    appointments = Appointment.objects.filter(patient=request.user).order_by('-appointment_date', '-appointment_time')

    return render(request, 'Patient/dashboard.html', {
        'profile': profile,
        'appointments': appointments,
    })
