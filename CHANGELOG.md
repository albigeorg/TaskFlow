# Changelog

All notable changes to TaskFlow are documented in this file.

## [0.3.0] - 2026-11-27 (Phase 3 — Multi-Tenant Organization Architecture)
### Added
- **`organizations` Django app** with `Organization`, `Membership`, and `OrganizationInvitation` models + `organizations/migrations/0001_initial.py`.
- **Slug auto-generation** with numeric suffix collision handling (`acme-corp`, `acme-corp-1`, …).
- **`Membership` model** with `UniqueConstraint(user, organization)`, indexed by `(organization, role, status)`, and scoped role constants (`admin`, `team_lead`, `employee`).
- **Token-based `OrganizationInvitation`** (UUID token, 7-day expiry, `unique_pending_org_invite` partial constraint preventing duplicate pending invites).
- **Tenant isolation service layer** (`organizations/services.py`): `get_org_and_membership_for_user` raises 404 (not 403) for non-members preventing tenant enumeration; `is_last_active_admin` protection; atomic `create_organization_with_admin`; `accept_organization_invitation` with email ownership + expiry checks.
- **`org_member_required` decorator** (`organizations/decorators.py`): login-required + membership check + optional role whitelist + sets `request.organization` / `request.membership`.
- **Context processor** (`organizations/context_processors.py`): `active_organization`, `active_membership`, `user_memberships`, `pending_invites_count` available in all templates.
- **Full Organization views**: `organization_list`, `create_organization`, `organization_dashboard`, `organization_settings` (admin only), `member_list`, `invite_member` (admin), `change_member_role` (admin, last-admin protected), `remove_member` (admin, last-admin protected), `revoke_invitation` (admin), `accept_invitation`, `switch_organization`.
- **Organization templates**: `organization_list.html`, `create_organization.html`, `organization_dashboard.html`, `organization_settings.html`, `member_list.html`.
- **Updated sidebar** with organization switcher, Employees link, Company Settings (admin only), and pending invite badge count.
- **Pillow 13.0.0** installed for `Organization.logo` `ImageField`.
- **16 automated Phase 3 tests**: `OrganizationModelTests`, `TenantIsolationTests`, `LastAdminProtectionTests`, `InvitationFlowTests`.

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
