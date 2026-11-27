from django.urls import path

from . import views

app_name = 'organizations'

urlpatterns = [
    path('', views.organization_list, name='list'),
    path('create/', views.create_organization, name='create'),
    path('invitations/<uuid:token>/accept/', views.accept_invitation, name='accept_invitation'),
    path('<slug:org_slug>/', views.organization_dashboard, name='dashboard'),
    path('<slug:org_slug>/switch/', views.switch_organization, name='switch'),
    path('<slug:org_slug>/settings/', views.organization_settings, name='settings'),
    path('<slug:org_slug>/members/', views.member_list, name='member_list'),
    path('<slug:org_slug>/invite/', views.invite_member, name='invite'),
    path('<slug:org_slug>/members/<int:member_id>/role/', views.change_member_role, name='change_member_role'),
    path('<slug:org_slug>/members/<int:member_id>/remove/', views.remove_member, name='remove_member'),
    path('<slug:org_slug>/invitations/<int:invite_id>/revoke/', views.revoke_invitation, name='revoke_invitation'),
]
