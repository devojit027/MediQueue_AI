import datetime
import json
import logging

from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import Count, Max
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from . import scheduling
from .forms import AppointmentForm, ContactForm, ProfileUpdateForm
from .models import Appointment, Department, Doctor, Schedule
from .services import doctorfinder_chatbot

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------- public pages

@ensure_csrf_cookie
def home(request):
    doctors = Doctor.objects.select_related('department')
    specialties = sorted({
        d.specilization.strip()
        for d in doctors if d.specilization and d.specilization.strip()
    })
    return render(request, 'home.html', {
        'doctors': doctors,
        'specialties': specialties,
        'departments': Department.objects.filter(is_active=True).annotate(
            doctor_count=Count('doctors')),
        'today': timezone.localdate().isoformat(),
    })


def about(request):
    return render(request, 'Doctor/about.html')


def service(request):
    return render(request, 'Doctor/service.html')


def contact(request):
    if request.method == 'POST':
        form = ContactForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Thank you! Your message has been sent.')
            return redirect('contpage')
    else:
        form = ContactForm()
    return render(request, 'Doctor/contact.html', {'form': form})


def profile(request):
    """List of all doctors (URL name: profilepg)."""
    return render(request, 'Doctor/profile.html', {
        'allDoc': Doctor.objects.select_related('department'),
    })


def department_list(request):
    return render(request, 'Doctor/departments.html', {
        'departments': Department.objects.filter(is_active=True),
    })


def department_detail(request, slug):
    department = get_object_or_404(Department, slug=slug, is_active=True)
    return render(request, 'Doctor/department_detail.html', {
        'department': department,
        'doctors': department.doctors.all(),
    })


def doctor_detail(request, doctor_id):
    doctor = get_object_or_404(Doctor, pk=doctor_id)
    return render(request, 'Doctor/doctor_detail.html', {
        'doctor': doctor,
        'schedules': Schedule.objects.filter(doctors=doctor),
    })


# ------------------------------------------------------------------- booking

def _next_token(doctor, date):
    """Next queue token for a doctor on a date (cancelled tokens are not reused)."""
    last = Appointment.objects.filter(
        doctor=doctor, appointment_date=date
    ).aggregate(m=Max('token_number'))['m']
    return (last or 0) + 1


def _is_duplicate(patient, doctor, date):
    return Appointment.objects.filter(
        patient=patient, doctor=doctor, appointment_date=date,
        status__in=[Appointment.STATUS_PENDING, Appointment.STATUS_APPROVED],
    ).exists()


def _create_appointment(patient, doctor, schedule, date, time, reason):
    """Validate the slot and create the appointment atomically.

    Returns ``(appointment, None)`` or ``(None, error_message)``. The slot is
    re-checked inside the transaction, and the database's unique constraint is
    the final guard if two patients submit the same slot at the same moment.
    """
    try:
        with transaction.atomic():
            matched, error = scheduling.validate_slot(doctor, date, time, schedule)
            if error:
                return None, error
            appt = Appointment.objects.create(
                patient=patient, doctor=doctor, schedule=matched,
                appointment_date=date, appointment_time=time.replace(second=0, microsecond=0),
                reason=reason or None,
                token_number=_next_token(doctor, date),
            )
        return appt, None
    except IntegrityError:
        return None, scheduling.SLOT_TAKEN_MESSAGE


@login_required
def book_appointment(request, doctor_id, schedule_id):
    if request.user.role != 'patient':
        return HttpResponseForbidden("Only patients can book appointments.")

    doctor = get_object_or_404(Doctor, pk=doctor_id)
    schedule = get_object_or_404(Schedule, pk=schedule_id, doctors=doctor)

    if request.method == 'POST':
        form = AppointmentForm(request.POST, doctor=doctor, schedule=schedule)
        if form.is_valid():
            date = form.cleaned_data['appointment_date']
            if _is_duplicate(request.user, doctor, date):
                form.add_error(
                    'appointment_date',
                    "You already have an active appointment with this doctor on that date.")
            else:
                appt, error = _create_appointment(
                    request.user, doctor, schedule, date,
                    form.cleaned_data['appointment_time'],
                    form.cleaned_data['reason'])
                if error:
                    form.add_error('appointment_time', error)
                else:
                    messages.success(
                        request,
                        f"Appointment booked for {date:%d %b %Y} at "
                        f"{scheduling.fmt_time(appt.appointment_time)}. "
                        f"Your queue token is #{appt.token_number}.")
                    return redirect('my_appointments')
    else:
        form = AppointmentForm(doctor=doctor, schedule=schedule)

    return render(request, 'Doctor/book_appointment.html', {
        'doctor': doctor, 'schedule': schedule, 'form': form,
    })


@login_required
@require_POST
def quick_book_appointment(request):
    """Booking from the modal on the home page."""
    if request.user.role != 'patient':
        messages.error(request, 'Only patient accounts can book appointments.')
        return redirect('home')

    doctor = get_object_or_404(Doctor, pk=request.POST.get('doctor_id') or 0)
    form = AppointmentForm(request.POST, doctor=doctor)
    if not form.is_valid():
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
        return redirect('home')

    date = form.cleaned_data['appointment_date']
    if _is_duplicate(request.user, doctor, date):
        messages.error(
            request, 'You already have an active appointment with this doctor on that date.')
        return redirect('home')

    appt, error = _create_appointment(
        request.user, doctor, form.matched_schedule, date,
        form.cleaned_data['appointment_time'], form.cleaned_data['reason'])
    if error:
        messages.error(request, error)
        return redirect('home')
    messages.success(
        request,
        f"Appointment booked for {date:%d %b %Y} at "
        f"{scheduling.fmt_time(appt.appointment_time)}. "
        f"Your queue token is #{appt.token_number}.")
    return redirect('my_appointments')


@require_GET
def slots_api(request, doctor_id):
    """Free/booked slots for one doctor on one date (used by the booking forms).

    GET /doctor/<id>/slots/?date=YYYY-MM-DD[&schedule=<schedule id>]
    """
    doctor = get_object_or_404(Doctor, pk=doctor_id)
    try:
        date = datetime.date.fromisoformat(request.GET.get('date', ''))
    except ValueError:
        return JsonResponse({'error': 'Please choose a valid date.'}, status=400)

    schedule = None
    schedule_id = request.GET.get('schedule', '')
    if schedule_id:
        schedule = get_object_or_404(
            Schedule, pk=int(schedule_id) if schedule_id.isdigit() else 0, doctors=doctor)

    if date < timezone.localdate():
        return JsonResponse({'slots': [], 'message': 'Past dates cannot be booked.'})

    schedules = [schedule] if schedule else list(doctor.schedule_set.all())
    slots = scheduling.get_slots(doctor, date, schedule)
    message = ''
    if not schedules:
        message = f"{doctor.name} has not published a schedule yet."
    elif not any(scheduling.schedule_runs_on(s, date) for s in schedules):
        message = (f"{doctor.name} is not available on {date:%A}. "
                   f"Available: {scheduling.describe_schedules(schedules)}.")
    elif not slots:
        message = f"No bookable time slots on {date:%A}."
    elif not any(sl.available for sl in slots):
        message = 'All slots on this date are booked or have passed. Try another date.'

    return JsonResponse({
        'date': date.isoformat(),
        'slots': [sl.as_dict() for sl in slots],
        'message': message,
    })


@login_required
def my_appointments(request):
    if request.user.role == 'doctor':
        return redirect('doctor_dashboard')
    appointments = Appointment.objects.filter(
        patient=request.user).select_related('doctor').order_by(
        '-appointment_date', '-appointment_time')
    return render(request, 'Doctor/my_appointments.html', {'appointments': appointments})


@login_required
@require_POST
def cancel_appointment(request, appointment_id):
    appt = get_object_or_404(Appointment, pk=appointment_id, patient=request.user)
    if appt.status in (Appointment.STATUS_PENDING, Appointment.STATUS_APPROVED):
        appt.status = Appointment.STATUS_CANCELLED
        appt.save(update_fields=['status'])
        messages.success(request, 'Appointment cancelled.')
    else:
        messages.error(request, f'A {appt.status.lower()} appointment cannot be cancelled.')
    return redirect('my_appointments')


# -------------------------------------------------------------------- doctor

ALLOWED_TRANSITIONS = {
    Appointment.STATUS_PENDING: {Appointment.STATUS_APPROVED, Appointment.STATUS_CANCELLED},
    Appointment.STATUS_APPROVED: {Appointment.STATUS_COMPLETED, Appointment.STATUS_CANCELLED},
}


@login_required
def doctor_dashboard(request):
    if request.user.role != 'doctor':
        return HttpResponseForbidden("You are not authorized.")

    doctor = Doctor.objects.filter(user=request.user).first()
    appointments = Appointment.objects.none()
    if doctor:
        appointments = Appointment.objects.filter(
            doctor=doctor).select_related('patient').order_by(
            'appointment_date', 'appointment_time', 'token_number')

    return render(request, 'Doctor/dashboard.html', {
        'doctor': doctor, 'appointments': appointments,
    })


@login_required
@require_POST
def update_appointment_status(request, appointment_id, status):
    if request.user.role != 'doctor':
        return HttpResponseForbidden("You are not authorized.")

    appt = get_object_or_404(Appointment, pk=appointment_id, doctor__user=request.user)
    if status in ALLOWED_TRANSITIONS.get(appt.status, set()):
        appt.status = status
        appt.save(update_fields=['status'])
        messages.success(request, f"Appointment #{appt.token_number} marked {status}.")
    else:
        messages.error(request, f"Cannot change a {appt.status} appointment to {status}.")
    return redirect('doctor_dashboard')


# ------------------------------------------------------------ account settings

@login_required
def update_profile(request):
    if request.user.role not in ('patient', 'doctor'):
        messages.info(request, 'Admin accounts are managed from the admin panel.')
        return redirect('home')

    if request.method == 'POST':
        form = ProfileUpdateForm(request.POST, request.FILES, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'Profile updated successfully.')
            return redirect('update_profile')
    else:
        form = ProfileUpdateForm(user=request.user)
    return render(request, 'Doctor/update_profile.html', {'form': form})


@login_required
def change_password(request):
    if request.method == 'POST':
        form = PasswordChangeForm(request.user, request.POST)
        if form.is_valid():
            user = form.save()
            update_session_auth_hash(request, user)  # keep the user logged in
            messages.success(request, 'Your password was changed successfully.')
            return redirect('change_password')
    else:
        form = PasswordChangeForm(request.user)
    for field in form.fields.values():
        field.widget.attrs.update({'class': 'form-control'})
    return render(request, 'Doctor/change_password.html', {'form': form})

CHAT_LIMIT_PER_MINUTE = 20


def _client_ip(request):
    return (request.META.get('HTTP_X_REAL_IP')
            or request.META.get('HTTP_X_FORWARDED_FOR', '').split(',')[0].strip()
            or request.META.get('REMOTE_ADDR', 'unknown'))


def _chat_rate_limited(request):
    key = f"chatbot-rate:{_client_ip(request)}"
    if cache.add(key, 1, timeout=60):
        return False
    try:
        return cache.incr(key) > CHAT_LIMIT_PER_MINUTE
    except ValueError:               # key expired between add() and incr()
        cache.set(key, 1, timeout=60)
        return False


@require_POST
@csrf_protect
def chatbot_api(request):
    """AI doctor finder: POST {"message": "..."} -> {"message", "doctors": [...]}."""
    try:
        data = json.loads(request.body or b'{}')
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({'error': 'Invalid request.'}, status=400)

    message = data.get('message', '') if isinstance(data, dict) else ''
    message = message.strip() if isinstance(message, str) else ''
    if not message:
        return JsonResponse({'error': 'Please describe your health issue.'}, status=400)
    if len(message) > 1000:
        return JsonResponse({'error': 'Message is too long (max 1000 characters).'}, status=400)
    if _chat_rate_limited(request):
        return JsonResponse(
            {'error': 'You are sending messages too quickly. Please wait a minute.'}, status=429)

    try:
        return JsonResponse(doctorfinder_chatbot(message))
    except Exception:
        logger.exception('Chatbot request failed')
        return JsonResponse(
            {'error': 'Sorry, the assistant is unavailable right now. '
                      'Please browse our doctors below.'}, status=500)
