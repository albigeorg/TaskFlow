from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from projects.models import Project
from .models import Task

User = get_user_model()


class TaskManagementTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username='taskowner', password='Password123!')
        self.other = User.objects.create_user(username='intruder', password='Password123!')
        self.project = Project.objects.create(owner=self.owner, name='Platform Core')
        self.task = Task.objects.create(
            project=self.project,
            title='Build Auth',
            description='Implement user login',
            status=Task.STATUS_PENDING,
            priority=Task.PRIORITY_MEDIUM,
            due_date=date(2026, 12, 15),
        )

    def test_create_task_validates_empty_title_and_invalid_priority(self):
        self.client.force_login(self.owner)
        resp = self.client.post(
            reverse('create_tasks', args=[self.project.id]),
            {'title': '  ', 'priority': '', 'due_date': 'invalid-date'},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Task.objects.count(), 1)

    def test_task_update_renders_iso_due_date_and_saves(self):
        self.client.force_login(self.owner)
        get_resp = self.client.get(reverse('task_update', args=[self.task.id]))
        self.assertContains(get_resp, 'value="2026-12-15"')

        post_resp = self.client.post(
            reverse('task_update', args=[self.task.id]),
            {
                'title': 'Build Auth v2',
                'description': 'Updated',
                'priority': Task.PRIORITY_HIGH,
                'due_date': '2026-12-20',
            },
        )
        self.assertRedirects(post_resp, reverse('list_task', args=[self.project.id]))
        self.task.refresh_from_db()
        self.assertEqual(self.task.title, 'Build Auth v2')
        self.assertEqual(self.task.priority, Task.PRIORITY_HIGH)
        self.assertEqual(self.task.due_date, date(2026, 12, 20))

    def test_status_transitions_follow_allowed_rules(self):
        self.client.force_login(self.owner)
        url = reverse('update_task_status', args=[self.task.id])

        self.assertEqual(self.client.get(url).status_code, 405)

        self.client.post(url, {'status': Task.STATUS_IN_PROGRESS})
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, Task.STATUS_IN_PROGRESS)

        # in_progress -> pending is disallowed
        self.client.post(url, {'status': Task.STATUS_PENDING})
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, Task.STATUS_IN_PROGRESS)

        self.client.post(url, {'status': Task.STATUS_COMPLETED})
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, Task.STATUS_COMPLETED)

        self.client.post(url, {'status': Task.STATUS_IN_PROGRESS})
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, Task.STATUS_IN_PROGRESS)

        self.client.post(url, {'status': Task.STATUS_COMPLETED})
        self.client.post(url, {'status': Task.STATUS_PENDING})
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, Task.STATUS_PENDING)

    def test_status_rejects_invalid_value(self):
        self.client.force_login(self.owner)
        self.client.post(reverse('update_task_status', args=[self.task.id]), {'status': 'archived'})
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, Task.STATUS_PENDING)

    def test_priority_update_validates_and_saves(self):
        self.client.force_login(self.owner)
        url = reverse('update_task_priority', args=[self.task.id])
        self.client.post(url, {'priority': 'urgent'})
        self.task.refresh_from_db()
        self.assertEqual(self.task.priority, Task.PRIORITY_MEDIUM)

        self.client.post(url, {'priority': Task.PRIORITY_HIGH})
        self.task.refresh_from_db()
        self.assertEqual(self.task.priority, Task.PRIORITY_HIGH)

    def test_safe_next_redirect_blocks_open_redirect(self):
        self.client.force_login(self.owner)
        url = reverse('update_task_status', args=[self.task.id])

        safe_resp = self.client.post(url, {'status': Task.STATUS_IN_PROGRESS, 'next': reverse('my_tasks')})
        self.assertRedirects(safe_resp, reverse('my_tasks'))

        unsafe_resp = self.client.post(
            url,
            {'status': Task.STATUS_COMPLETED, 'next': 'https://evil.example/phish'},
        )
        self.assertRedirects(unsafe_resp, reverse('list_task', args=[self.project.id]))

    def test_non_owner_cannot_modify_or_view_tasks(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse('list_task', args=[self.project.id])).status_code, 404)
        self.assertEqual(self.client.post(reverse('update_task_status', args=[self.task.id]), {'status': Task.STATUS_COMPLETED}).status_code, 404)
        self.assertEqual(self.client.post(reverse('update_task_priority', args=[self.task.id]), {'priority': Task.PRIORITY_HIGH}).status_code, 404)
        self.assertEqual(self.client.post(reverse('task_delete', args=[self.task.id])).status_code, 404)
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, Task.STATUS_PENDING)


class TaskSearchFilterSortTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username='searcher', password='Password123!')
        self.other = User.objects.create_user(username='other', password='Password123!')
        self.project = Project.objects.create(owner=self.owner, name='Search Project')
        self.other_project = Project.objects.create(owner=self.other, name='Secret Project')
        today = timezone.localdate()

        self.t1 = Task.objects.create(
            project=self.project,
            title='API Schema Design',
            description='Draft OpenAPI endpoints',
            status=Task.STATUS_PENDING,
            priority=Task.PRIORITY_HIGH,
            due_date=today - timedelta(days=1),
        )
        self.t2 = Task.objects.create(
            project=self.project,
            title='Database Indexing',
            description='Optimize PostgreSQL queries',
            status=Task.STATUS_IN_PROGRESS,
            priority=Task.PRIORITY_LOW,
            due_date=today + timedelta(days=2),
        )
        self.t3 = Task.objects.create(
            project=self.project,
            title='Write Docs',
            description='Add setup instructions for schema',
            status=Task.STATUS_COMPLETED,
            priority=Task.PRIORITY_MEDIUM,
            due_date=None,
        )
        self.foreign = Task.objects.create(
            project=self.other_project,
            title='Secret Schema Task',
            description='Should never leak',
            status=Task.STATUS_PENDING,
            priority=Task.PRIORITY_HIGH,
        )

    def test_search_matches_title_and_description_and_handles_whitespace(self):
        self.client.force_login(self.owner)
        url = reverse('list_task', args=[self.project.id])

        resp = self.client.get(url, {'q': 'schema'})
        titles = [t.title for t in resp.context['project_tasks']]
        self.assertCountEqual(titles, ['API Schema Design', 'Write Docs'])

        blank_resp = self.client.get(url, {'q': '   '})
        self.assertEqual(len(blank_resp.context['project_tasks']), 3)

    def test_combined_filters_and_invalid_due_date_handling(self):
        self.client.force_login(self.owner)
        url = reverse('list_task', args=[self.project.id])

        resp = self.client.get(
            url,
            {
                'status': Task.STATUS_IN_PROGRESS,
                'priority': Task.PRIORITY_LOW,
                'deadline': 'upcoming',
            },
        )
        self.assertEqual([t.id for t in resp.context['project_tasks']], [self.t2.id])

        bad_date_resp = self.client.get(url, {'due_date': 'not-a-date'})
        self.assertEqual(bad_date_resp.status_code, 200)
        self.assertEqual(len(bad_date_resp.context['project_tasks']), 3)

    def test_sorting_options_and_safe_fallback(self):
        self.client.force_login(self.owner)
        url = reverse('list_task', args=[self.project.id])

        prio_resp = self.client.get(url, {'sort': 'priority_high'})
        self.assertEqual(
            [t.id for t in prio_resp.context['project_tasks']],
            [self.t1.id, self.t3.id, self.t2.id],
        )

        due_asc_resp = self.client.get(url, {'sort': 'due_asc'})
        self.assertEqual(
            [t.id for t in due_asc_resp.context['project_tasks']],
            [self.t1.id, self.t2.id, self.t3.id],
        )

        invalid_sort_resp = self.client.get(url, {'sort': 'owner__password'})
        self.assertEqual(invalid_sort_resp.status_code, 200)
        self.assertEqual(invalid_sort_resp.context['filters']['sort'], 'newest')

    def test_my_tasks_isolates_user_tasks(self):
        self.client.force_login(self.owner)
        resp = self.client.get(reverse('my_tasks'), {'q': 'schema'})
        titles = [t.title for t in resp.context['project_tasks']]
        self.assertCountEqual(titles, ['API Schema Design', 'Write Docs'])
        self.assertNotIn('Secret Schema Task', titles)
