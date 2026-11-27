from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from tasks.models import Task
from .models import Project

User = get_user_model()


class ProjectCrudAndSecurityTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username='owner', password='Password123!')
        self.other = User.objects.create_user(username='other', password='Password123!')
        self.project = Project.objects.create(
            owner=self.owner,
            name='Alpha Launch',
            description='Core launch project',
        )

    def test_unauthenticated_redirected_to_accounts_login(self):
        resp = self.client.get(reverse('project_list'))
        self.assertRedirects(resp, f"{reverse('accounts:login')}?next={reverse('project_list')}")

    def test_create_project_rejects_blank_name(self):
        self.client.force_login(self.owner)
        resp = self.client.post(reverse('create_project'), {'name': '   ', 'description': 'Desc'})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Project.objects.count(), 1)

    def test_owner_can_crud_project(self):
        self.client.force_login(self.owner)
        create_resp = self.client.post(
            reverse('create_project'),
            {'name': 'Beta Project', 'description': 'Details'},
        )
        self.assertRedirects(create_resp, reverse('project_list'))
        beta = Project.objects.get(name='Beta Project')

        update_resp = self.client.post(
            reverse('project_update', args=[beta.id]),
            {'name': 'Beta Updated', 'description': 'Updated details'},
        )
        self.assertRedirects(update_resp, reverse('project_detail', args=[beta.id]))
        beta.refresh_from_db()
        self.assertEqual(beta.name, 'Beta Updated')

        delete_resp = self.client.post(reverse('project_delete', args=[beta.id]))
        self.assertRedirects(delete_resp, reverse('project_list'))
        self.assertFalse(Project.objects.filter(id=beta.id).exists())

    def test_non_owner_cannot_access_update_or_delete_project(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse('project_detail', args=[self.project.id])).status_code, 404)
        self.assertEqual(self.client.post(reverse('project_update', args=[self.project.id]), {'name': 'Hacked'}).status_code, 404)
        self.assertEqual(self.client.post(reverse('project_delete', args=[self.project.id])).status_code, 404)
        self.assertTrue(Project.objects.filter(id=self.project.id).exists())


class DashboardStatisticsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='dashuser', password='Password123!')
        self.other = User.objects.create_user(username='otheruser', password='Password123!')
        today = timezone.localdate()

        self.p1 = Project.objects.create(owner=self.user, name='Main SaaS')
        self.p2 = Project.objects.create(owner=self.user, name='Mobile App')
        other_project = Project.objects.create(owner=self.other, name='Private Other')

        Task.objects.create(
            project=self.p1,
            title='Overdue Pending',
            status=Task.STATUS_PENDING,
            due_date=today - timedelta(days=2),
        )
        Task.objects.create(
            project=self.p1,
            title='Active In Progress',
            status=Task.STATUS_IN_PROGRESS,
            due_date=today + timedelta(days=2),
        )
        Task.objects.create(
            project=self.p2,
            title='Completed Past Due',
            status=Task.STATUS_COMPLETED,
            due_date=today - timedelta(days=5),
        )
        Task.objects.create(
            project=other_project,
            title='Other Overdue',
            status=Task.STATUS_PENDING,
            due_date=today - timedelta(days=1),
        )

    def test_dashboard_requires_login(self):
        resp = self.client.get(reverse('dashboard'))
        self.assertRedirects(resp, f"{reverse('accounts:login')}?next={reverse('dashboard')}")

    def test_dashboard_aggregates_only_authenticated_users_data(self):
        self.client.force_login(self.user)
        resp = self.client.get(reverse('dashboard'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context['total_projects'], 2)
        self.assertEqual(resp.context['total_tasks'], 3)
        self.assertEqual(resp.context['pending_tasks'], 1)
        self.assertEqual(resp.context['in_progress_tasks'], 1)
        self.assertEqual(resp.context['completed_tasks'], 1)
        self.assertEqual(resp.context['overdue_tasks'], 1)
        self.assertNotContains(resp, 'Private Other')
        self.assertNotContains(resp, 'Other Overdue')
