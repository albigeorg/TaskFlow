# TaskFlow

TaskFlow is a multi-tenant SaaS Project and Task Management platform built with Django, Django REST Framework, PostgreSQL, Redis, Celery, and Docker.

## Implemented Features

- **Multi-Tenant Organizations (`organizations`)**: Independent company workspaces with slug routing, Company Admin / Team Lead / Employee roles, session org switcher, token-based email invitations, and strict tenant isolation.
- **Team Management (`organizations`)**: Teams per organization, team lead assignment, and team membership management.
- **Organization & Personal Projects (`projects`)**: Role-scoped project CRUD, project status/timeline tracking, progress bars, and `ProjectMember` role assignments (`manager`, `contributor`, `viewer`).
- **Task Management, Assignment & Collaboration (`tasks`)**: Employee task assignment, status transition enforcement, priority updates, search/filtering/sorting, comments with soft deletion, validated file attachments, activity timelines, and in-app notifications.
- **Role-Based Reporting**: Company-wide, team-lead, and personal workload analytics with formula-safe CSV export (`/organizations/<slug>/reports/`).
- **REST API (`/api/v1/`)**: Django REST Framework + SimpleJWT endpoints for authentication, organizations, teams, projects, tasks, comments, and notifications.
- **Background Jobs & Production Stack**: Celery + Redis async invitation emails and deadline reminders (eager in-process fallback when Redis is unset), PostgreSQL support via `DATABASE_URL`, WhiteNoise static files, and Docker Compose orchestration.

## Tech Stack

- **Backend**: Python 3.14, Django 6.1.3, Django REST Framework, SimpleJWT
- **Database**: SQLite (local dev default) / PostgreSQL 16 (`DATABASE_URL`)
- **Async Queue**: Celery + Redis
- **Deployment**: Docker, Docker Compose, Gunicorn, WhiteNoise

## Local Development Setup (SQLite)

1. **Activate virtual environment**:
   ```powershell
   .\venv\Scripts\Activate.ps1
   ```
2. **Install dependencies**:
   ```powershell
   pip install -r requirements.txt
   ```
3. **Configure environment variables**:
   Copy `.env.example` to `.env` and set `DJANGO_SECRET_KEY`.
4. **Apply database migrations**:
   ```powershell
   python manage.py migrate
   ```
5. **Run the development server**:
   ```powershell
   python manage.py runserver
   ```
6. **Run the automated test suite**:
   ```powershell
   python manage.py test
   ```

## Docker Production Stack (PostgreSQL + Redis + Celery)

```bash
cp .env.example .env
docker compose up --build
```

Services started by `docker-compose.yml`:
- `web`: Django + Gunicorn + WhiteNoise on port `8000`
- `db`: PostgreSQL 16
- `redis`: Redis 7 broker & result backend
- `celery_worker`: Celery background task worker
