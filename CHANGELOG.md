# Changelog

All notable changes to TaskFlow are documented in this file.

## [1.0.0] - 2026-12-04 (Phases 4–13 Complete — Full Multi-Tenant SaaS Platform)
### Added
- **Phase 4 — Team Management**: `Team` & `TeamMember` models (`organizations/0002`), team CRUD, team lead assignment, role-scoped member management, Admin registrations, and `organizations/test_teams.py`.
- **Phase 5 — Organization-Based Projects**: `Project` extended with `organization`, `team`, `status`, `start_date`, `end_date` (nullable for backward compatibility with personal workspace projects), `ProjectMember` intermediary (`manager`/`contributor`/`viewer`), centralized authorization in `projects/services.py`, member management views, and `projects/test_org_projects.py`.
- **Phase 6 — Employee Task Assignment**: `Task.assigned_to` (`Membership` FK) & `Task.created_by`, same-organization validation, inline `assign_task` endpoint, and assignment filtering in `list_task` & `my_tasks`.
- **Phase 7 — Task Collaboration & Notifications**: `TaskComment` (soft delete), `TaskActivity` audit timeline, `TaskAttachment` (5 MB cap & extension allowlist), `Notification` inbox + unread topbar counter, and `tasks/tasks/<id>/` workspace (`task_detail.html`, `notifications.html`).
- **Phase 8 — Role-Based Reporting**: `/organizations/<slug>/reports/` with ORM-aggregated KPIs, team performance, employee workload breakdown, and formula-injection-safe CSV export.
- **Phase 9 — DRF REST API (`/api/v1/`)**: JWT auth (`SimpleJWT`), registration, `/auth/me/`, and multi-tenant ViewSets for Organizations, Teams, Projects, Tasks (`/status/`, `/comments/`), and Notifications (`api/tests.py`).
- **Phase 10 — Security Verification**: Comprehensive IDOR, role enforcement, dangerous upload rejection, open-redirect, CSV safety, and API cross-tenant tests (`tasks/test_collaboration.py`, `api/tests.py`).
- **Phases 11–13 — Production Readiness**: `DATABASE_URL` PostgreSQL config, DB indexes, Celery + Redis (`taskflow/celery.py`, `organizations/tasks.py`, `tasks/celery_tasks.py`), WhiteNoise static serving, `requirements.txt`, `Dockerfile`, `docker-compose.yml`, and `.dockerignore`.

## [0.3.0] - 2026-11-27 (Phase 3 — Multi-Tenant Organization Architecture)
### Added
- `organizations` app (`Organization`, `Membership`, `OrganizationInvitation`), collision-safe slugs, last-admin protection, email token invites, `org_member_required`, org switcher, and 16 organization tests.

## [0.2.0] - 2026-11-27 (MVP Day 2)
### Added
- Dashboard statistics, `My Tasks` workspace, search/filter/sort (`tasks/services.py`), responsive SaaS UI, and automated tests.

## [0.1.0] - 2026-11-27 (MVP Day 1)
### Added
- `accounts` auth + profile flows, `ProjectForm`/`TaskForm` validation, POST-only task status & priority management, `.env.example`, and initial tests.
