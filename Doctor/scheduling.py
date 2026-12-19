"""Doctor schedule parsing, slot generation and booking validation.

A ``Schedule`` row stores two free-text fields written by the admin:

* ``days``      e.g. ``"Mon, Wed, Fri"``, ``"Monday to Friday"``, ``"Any day"``
* ``time_slot`` e.g. ``"10:00 AM - 01:00 PM"``, ``"10-12"``, ``"9am to 1pm"``

This module turns them into concrete bookable slots (``Schedule.slot_minutes``
long) and answers the question "can this patient book this doctor at this
date/time?".  The same code is used by the booking form, the slots JSON API
and the admin validation, so every entry point enforces identical rules.
"""
import datetime
import re
from dataclasses import dataclass

from django.utils import timezone

# Monday = 0 ... Sunday = 6 (same as ``date.weekday()``).
_DAY_INDEX = {'mon': 0, 'tue': 1, 'wed': 2, 'thu': 3, 'fri': 4, 'sat': 5, 'sun': 6}
ALL_DAYS = frozenset(range(7))
WEEKDAYS = frozenset(range(5))
WEEKEND = frozenset({5, 6})

_DAY = r'(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*'
_RANGE_RE = re.compile(
    rf'\b(?P<a>{_DAY})\s*(?:-|\u2013|\u2014|to|through|thru|till|until)\s*(?P<b>{_DAY})\b')
_SINGLE_RE = re.compile(rf'\b({_DAY})\b')
_ALL_RE = re.compile(
    r'\b(any\s*day|all\s*days?|every\s*day|everyday|daily|7\s*days|whole\s*week)\b')

_TIME_RE = re.compile(
    r'(?P<h>\d{1,2})(?:\s*[:.]\s*(?P<m>\d{2}))?\s*(?P<ap>[ap]\.?\s?m\.?)?', re.I)


# ------------------------------------------------------------------ parsing

def parse_days(text):
    """Return a frozenset of weekday numbers, or ``None`` if unreadable."""
    if not text:
        return None
    t = text.lower()
    if _ALL_RE.search(t):
        return ALL_DAYS

    days = set()
    if re.search(r'\bweek\s*days?\b', t):
        days |= WEEKDAYS
    if re.search(r'\bweek\s*ends?\b', t):
        days |= WEEKEND

    # Ranges first ("Mon-Fri", "Monday to Saturday"), wrapping past Sunday.
    for m in _RANGE_RE.finditer(t):
        a, b = _DAY_INDEX[m.group('a')[:3]], _DAY_INDEX[m.group('b')[:3]]
        i = a
        days.add(i)
        while i != b:
            i = (i + 1) % 7
            days.add(i)
    t = _RANGE_RE.sub(' ', t)

    for m in _SINGLE_RE.finditer(t):
        days.add(_DAY_INDEX[m.group(1)[:3]])
    return frozenset(days) if days else None


def _to_time(hour, minute, meridiem):
    if minute > 59:
        return None
    if meridiem:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if meridiem == 'p' else 0)
    elif hour > 24 or (hour == 24 and minute):
        return None
    if hour == 24:
        return None
    return datetime.time(hour, minute)


def parse_time_range(text):
    """Return ``(start, end)`` as ``datetime.time`` objects, or ``None``.

    Understands ``10:00 AM - 01:00 PM``, ``10-12``, ``9am to 1pm``, ``14:00-17:30``.
    Without AM/PM the hours are read as 24-hour times, except that bare hours
    1-6 are taken as afternoon (clinics don't open at 2 a.m.), and an end that
    is not after the start is moved to the afternoon (``10-1`` -> 10:00-13:00).
    """
    if not text:
        return None
    found = list(_TIME_RE.finditer(text))
    if len(found) != 2:
        return None

    parts = []
    for m in found:
        ap = (m.group('ap') or '').lower().replace('.', '').replace(' ', '')[:1]
        parts.append((int(m.group('h')), int(m.group('m') or 0), ap))
    (h1, m1, a1), (h2, m2, a2) = parts
    flip = {'a': 'p', 'p': 'a'}

    if not a1 and not a2:
        if 1 <= h1 <= 6 and h2 <= 12:          # "2-5" -> 14:00-17:00
            h1 += 12
            if h2 < 12:
                h2 += 12
        s, e = _to_time(h1, m1, ''), _to_time(h2, m2, '')
        if s and e and e < s and 1 <= h2 < 12:   # "10-1" -> 10:00-13:00
            e = _to_time(h2 + 12, m2, '')
        return (s, e) if s and e and s < e else None

    if a1 and a2:
        guesses = [(a1, a2)]
    elif a2:                                    # "10-1 PM"
        guesses = [(a2, a2), (flip[a2], a2)]
    else:                                       # "10 AM-1"
        guesses = [(a1, a1), (a1, flip[a1])]
    for g1, g2 in guesses:
        s, e = _to_time(h1, m1, g1), _to_time(h2, m2, g2)
        if s and e and s < e:
            return s, e
    return None


def fmt_time(t):
    """``datetime.time`` -> ``'9:30 AM'`` (no leading zero, portable)."""
    return t.strftime('%I:%M %p').lstrip('0')


# -------------------------------------------------------------------- slots

@dataclass
class Slot:
    start: datetime.time
    end: datetime.time
    schedule: object
    state: str          # 'available' | 'booked' | 'past'

    @property
    def value(self):
        return self.start.strftime('%H:%M')

    @property
    def label(self):
        return f"{fmt_time(self.start)} \u2013 {fmt_time(self.end)}"

    @property
    def available(self):
        return self.state == 'available'

    def as_dict(self):
        return {
            'value': self.value,
            'label': self.label,
            'state': self.state,
            'available': self.available,
            'schedule_id': self.schedule.pk,
        }


def _minutes(t):
    return t.hour * 60 + t.minute


def schedule_runs_on(schedule, date):
    days = parse_days(schedule.days)
    return bool(days) and date.weekday() in days


def schedule_slot_times(schedule, date):
    """Yield ``(start, end)`` for every slot a schedule offers on ``date``."""
    if not schedule_runs_on(schedule, date):
        return
    window = parse_time_range(schedule.time_slot)
    if not window:
        return
    step = max(int(schedule.slot_minutes or 30), 1)
    cur, stop = _minutes(window[0]), _minutes(window[1])
    while cur + step <= stop:
        yield (datetime.time(cur // 60, cur % 60),
               datetime.time((cur + step) // 60, (cur + step) % 60))
        cur += step


def _schedules(doctor, schedule=None):
    return [schedule] if schedule is not None else list(doctor.schedule_set.all())


def _active_times(doctor, date, exclude_id=None):
    """Start times (in minutes) of the doctor's non-cancelled appointments."""
    from .models import Appointment
    qs = (Appointment.objects
          .filter(doctor=doctor, appointment_date=date)
          .exclude(status=Appointment.STATUS_CANCELLED))
    if exclude_id:
        qs = qs.exclude(pk=exclude_id)
    return [_minutes(t) for t in qs.values_list('appointment_time', flat=True)]


def get_slots(doctor, date, schedule=None, exclude_id=None, now=None):
    """All slots the doctor offers on ``date`` with their availability."""
    now = now or timezone.localtime()
    taken = _active_times(doctor, date, exclude_id)
    slots = {}
    for sch in _schedules(doctor, schedule):
        for start, end in schedule_slot_times(sch, date):
            if start in slots:                       # overlapping schedule rows
                continue
            s, e = _minutes(start), _minutes(end)
            if date < now.date() or (date == now.date() and start <= now.time()):
                state = 'past'
            elif any(s <= t < e for t in taken):     # any booking inside the slot
                state = 'booked'
            else:
                state = 'available'
            slots[start] = Slot(start, end, sch, state)
    return [slots[k] for k in sorted(slots)]


def describe_schedules(doctor_or_list):
    items = (doctor_or_list if isinstance(doctor_or_list, (list, tuple))
             else doctor_or_list.schedule_set.all())
    return '; '.join(f"{s.days} ({s.time_slot})" for s in items)


# --------------------------------------------------------------- validation

SLOT_TAKEN_MESSAGE = ("That time slot has just been booked by someone else. "
                      "Please choose another slot.")


def validate_slot(doctor, date, time, schedule=None, exclude_id=None, now=None):
    """Check a requested date/time against the doctor's schedule.

    Returns ``(schedule, None)`` when the booking is allowed, otherwise
    ``(None, "human readable reason")``.
    """
    time = time.replace(second=0, microsecond=0)
    schedules = _schedules(doctor, schedule)
    if not schedules:
        return None, (f"{doctor.name} has not published a schedule yet, so "
                      "appointments cannot be booked online.")

    on_day = [s for s in schedules if schedule_runs_on(s, date)]
    if not on_day:
        return None, (f"{doctor.name} is not available on {date:%A}. "
                      f"Available: {describe_schedules(schedules)}.")

    slots = get_slots(doctor, date, schedule, exclude_id, now)
    if not slots:
        return None, (f"{doctor.name} has no bookable time slots on {date:%A}. "
                      f"Schedule: {describe_schedules(on_day)}.")

    match = next((s for s in slots if s.start == time), None)
    if match is None:
        return None, (f"{fmt_time(time)} is outside the doctor's schedule or not "
                      f"on a slot boundary. Schedule: {describe_schedules(on_day)}. "
                      "Please pick one of the listed slots.")
    if match.state == 'past':
        return None, "That time has already passed. Please choose a later slot."
    if match.state == 'booked':
        return None, ("This doctor already has an appointment in that time slot. "
                      "Please choose another slot.")
    return match.schedule, None
