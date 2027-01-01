# Event Registration System

A Django + Django REST Framework backend (with a built-in web portal and admin panel) for managing events and user registrations.

## Features

- **Backend & Routing**: Django 6 + Django REST Framework (`config/`, `events/`).
- **Database Models**: `Event` and `Registration` linked to Django `User`, with unique `(user, event)` constraint, atomic capacity checks, deadlines, and clean cancellation/re-registration flow.
- **REST API**: Browse/filter events, view event details, submit registration forms, and view/cancel personal registrations.
- **Organizer Auth & Admin Panel**: Token + Session authentication, staff/organizer permissions for event CRUD and attendee lists, and a customized Django Admin interface at `/admin/`.
- **Web Portal**: Lightweight UI at `/` backed directly by the REST API.
- **Database Flexibility**: Uses SQLite by default for zero-config local runs and switches to PostgreSQL automatically when `POSTGRES_DB` is set.

## Quick Start

```powershell
# 1. Activate the virtual environment
.\.venv\Scripts\Activate.ps1

# 2. Apply migrations (already applied if db.sqlite3 exists)
python manage.py migrate

# 3. Load sample events & users (optional)
python manage.py seed_events

# 4. Run the development server
python manage.py runserver
```

Then open:
- Web Portal: http://127.0.0.1:8000/
- API Root: http://127.0.0.1:8000/api/
- Django Admin: http://127.0.0.1:8000/admin/

### Sample Accounts (created by `seed_events`)
- **Organizer / Admin**: `organizer` / `organizer123!`
- **Attendee**: `attendee` / `attendee123!`

## API Endpoints

| Method | Endpoint | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/api/` | Public | API index |
| `POST` | `/api/auth/register/` | Public | Register a user account (returns token) |
| `POST` | `/api/auth/login/` | Public | Obtain auth token |
| `POST` | `/api/auth/logout/` | Required | Revoke auth token & log out |
| `GET` | `/api/auth/me/` | Required | Get current user profile |
| `GET` | `/api/events/` | Public | List published events (`?search=`, `?category=`, `?upcoming=true`, `?available=true`) |
| `POST` | `/api/events/` | Staff | Create an event |
| `GET` | `/api/events/<id>/` | Public | View event details (includes caller's registration status if signed in) |
| `PUT/PATCH` | `/api/events/<id>/` | Organizer / Superuser | Update an event |
| `DELETE` | `/api/events/<id>/` | Organizer / Superuser | Delete an event |
| `POST` | `/api/events/<id>/register/` | Required | Submit registration form (`full_name`, `email`, `phone`, `notes`) |
| `GET` | `/api/events/<id>/registrations/` | Organizer / Superuser | List attendee registrations for an event |
| `GET` | `/api/registrations/` | Required | List current user's registrations (`?status=confirmed\|cancelled`) |
| `GET` | `/api/registrations/<id>/` | Owner / Staff | View a specific registration |
| `POST` | `/api/registrations/<id>/cancel/` | Owner / Staff | Cancel a registration |
| `DELETE` | `/api/registrations/<id>/` | Owner / Staff | Cancel a registration (preserves record as `cancelled`) |

Pass the token on protected requests via header:
```http
Authorization: Token <your-token>
```

## Using PostgreSQL

1. Install `psycopg[binary]` (uncomment it in `requirements.txt`).
2. Set environment variables before running `manage.py`:
   - `POSTGRES_DB`
   - `POSTGRES_USER` (default: `postgres`)
   - `POSTGRES_PASSWORD`
   - `POSTGRES_HOST` (default: `127.0.0.1`)
   - `POSTGRES_PORT` (default: `5432`)
3. Run `python manage.py migrate`.

## Running Tests

```powershell
python manage.py test
```
