from django.urls import path
from . import views

urlpatterns = [
    path('create_project/', views.create_project, name='create_project'),
    path('project_list/', views.project_list, name='project_list'),
    path('project_detail/<int:project_id>/', views.project_detail, name='project_detail'),
    path('project_update/<int:project_id>/', views.project_update, name='project_update'),
    path('project_delete/<int:project_id>/', views.project_delete, name='project_delete'),
    path('project_detail/<int:project_id>/members/add/', views.add_project_member, name='add_project_member'),
    path('project_detail/<int:project_id>/members/<int:member_id>/remove/', views.remove_project_member, name='remove_project_member'),
]
