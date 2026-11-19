from django.shortcuts import render,redirect,get_object_or_404
from django.contrib.auth.decorators import login_required
from .models import Project

# Create your views here.


@login_required
def create_project(request):

    if request.method == 'POST':

        name = request.POST.get('name')
        description = request.POST.get('description')

        Project.objects.create(
            owner = request.user,
            name = name,
            description = description
        )

        return redirect('project_list')
    return render(request, 'projects/create_project.html')



@login_required
def project_list(request):

    project = Project.objects.filter(owner=request.user)

    return render(request,'projects/project_list.html',{'projects' : project})


@login_required
def project_detail(request,project_id):

    project = get_object_or_404(
        Project,
        id=project_id,
        owner=request.user
    )

    return render(request,'projects/project_detail.html',{'project' : project})




@login_required
def project_update(request,project_id):

    project = get_object_or_404(
        Project,
        id=project_id,
        owner=request.user
    )
    if request.method == 'POST':

        project.name = request.POST.get('name')
        project.description = request.POST.get('description')

        project.save()

        return redirect('project_detail', project_id=project.id)

    return render(request,'projects/project_update.html',{'project' : project})



@login_required
def project_delete(request,project_id):

    project = get_object_or_404(
        Project,
        id=project_id,
        owner=request.user
    )

    if request.method == 'POST':

        project.delete()

        return redirect('project_list')

    return render(request,'projects/project_delete.html',{'project': project})