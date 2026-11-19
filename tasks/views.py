from django.shortcuts import render,redirect,get_object_or_404
from django.contrib.auth.decorators import login_required
from projects.models import Project
from .models import Task

# Create your views here.


@login_required
def create_tasks(request,project_id):

    project = get_object_or_404(
        Project,
        id=project_id,
        owner=request.user 
    )

    if request.method == 'POST':

        title = request.POST.get('title')
        description = request.POST.get('description')
        priority = request.POST.get('priority')
        due_date = request.POST.get('due_date') or None

        Task.objects.create(
            project=project,
            title=title,
            description=description,
            priority=priority,
            due_date=due_date
        )

        return redirect('project_detail', project_id=project.id)

    return render(request,'tasks/create_tasks.html',{'project' : project})



@login_required
def list_task(request,project_id):

    project = get_object_or_404(
        Project,
        id=project_id,
        owner=request.user
    )

    project_tasks = project.tasks.all()


    context = {
        'project' : project,
        'project_tasks' : project_tasks
    }

    return render(request,'tasks/list_tasks.html',context)



@login_required
def task_update(request,task_id):

    task = get_object_or_404(
        Task,
        id=task_id,
        project__owner=request.user
    )

    if request.method == 'POST':
        task.title = request.POST.get('title')
        task.description = request.POST.get('description')
        task.priority = request.POST.get('priority')
        task.due_date = request.POST.get('due_date') or None

        task.save()

        return redirect('list_task', project_id=task.project.id)

    return render(request,'tasks/task_update.html',{ 'task' : task })



@login_required
def task_delete(request,task_id):

    task = get_object_or_404(
        Task,
        id=task_id,
        project__owner = request.user
    )

    if request.method == 'POST':

        project_id = task.project.id
        task.delete()
        return redirect('list_task',project_id=project_id)


    return render(request,'tasks/task_delete.html',{ 'task' : task })