"""Phase 8: Role-based reporting & analytics for organizations, teams, and employees."""

import csv

from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

from projects.models import Project
from projects.services import get_accessible_projects
from tasks.models import Task
from .decorators import org_member_required
from .models import Membership, Team


def _csv_safe(value) -> str:
    """Neutralize spreadsheet formula injection characters."""
    text = str(value or '')
    if text and text[0] in ('=', '+', '-', '@', '\t', '\r'):
        return "'" + text
    return text


@org_member_required()
def organization_reports(request, org_slug):
    """Render role-scoped analytics (Company Admin, Team Lead, Employee) + CSV export."""
    org = request.organization
    membership = request.membership
    today = timezone.localdate()

    accessible_projects = get_accessible_projects(request.user, membership)

    if membership.is_admin:
        report_scope = 'Company-Wide Analytics'
        tasks_qs = Task.objects.filter(project__organization=org)
        teams_qs = Team.objects.filter(organization=org)
        members_qs = org.memberships.filter(status=Membership.STATUS_ACTIVE)
    elif membership.is_team_lead:
        report_scope = 'Team Lead Analytics'
        tasks_qs = Task.objects.filter(project__in=accessible_projects)
        teams_qs = Team.objects.filter(
            Q(organization=org) & (Q(team_lead=membership) | Q(team_members__membership=membership))
        ).distinct()
        members_qs = org.memberships.filter(
            Q(status=Membership.STATUS_ACTIVE)
            & (Q(team_memberships__team__in=teams_qs) | Q(pk=membership.pk))
        ).distinct()
    else:
        report_scope = 'Personal Workload Report'
        tasks_qs = Task.objects.filter(project__organization=org, assigned_to=membership)
        teams_qs = Team.objects.filter(organization=org, team_members__membership=membership).distinct()
        members_qs = org.memberships.filter(pk=membership.pk)

    if (request.GET.get('export') or '').strip() == 'csv':
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = f'attachment; filename="{org.slug}-tasks-report.csv"'
        writer = csv.writer(response)
        writer.writerow(['Project', 'Task Title', 'Status', 'Priority', 'Assignee', 'Due Date'])
        for t in tasks_qs.select_related('project', 'assigned_to__user').order_by('project__name', 'due_date'):
            writer.writerow([
                _csv_safe(t.project.name),
                _csv_safe(t.title),
                _csv_safe(t.get_status_display()),
                _csv_safe(t.get_priority_display()),
                _csv_safe(t.assigned_to.user.username if t.assigned_to_id else 'Unassigned'),
                _csv_safe(t.due_date.isoformat() if t.due_date else ''),
            ])
        return response

    task_stats = tasks_qs.aggregate(
        total=Count('id', distinct=True),
        pending=Count('id', filter=Q(status=Task.STATUS_PENDING), distinct=True),
        in_progress=Count('id', filter=Q(status=Task.STATUS_IN_PROGRESS), distinct=True),
        completed=Count('id', filter=Q(status=Task.STATUS_COMPLETED), distinct=True),
        overdue=Count(
            'id',
            filter=Q(due_date__lt=today) & ~Q(status=Task.STATUS_COMPLETED),
            distinct=True,
        ),
        high_priority=Count(
            'id',
            filter=Q(priority=Task.PRIORITY_HIGH) & ~Q(status=Task.STATUS_COMPLETED),
            distinct=True,
        ),
    )

    total_tasks = task_stats['total'] or 0
    completed_tasks = task_stats['completed'] or 0
    completion_rate = round((completed_tasks / total_tasks) * 100) if total_tasks else 0

    project_breakdown = accessible_projects.aggregate(
        total=Count('id', distinct=True),
        active=Count('id', filter=Q(status=Project.STATUS_ACTIVE), distinct=True),
        on_hold=Count('id', filter=Q(status=Project.STATUS_ON_HOLD), distinct=True),
        completed=Count('id', filter=Q(status=Project.STATUS_COMPLETED), distinct=True),
    )

    team_breakdown = (
        teams_qs.select_related('team_lead__user')
        .annotate(
            member_count=Count('team_members', distinct=True),
            project_count=Count('projects', distinct=True),
            total_tasks=Count('projects__tasks', distinct=True),
            completed_tasks=Count(
                'projects__tasks',
                filter=Q(projects__tasks__status=Task.STATUS_COMPLETED),
                distinct=True,
            ),
            overdue_tasks=Count(
                'projects__tasks',
                filter=Q(projects__tasks__due_date__lt=today)
                & ~Q(projects__tasks__status=Task.STATUS_COMPLETED),
                distinct=True,
            ),
        )
        .order_by('name')
    )

    workload_rows = (
        members_qs.select_related('user')
        .annotate(
            assigned_total=Count('assigned_tasks', filter=Q(assigned_tasks__project__organization=org), distinct=True),
            pending_count=Count(
                'assigned_tasks',
                filter=Q(assigned_tasks__project__organization=org, assigned_tasks__status=Task.STATUS_PENDING),
                distinct=True,
            ),
            in_progress_count=Count(
                'assigned_tasks',
                filter=Q(assigned_tasks__project__organization=org, assigned_tasks__status=Task.STATUS_IN_PROGRESS),
                distinct=True,
            ),
            completed_count=Count(
                'assigned_tasks',
                filter=Q(assigned_tasks__project__organization=org, assigned_tasks__status=Task.STATUS_COMPLETED),
                distinct=True,
            ),
            overdue_count=Count(
                'assigned_tasks',
                filter=Q(assigned_tasks__project__organization=org, assigned_tasks__due_date__lt=today)
                & ~Q(assigned_tasks__status=Task.STATUS_COMPLETED),
                distinct=True,
            ),
        )
        .order_by('-assigned_total', 'user__username')
    )

    return render(
        request,
        'organizations/reports.html',
        {
            'organization': org,
            'membership': membership,
            'report_scope': report_scope,
            'task_stats': task_stats,
            'completion_rate': completion_rate,
            'project_breakdown': project_breakdown,
            'team_breakdown': team_breakdown,
            'workload_rows': workload_rows,
        },
    )
