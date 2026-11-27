# Changelog

All notable changes to TaskFlow are documented in this file.

## [0.2.0] - 2026-11-27 (MVP Day 2)
### Added
- **Dashboard (`/`)**: ORM-aggregated statistics (`total_projects`, `total_tasks`, `pending`, `in_progress`, `completed`, `overdue`), completion progress bar, recent projects/tasks, upcoming deadlines, and overdue task list.
- **My Tasks (`/tasks/my-tasks/`)**: Cross-project task workspace with project filter.
- **Search, Filtering & Sorting**: Shared `tasks/services.py` query pipeline supporting title/description search, status/priority/deadline/due-date filtering, and safe predefined sort keys.
- **Phase 2 SaaS UI**: Modular `sidebar.html`, `topbar.html`, `task_card.html`, responsive mobile drawer, deadline status badges, and custom `403.html`, `404.html`, `500.html` templates.
- **Automated Tests**: Added `DashboardStatisticsTests`, `TaskSearchFilterSortTests`, and safe redirect tests.

## [0.1.0] - 2026-11-27 (MVP Day 1)
### Added
- **Authentication (`accounts`)**: `UserProfile` model + migration `0001_initial`, registration, login, POST logout, profile update, password change, and password reset views/templates.
- **Forms & Validation**: `ProjectForm` and `TaskForm` with server-side validation, flash messages, and Django Admin registrations.
- **Status & Priority Management**: POST-only `update_task_status` enforcing allowed status transitions and `update_task_priority`.
- **Environment Config**: `.env.example` and `python-dotenv` integration in `taskflow/settings.py`; fixed `EMAIL_BACKEND` (replacing invalid `MAILERS`) and `LOGIN_URL`.
- **Automated Tests**: Initial test suites for `accounts`, `projects`, and `tasks`.
