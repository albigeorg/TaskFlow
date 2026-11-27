from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from tasks.models import Task
from .forms import ProjectForm
from .models import Project


@login_required
def dashboard_view(request):
    """Render the user's SaaS dashboard with ORM-aggregated project and task metrics."""
    today = timezone.localdate()
    upcoming_limit = today + timedelta(days=7)

    user_projects = Project.objects.filter(owner=request.user)
    user_tasks = Task.objects.filter(project__owner=request.user)

    task_stats = user_tasks.aggregate(
        total_tasks=Count('id'),
        pending_tasks=Count('id', filter=Q(status=Task.STATUS_PENDING)),
        in_progress_tasks=Count('id', filter=Q(status=Task.STATUS_IN_PROGRESS)),
        completed_tasks=Count('id', filter=Q(status=Task.STATUS_COMPLETED)),
        overdue_tasks=Count(
            'id',
            filter=Q(due_date__lt=today) & ~Q(status=Task.STATUS_COMPLETED),
        ),
    )

    total_projects = user_projects.count()
    total_tasks = task_stats['total_tasks'] or 0
    completed_tasks = task_stats['completed_tasks'] or 0
    completion_rate = round((completed_tasks / total_tasks) * 100) if total_tasks else 0

    recent_projects = (
        user_projects.annotate(
            total_task_count=Count('tasks'),
            completed_task_count=Count('tasks', filter=Q(tasks__status=Task.STATUS_COMPLETED)),
        )
        .order_by('-updated_at')[:5]
    )

    recent_tasks = user_tasks.select_related('project').order_by('-created_at')[:5]

    upcoming_deadlines = (
        user_tasks.select_related('project')
        .filter(due_date__gte=today, due_date__lte=upcoming_limit)
        .exclude(status=Task.STATUS_COMPLETED)
        .order_by('due_date', '-created_at')[:6]
    )

    overdue_task_list = (
        user_tasks.select_related('project')
        .filter(due_date__lt=today)
        .exclude(status=Task.STATUS_COMPLETED)
        .order_by('due_date', '-created_at')[:6]
    )

    context = {
        'total_projects': total_projects,
        'total_tasks': total_tasks,
        'pending_tasks': task_stats['pending_tasks'] or 0,
        'in_progress_tasks': task_stats['in_progress_tasks'] or 0,
        'completed_tasks': completed_tasks,
        'overdue_tasks': task_stats['overdue_tasks'] or 0,
        'completion_rate': completion_rate,
        'recent_projects': recent_projects,
        'recent_tasks': recent_tasks,
        'upcoming_deadlines': upcoming_deadlines,
        'overdue_task_list': overdue_task_list,
    }
    return render(request, 'projects/dashboard.html', context)


@login_required
def create_project(request):
    """Create a new project owned by the authenticated user."""
    if request.method == 'POST':
        form = ProjectForm(request.POST)
        if form.is_valid():
            project = form.save(commit=False)
            project.owner = request.user
            project.save()
            messages.success(request, f'Project "{project.name}" created successfully.')
            return redirect('project_list')
        messages.error(request, 'Please correct the errors below.')
    else:
        form = ProjectForm()

    return render(request, 'projects/create_project.html', {'form': form})


@login_required
def project_list(request):
    """List projects owned by the authenticated user with ORM task summaries."""
    projects = (
        Project.objects.filter(owner=request.user)
        .annotate(
            task_count=Count('tasks'),
            completed_count=Count('tasks', filter=Q(tasks__status=Task.STATUS_COMPLETED)),
        )
        .order_by('-updated_at')
    )
    return render(request, 'projects/project_list.html', {'projects': projects})


@login_required
def project_detail(request, project_id):
    """Show details for a single project owned by the user."""
    project = get_object_or_404(Project, id=project_id, owner=request.user)
    today = timezone.localdate()
    summary = project.tasks.aggregate(
        total=Count('id'),
        pending=Count('id', filter=Q(status=Task.STATUS_PENDING)),
        in_progress=Count('id', filter=Q(status=Task.STATUS_IN_PROGRESS)),
        completed=Count('id', filter=Q(status=Task.STATUS_COMPLETED)),
        overdue=Count('id', filter=Q(due_date__lt=today) & ~Q(status=Task.STATUS_COMPLETED)),
    )
    tasks_qs = project.tasks.all().order_by('-created_at')[:5]
    return render(
        request,
        'projects/project_detail.html',
        {'project': project, 'project_tasks': tasks_qs, 'summary': summary},
    )


@login_required
def project_update(request, project_id):
    """Update an existing project owned by the user."""
    project = get_object_or_404(Project, id=project_id, owner=request.user)
    if request.method == 'POST':
        form = ProjectForm(request.POST, instance=project)
        if form.is_valid():
            form.save()
            messages.success(request, f'Project "{project.name}" updated.')
            return redirect('project_detail', project_id=project.id)
        messages.error(request, 'Please correct the errors below.')
    else:
        form = ProjectForm(instance=project)

    return render(request, 'projects/project_update.html', {'project': project, 'form': form})


@login_required
def project_delete(request, project_id):
    """Confirm and delete a project owned by the user."""
    project = get_object_or_404(Project, id=project_id, owner=request.user)
    if request.method == 'POST':
        project_name = project.name
        project.delete()
        messages.success(request, f'Project "{project_name}" deleted.')
        return redirect('project_list')

    return render(request, 'projects/project_delete.html', {'project': project})
