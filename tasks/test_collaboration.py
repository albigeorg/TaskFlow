"""Phases 6, 7, 8, 10, 12: Assignment, collaboration, attachments, notifications, reports, and Celery tests."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from organizations.models import Membership, Organization, Team, TeamMember
from projects.models import Project, ProjectMember
from tasks.celery_tasks import send_due_soon_reminders
from tasks.models import Notification, Task, TaskActivity, TaskAttachment, TaskComment

User = get_user_model()


class TaskAssignmentCollaborationAndSecurityTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username='col_admin', email='admin@a.com', password='Password123!')
        self.emp = User.objects.create_user(username='col_emp', email='emp@a.com', password='Password123!')
        self.outsider = User.objects.create_user(username='col_out', email='out@b.com', password='Password123!')

        self.org_a = Organization.objects.create(name='Collab Org', created_by=self.admin)
        self.org_b = Organization.objects.create(name='Foreign Org', created_by=self.outsider)

        self.mb_admin = Membership.objects.create(user=self.admin, organization=self.org_a, role=Membership.ROLE_ADMIN)
        self.mb_emp = Membership.objects.create(user=self.emp, organization=self.org_a, role=Membership.ROLE_EMPLOYEE)
        self.mb_out = Membership.objects.create(user=self.outsider, organization=self.org_b, role=Membership.ROLE_ADMIN)

        self.team = Team.objects.create(organization=self.org_a, name='Core Team', team_lead=self.mb_admin)
        TeamMember.objects.create(team=self.team, membership=self.mb_emp)

        self.project = Project.objects.create(
            owner=self.admin,
            organization=self.org_a,
            team=self.team,
            name='Collab Project',
        )
        ProjectMember.objects.create(project=self.project, membership=self.mb_emp, role=ProjectMember.ROLE_CONTRIBUTOR)

        self.task = Task.objects.create(
            project=self.project,
            title='=Formula Title',
            description='Implement feature',
            created_by=self.admin,
            due_date=timezone.localdate() + timedelta(days=1),
        )

    def test_assign_task_creates_activity_and_notification_and_blocks_cross_org(self):
        self.client.force_login(self.admin)
        url = reverse('assign_task', args=[self.task.id])
        self.client.post(url, {'assigned_to': self.mb_emp.id})
        self.task.refresh_from_db()
        self.assertEqual(self.task.assigned_to_id, self.mb_emp.id)
        self.assertTrue(TaskActivity.objects.filter(task=self.task, action=TaskActivity.ACTION_ASSIGNED).exists())
        self.assertTrue(Notification.objects.filter(recipient=self.emp, verb='task_assigned').exists())

        # Cross-org assignment ignored cleanly
        self.client.post(url, {'assigned_to': self.mb_out.id})
        self.task.refresh_from_db()
        self.assertEqual(self.task.assigned_to_id, self.mb_emp.id)

        # Model clean() also prevents cross-org assignment
        bad_task = Task(project=self.project, title='Bad', assigned_to=self.mb_out)
        with self.assertRaises(ValidationError):
            bad_task.clean()

    def test_assigned_employee_can_update_status_comment_and_not_delete(self):
        self.task.assigned_to = self.mb_emp
        self.task.save()
        self.client.force_login(self.emp)

        # Employee updates status
        self.client.post(reverse('update_task_status', args=[self.task.id]), {'status': Task.STATUS_IN_PROGRESS})
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, Task.STATUS_IN_PROGRESS)
        self.assertTrue(Notification.objects.filter(recipient=self.admin, verb='status_changed').exists())

        # Employee posts comment
        self.client.post(reverse('add_task_comment', args=[self.task.id]), {'body': 'Working on this now.'})
        comment = TaskComment.objects.get(task=self.task)
        self.assertEqual(comment.author_id, self.emp.id)

        # Employee cannot delete the task
        del_resp = self.client.post(reverse('task_delete', args=[self.task.id]))
        self.assertEqual(del_resp.status_code, 403)
        self.assertTrue(Task.objects.filter(pk=self.task.id).exists())

    def test_attachment_security_rejects_dangerous_extensions_and_allows_safe_files(self):
        self.task.assigned_to = self.mb_emp
        self.task.save()
        self.client.force_login(self.emp)
        upload_url = reverse('upload_task_attachment', args=[self.task.id])

        # Dangerous executable/HTML rejected
        bad_file = SimpleUploadedFile('payload.exe', b'MZ...', content_type='application/octet-stream')
        self.client.post(upload_url, {'file': bad_file})
        self.assertEqual(TaskAttachment.objects.filter(task=self.task).count(), 0)

        html_file = SimpleUploadedFile('xss.html', b'<script>alert(1)</script>', content_type='text/html')
        self.client.post(upload_url, {'file': html_file})
        self.assertEqual(TaskAttachment.objects.filter(task=self.task).count(), 0)

        # Valid txt upload accepted
        good_file = SimpleUploadedFile('notes.txt', b'Release checklist', content_type='text/plain')
        self.client.post(upload_url, {'file': good_file})
        self.assertEqual(TaskAttachment.objects.filter(task=self.task).count(), 1)
        att = TaskAttachment.objects.get(task=self.task)
        att.file.delete(save=False)

    def test_notification_idor_isolation(self):
        notif = Notification.objects.create(recipient=self.emp, verb='info', message='Secret alert')
        self.client.force_login(self.outsider)
        resp = self.client.post(reverse('mark_notification_read', args=[notif.id]))
        self.assertEqual(resp.status_code, 404)
        notif.refresh_from_db()
        self.assertFalse(notif.is_read)

    def test_reports_and_csv_formula_injection_protection(self):
        self.task.assigned_to = self.mb_emp
        self.task.save()

        self.client.force_login(self.admin)
        url = reverse('organizations:reports', args=[self.org_a.slug])
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context['task_stats']['total'], 1)

        csv_resp = self.client.get(url, {'export': 'csv'})
        self.assertEqual(csv_resp.status_code, 200)
        body = csv_resp.content.decode('utf-8')
        self.assertIn("'=Formula Title", body)

        # Outsider gets 404 on org reports
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_celery_due_soon_reminders_task(self):
        self.task.assigned_to = self.mb_emp
        self.task.save()
        mail.outbox.clear()
        count = send_due_soon_reminders()
        self.assertEqual(count, 1)
        self.assertTrue(Notification.objects.filter(recipient=self.emp, verb='deadline_reminder').exists())
        self.assertEqual(len(mail.outbox), 1)
