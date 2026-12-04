from django.urls import path

from . import views

urlpatterns = [
    path('my-tasks/', views.my_tasks, name='my_tasks'),
    path('notifications/', views.notification_list, name='notifications'),
    path('notifications/read-all/', views.mark_all_notifications_read, name='mark_all_notifications_read'),
    path('notifications/<int:notification_id>/read/', views.mark_notification_read, name='mark_notification_read'),
    path('projects/<int:project_id>/create/', views.create_tasks, name='create_tasks'),
    path('projects/<int:project_id>/tasks/', views.list_task, name='list_task'),
    path('tasks/<int:task_id>/', views.task_detail, name='task_detail'),
    path('tasks/<int:task_id>/update/', views.task_update, name='task_update'),
    path('tasks/<int:task_id>/delete/', views.task_delete, name='task_delete'),
    path('tasks/<int:task_id>/status/', views.update_task_status, name='update_task_status'),
    path('tasks/<int:task_id>/priority/', views.update_task_priority, name='update_task_priority'),
    path('tasks/<int:task_id>/assign/', views.assign_task, name='assign_task'),
    path('tasks/<int:task_id>/comments/add/', views.add_task_comment, name='add_task_comment'),
    path('tasks/<int:task_id>/comments/<int:comment_id>/delete/', views.delete_task_comment, name='delete_task_comment'),
    path('tasks/<int:task_id>/attachments/upload/', views.upload_task_attachment, name='upload_task_attachment'),
    path('tasks/<int:task_id>/attachments/<int:attachment_id>/delete/', views.delete_task_attachment, name='delete_task_attachment'),
]
