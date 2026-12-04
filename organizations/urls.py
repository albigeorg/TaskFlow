from django.urls import path

from . import report_views
from . import team_views
from . import views

app_name = 'organizations'

urlpatterns = [
    path('', views.organization_list, name='list'),
    path('create/', views.create_organization, name='create'),
    path('invitations/<uuid:token>/accept/', views.accept_invitation, name='accept_invitation'),
    path('<slug:org_slug>/', views.organization_dashboard, name='dashboard'),
    path('<slug:org_slug>/switch/', views.switch_organization, name='switch'),
    path('<slug:org_slug>/settings/', views.organization_settings, name='settings'),
    path('<slug:org_slug>/reports/', report_views.organization_reports, name='reports'),
    path('<slug:org_slug>/members/', views.member_list, name='member_list'),
    path('<slug:org_slug>/invite/', views.invite_member, name='invite'),
    path('<slug:org_slug>/members/<int:member_id>/role/', views.change_member_role, name='change_member_role'),
    path('<slug:org_slug>/members/<int:member_id>/remove/', views.remove_member, name='remove_member'),
    path('<slug:org_slug>/invitations/<int:invite_id>/revoke/', views.revoke_invitation, name='revoke_invitation'),
    # Team URLs
    path('<slug:org_slug>/teams/', team_views.team_list, name='team_list'),
    path('<slug:org_slug>/teams/create/', team_views.create_team, name='create_team'),
    path('<slug:org_slug>/teams/<int:team_id>/', team_views.team_detail, name='team_detail'),
    path('<slug:org_slug>/teams/<int:team_id>/edit/', team_views.edit_team, name='edit_team'),
    path('<slug:org_slug>/teams/<int:team_id>/delete/', team_views.delete_team, name='delete_team'),
    path('<slug:org_slug>/teams/<int:team_id>/members/add/', team_views.add_team_member, name='add_team_member'),
    path('<slug:org_slug>/teams/<int:team_id>/members/<int:member_id>/remove/', team_views.remove_team_member, name='remove_team_member'),
    path('<slug:org_slug>/teams/<int:team_id>/lead/', team_views.assign_team_lead, name='assign_team_lead'),
]
