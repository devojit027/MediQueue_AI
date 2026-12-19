# MediQueue - Healthcare Queue & Appointment Management Platform

## Setup & Run Instructions

1. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

2. **Navigate to the project directory**:
   ```bash
   cd MediQueue
   ```

3. **Apply Database Migrations** (migrations are already included):
   ```bash
   python manage.py migrate
   ```

4. **Create an Admin Superuser** (optional, to manage doctors/schedules via `/admin/`):
   ```bash
   python manage.py createsuperuser
   ```

5. **Run the Development Server**:
   ```bash
   python manage.py runserver
   ```

6. **Open in Browser**:
   - Main Homepage: `http://127.0.0.1:8000/`
   - Patient Registration: `http://127.0.0.1:8000/accounts/register/patient/`
   - Doctor Registration: `http://127.0.0.1:8000/accounts/register/doctor/`
   - Login: `http://127.0.0.1:8000/accounts/login/`
   - Admin Panel: `http://127.0.0.1:8000/admin/`

7. **Run the tests** (optional):
   ```bash
   python manage.py test
   ```

## Update: departments & doctor photos

After pulling this version run:

    pip install -r requirements.txt   # adds Pillow for image uploads
    python manage.py migrate

* Admin → Doctor → **Departments**: add name, photo and description. They show on the home page, `/doctor/departments/` and in the footer.
* Admin → Doctor → **Doctors** (or Doctor accounts → Add): upload a photo and pick a department.
* Uploaded files are stored in `media/`.
* Every page now extends `templates/base.html`, which includes the shared sticky navbar (`templates/partials/navbar.html`) and footer (`templates/partials/footer.html`).

## Update: AI Doctor Finder fixes & appointment slot verification

After pulling this version run:

    pip install -r requirements.txt   # adds google-genai and python-dotenv
    python manage.py migrate          # adds Schedule.slot_minutes + the one-appointment-per-slot rule

### AI Doctor Finder (chatbot)
* Needs `GEMINI_API_KEY` in `.env` (optional: `GEMINI_MODEL`, default `gemini-3.5-flash-lite`).
* The bot only ever recommends doctors that exist in your database. Gemini sees each doctor's
  department, specialization, degree, bio and schedule; the ids it returns are validated.
* If Gemini is unreachable (no key, no internet, quota, malformed answer) the chatbot falls
  back to a built-in keyword matcher so it keeps answering. Check the server error log for
  lines starting with `Gemini model ... failed` to see why.
* Free PythonAnywhere accounts can only reach allow-listed websites. If the AI never answers
  there, test with `curl https://generativelanguage.googleapis.com` from a PythonAnywhere
  console; if it is blocked, request allow-listing or use a paid account.
* The endpoint is rate limited to 20 messages per minute per visitor.

### Appointment time-slot verification
Each doctor's **Schedule** (Admin -> Doctors -> Schedules) now drives booking:

| Field | Example | Meaning |
|---|---|---|
| Days | `Mon, Wed, Fri` / `Monday to Friday` / `Any day` | Weekdays the doctor sits |
| Time slot | `10:00 AM - 01:00 PM` / `14:00-17:30` / `10-12` | Working hours |
| Slot minutes | `30` | Length of one appointment |

* The time range is split into slots (10:00-10:30, 10:30-11:00, ...). A patient must pick one of
  the listed free slots; other days, times outside the hours, off-boundary times and past times
  are rejected on the server (the page also hides them).
* **One doctor, one appointment per slot per day** - enforced in the form, again inside the
  booking transaction, and finally by a database constraint, so two patients can never get the
  same slot even if they click at the same instant. Cancelling an appointment frees its slot.
* A doctor with no valid schedule cannot be booked online - add at least one schedule row.
* Admin validates the Days / Time slot text when you save a schedule.
* Migration `0003` cancels any *pre-existing* duplicate bookings (same doctor, date and time),
  keeping the earliest, so the new database rule can be applied to old data.
* Slots JSON API used by the booking forms: `GET /doctor/<id>/slots/?date=YYYY-MM-DD`.

## Update: navigation, footer, chatbot window and data.json

* **AI Doctor Finder now opens the chat window.** The navbar item and the footer link used to point at
  the chatbot's POST-only API URL (which returned *405 Method Not Allowed*). They are now buttons carrying
  `data-chatbot-open`; clicking one opens the chat popup on the current page. The chat widget lives in
  `templates/partials/chatbot.html`, is included from `base.html`, and so works on **every** page. It can also
  be opened by adding `#ai` to any page URL, or from JavaScript with `MediQueueChat.open()`.
* **Navbar:** collapses to the hamburger menu below 1200px (nine items no longer get cramped), highlights the
  AI Doctor Finder button while the chat is open, and closes the mobile menu after a tap.
* **Footer:** links to every public page (Home, Departments, Doctors, About, Services, Contact, AI Doctor Finder),
  lists departments, and the copyright line has its own row.
* **home.html bug fixes:** an unclosed `<div class="container">`; the Bootstrap-4-only `input-group-append`
  class (breaks the input in Bootstrap 5); dead JS (`findDoctor`, `searchDoctors`) that referenced elements
  that did not exist; the missing doctor search box; department filtering matched by substring (now exact);
  department doctor counts ran 2 extra queries per tile (now one annotated query); doctors were shown a
  "Book Visit" button they cannot use; the "back to top" button sat on top of the chat button.
* **data.json** previously contained data from a different project (sarees, shirts, `myapp.*` models) and
  could not be loaded. It now holds this site's data: 8 departments, 8 doctor accounts, 8 doctors (with real
  bios, which the AI uses to match patients) and 8 schedules (without a schedule no doctor can be booked).
  Load it with:

      python manage.py loaddata data.json

  It is safe to run more than once (rows are updated by primary key). Only doctor accounts are included;
  your admin/patient accounts are not touched.
* `.env` is now in `.gitignore`; copy `.env.example` to `.env` and add your key.
