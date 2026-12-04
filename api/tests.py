"""Phases 9 & 10: DRF REST API + JWT + Multi-Tenant API Isolation tests."""

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from organizations.models import Membership, Organization
from projects.models import Project
from tasks.models import Task

User = get_user_model()


class TaskFlowAPITests(APITestCase):
    def setUp(self):
        self.admin_a = User.objects.create_user(username='api_admin_a', email='aa@example.com', password='Password123!')
        self.emp_a = User.objects.create_user(username='api_emp_a', email='ea@example.com', password='Password123!')
        self.admin_b = User.objects.create_user(username='api_admin_b', email='ab@example.com', password='Password123!')

        self.org_a = Organization.objects.create(name='API Alpha', created_by=self.admin_a)
        self.org_b = Organization.objects.create(name='API Beta', created_by=self.admin_b)

        self.mb_admin_a = Membership.objects.create(user=self.admin_a, organization=self.org_a, role=Membership.ROLE_ADMIN)
        self.mb_emp_a = Membership.objects.create(user=self.emp_a, organization=self.org_a, role=Membership.ROLE_EMPLOYEE)
        self.mb_admin_b = Membership.objects.create(user=self.admin_b, organization=self.org_b, role=Membership.ROLE_ADMIN)

        self.proj_a = Project.objects.create(owner=self.admin_a, organization=self.org_a, name='API Project A')
        self.task_a = Task.objects.create(
            project=self.proj_a,
            title='API Task A',
            assigned_to=self.mb_emp_a,
            created_by=self.admin_a,
        )

    def _auth_jwt(self, username):
        resp = self.client.post(
            reverse('token_obtain_pair'),
            {'username': username, 'password': 'Password123!'},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        token = resp.data['access']
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')

    def test_jwt_auth_register_and_me(self):
        reg = self.client.post(
            reverse('api-register'),
            {'username': 'new_api_user', 'email': 'newapi@example.com', 'password': 'Password123!'},
            format='json',
        )
        self.assertEqual(reg.status_code, status.HTTP_201_CREATED)

        # Unauthenticated blocked
        self.assertEqual(self.client.get(reverse('api-me')).status_code, status.HTTP_401_UNAUTHORIZED)

        self._auth_jwt('api_admin_a')
        me = self.client.get(reverse('api-me'))
        self.assertEqual(me.status_code, status.HTTP_200_OK)
        self.assertEqual(me.data['username'], 'api_admin_a')
        self.assertEqual(len(me.data['organizations']), 1)

    def test_cross_tenant_api_isolation(self):
        self._auth_jwt('api_admin_b')
        # Company B admin cannot see Company A org, project, or task
        orgs = self.client.get('/api/v1/organizations/')
        self.assertEqual(orgs.data['count'], 1)
        self.assertEqual(orgs.data['results'][0]['slug'], self.org_b.slug)

        self.assertEqual(self.client.get(f'/api/v1/projects/{self.proj_a.id}/').status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.client.get(f'/api/v1/tasks/{self.task_a.id}/').status_code, status.HTTP_404_NOT_FOUND)

    def test_employee_api_permissions_and_task_workflow(self):
        self._auth_jwt('api_emp_a')
        # Employee cannot create org project
        bad_proj = self.client.post(
            '/api/v1/projects/',
            {'name': 'Unauthorized', 'organization': self.org_a.id},
            format='json',
        )
        self.assertEqual(bad_proj.status_code, status.HTTP_403_FORBIDDEN)

        # Assigned employee can transition task status and post comment via API
        status_resp = self.client.post(
            f'/api/v1/tasks/{self.task_a.id}/status/',
            {'status': Task.STATUS_IN_PROGRESS},
            format='json',
        )
        self.assertEqual(status_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(status_resp.data['status'], Task.STATUS_IN_PROGRESS)

        comment_resp = self.client.post(
            f'/api/v1/tasks/{self.task_a.id}/comments/',
            {'body': 'API comment update'},
            format='json',
        )
        self.assertEqual(comment_resp.status_code, status.HTTP_201_CREATED)
