"""Phase 5: Organization-based projects & ProjectMember tests."""

from datetime import date

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from organizations.models import Membership, Organization, Team
from projects.models import Project, ProjectMember
from tasks.models import Task

User = get_user_model()


class OrgProjectIsolationTests(TestCase):
    def setUp(self):
        self.admin_a = User.objects.create_user(username='admin_a', password='Password123!')
        self.lead_a = User.objects.create_user(username='lead_a', password='Password123!')
        self.emp_a1 = User.objects.create_user(username='emp_a1', password='Password123!')
        self.emp_a2 = User.objects.create_user(username='emp_a2', password='Password123!')
        self.admin_b = User.objects.create_user(username='admin_b', password='Password123!')

        self.org_a = Organization.objects.create(name='Alpha Inc', created_by=self.admin_a)
        self.org_b = Organization.objects.create(name='Beta LLC', created_by=self.admin_b)

        self.mb_admin_a = Membership.objects.create(user=self.admin_a, organization=self.org_a, role=Membership.ROLE_ADMIN)
        self.mb_lead_a = Membership.objects.create(user=self.lead_a, organization=self.org_a, role=Membership.ROLE_TEAM_LEAD)
        self.mb_emp_a1 = Membership.objects.create(user=self.emp_a1, organization=self.org_a, role=Membership.ROLE_EMPLOYEE)
        self.mb_emp_a2 = Membership.objects.create(user=self.emp_a2, organization=self.org_a, role=Membership.ROLE_EMPLOYEE)
        self.mb_admin_b = Membership.objects.create(user=self.admin_b, organization=self.org_b, role=Membership.ROLE_ADMIN)

        self.team_a = Team.objects.create(organization=self.org_a, name='Backend', team_lead=self.mb_lead_a)
        self.proj_a = Project.objects.create(
            owner=self.admin_a,
            organization=self.org_a,
            team=self.team_a,
            name='Alpha Platform',
            status=Project.STATUS_ACTIVE,
        )
        ProjectMember.objects.create(project=self.proj_a, membership=self.mb_emp_a1, role=ProjectMember.ROLE_CONTRIBUTOR)

        self.proj_b = Project.objects.create(
            owner=self.admin_b,
            organization=self.org_b,
            name='Beta Secret',
            status=Project.STATUS_ACTIVE,
        )

    def test_admin_and_team_lead_can_create_org_project_employee_forbidden(self):
        self.client.force_login(self.emp_a1)
        resp_emp = self.client.post(reverse('create_project'), {'name': 'Emp Attempt', 'description': ''})
        self.assertEqual(resp_emp.status_code, 403)
        self.assertFalse(Project.objects.filter(name='Emp Attempt').exists())

        self.client.force_login(self.lead_a)
        resp_lead = self.client.post(
            reverse('create_project'),
            {'name': 'Lead Project', 'description': 'Scoped', 'status': Project.STATUS_ACTIVE, 'team': self.team_a.id},
        )
        self.assertRedirects(resp_lead, reverse('project_list'))
        lead_proj = Project.objects.get(name='Lead Project')
        self.assertEqual(lead_proj.organization_id, self.org_a.id)
        self.assertTrue(ProjectMember.objects.filter(project=lead_proj, membership=self.mb_lead_a).exists())

    def test_cross_tenant_project_access_returns_404(self):
        self.client.force_login(self.admin_b)
        self.assertEqual(self.client.get(reverse('project_detail', args=[self.proj_a.id])).status_code, 404)
        self.assertEqual(self.client.post(reverse('project_update', args=[self.proj_a.id]), {'name': 'X'}).status_code, 404)
        self.assertEqual(self.client.post(reverse('project_delete', args=[self.proj_a.id])).status_code, 404)

    def test_employee_only_sees_assigned_or_member_projects(self):
        # emp_a1 is ProjectMember of proj_a -> can access
        self.client.force_login(self.emp_a1)
        self.assertEqual(self.client.get(reverse('project_detail', args=[self.proj_a.id])).status_code, 200)
        # emp_a2 is NOT in proj_a and has no assigned task -> 404
        self.client.force_login(self.emp_a2)
        self.assertEqual(self.client.get(reverse('project_detail', args=[self.proj_a.id])).status_code, 404)
        # Assigning a task in proj_a to emp_a2 grants view access
        Task.objects.create(project=self.proj_a, title='Assigned', assigned_to=self.mb_emp_a2)
        self.assertEqual(self.client.get(reverse('project_detail', args=[self.proj_a.id])).status_code, 200)

    def test_project_member_rejects_cross_org_and_invalid_dates(self):
        pm = ProjectMember(project=self.proj_a, membership=self.mb_admin_b)
        with self.assertRaises(ValidationError):
            pm.clean()

        invalid_proj = Project(
            owner=self.admin_a,
            organization=self.org_a,
            name='Bad Dates',
            start_date=date(2026, 12, 20),
            end_date=date(2026, 12, 10),
        )
        with self.assertRaises(ValidationError):
            invalid_proj.clean()

    def test_add_and_remove_project_member_views(self):
        self.client.force_login(self.admin_a)
        add_url = reverse('add_project_member', args=[self.proj_a.id])
        self.client.post(add_url, {'membership': self.mb_emp_a2.id, 'role': ProjectMember.ROLE_VIEWER})
        pm = ProjectMember.objects.get(project=self.proj_a, membership=self.mb_emp_a2)
        self.assertEqual(pm.role, ProjectMember.ROLE_VIEWER)

        # Cross-org member rejected
        self.client.post(add_url, {'membership': self.mb_admin_b.id, 'role': ProjectMember.ROLE_CONTRIBUTOR})
        self.assertFalse(ProjectMember.objects.filter(project=self.proj_a, membership=self.mb_admin_b).exists())

        rm_url = reverse('remove_project_member', args=[self.proj_a.id, pm.id])
        self.client.post(rm_url)
        self.assertFalse(ProjectMember.objects.filter(pk=pm.id).exists())
