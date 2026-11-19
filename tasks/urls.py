from django.urls import path
from . import views


urlpatterns = [
    path('projects/<int:project_id>/create/',views.create_tasks,name='create_tasks'),
    path('projects/<int:project_id>/tasks/',views.list_task,name='list_task'),
    path('tasks/<int:task_id>/update/',views.task_update,name='task_update'),
    path('tasks/<int:task_id>/delete/',views.task_delete,name='task_delete'),
]