from django.urls import path

from . import views

urlpatterns = [
    path('my-tasks/', views.my_tasks, name='my_tasks'),
    path('projects/<int:project_id>/create/', views.create_tasks, name='create_tasks'),
    path('projects/<int:project_id>/tasks/', views.list_task, name='list_task'),
    path('tasks/<int:task_id>/update/', views.task_update, name='task_update'),
    path('tasks/<int:task_id>/delete/', views.task_delete, name='task_delete'),
    path('tasks/<int:task_id>/status/', views.update_task_status, name='update_task_status'),
    path('tasks/<int:task_id>/priority/', views.update_task_priority, name='update_task_priority'),
]
