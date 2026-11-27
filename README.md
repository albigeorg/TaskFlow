# TaskFlow

TaskFlow is a project and task management web application built with Django, progressing incrementally toward a full multi-tenant SaaS platform.

## Current Phase: Phase 1 & 2 Complete (Django MVP + SaaS UI)

### Implemented Features
- **Authentication & Profiles (`accounts`)**: User registration, sign in, POST-only sign out, profile editing (`UserProfile`), password change, and password reset flow.
- **Project Management (`projects`)**: Owner-scoped CRUD (`create`, `list`, `detail`, `update`, `delete`) with server-side `ModelForm` validation, confirmation dialogs, and ORM task summaries.
- **Task Management (`tasks`)**: Owner-scoped CRUD, ISO due-date editing, POST-only status transitions (`pending -> in_progress | completed`, `in_progress -> completed`, `completed -> in_progress | pending`), and inline priority updates.
- **Search, Filtering & Sorting**: Search across task titles and descriptions; filter by status, priority, deadline state (`overdue`, `today`, `upcoming`, `none`), exact due date, and project (`My Tasks`); safe predefined sorting (`newest`, `oldest`, `due_asc`, `due_desc`, `priority_high`, `priority_low`).
- **Dashboard Analytics**: ORM `Count` / `Q` aggregations displaying total projects, total tasks, pending, in-progress, completed, overdue tasks, completion progress bar, recent items, and upcoming deadlines.
- **SaaS Interface**: Dark navy sidebar (`#172554`), light workspace (`#F8FAFC`), white cards, reusable message alerts, deadline badges, responsive mobile navigation, and custom `403`, `404`, and `500` error pages.

## Tech Stack
- **Backend**: Python 3.14, Django 6.1.3, `python-dotenv`
- **Database**: SQLite (MVP), PostgreSQL planned for Phase 11
- **Frontend**: Django Templates, CSS3, minimal vanilla JS

## Setup & Local Development

1. **Activate the virtual environment**:
   ```powershell
   .\venv\Scripts\Activate.ps1
   ```
2. **Install dependencies** (if setting up fresh):
   ```powershell
   pip install django python-dotenv psycopg psycopg-binary
   ```
3. **Configure environment variables**:
   Copy `.env.example` to `.env` and set a strong `DJANGO_SECRET_KEY`.
4. **Apply database migrations**:
   ```powershell
   python manage.py migrate
   ```
5. **Run the development server**:
   ```powershell
   python manage.py runserver
   ```
6. **Run automated tests**:
   ```powershell
   python manage.py test
   ```

## Roadmap
See [DEVELOPMENT_PROGRESS.md](DEVELOPMENT_PROGRESS.md) for the full phase-by-phase plan (Multi-tenant Organizations, Teams, Project Members, Task Assignment, Collaboration, Reporting, DRF API, PostgreSQL, Redis/Celery, Docker).
