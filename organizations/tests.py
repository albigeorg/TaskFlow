from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Membership, Organization, OrganizationInvitation
from .services import (
    accept_organization_invitation,
    create_organization_with_admin,
    is_last_active_admin,
)
from .forms import OrganizationForm

User = get_user_model()


class OrganizationModelTests(TestCase):
    def setUp(self):
        self.admin_user = User.objects.create_user(
            username='alice', email='alice@acme.com', password='Password123!'
        )

    def test_slug_auto_generated_and_collision_handled(self):
        org1 = Organization.objects.create(name='Acme Corp', created_by=self.admin_user)
        self.assertEqual(org1.slug, 'acme-corp')
        org2 = Organization.objects.create(name='Acme Corp', created_by=self.admin_user)
        self.assertEqual(org2.slug, 'acme-corp-1')

    def test_create_organization_with_admin_assigns_role(self):
        form = OrganizationForm({'name': 'TechOrg', 'slug': '', 'description': ''})
        self.assertTrue(form.is_valid(), form.errors)
        org = create_organization_with_admin(self.admin_user, form)
        self.assertTrue(Organization.objects.filter(name='TechOrg').exists())
        membership = Membership.objects.get(user=self.admin_user, organization=org)
        self.assertEqual(membership.role, Membership.ROLE_ADMIN)
        self.assertEqual(membership.status, Membership.STATUS_ACTIVE)

    def test_is_last_active_admin_protection(self):
        form = OrganizationForm({'name': 'SoloOrg', 'slug': '', 'description': ''})
        self.assertTrue(form.is_valid())
        org = create_organization_with_admin(self.admin_user, form)
        membership = Membership.objects.get(user=self.admin_user, organization=org)
        self.assertTrue(is_last_active_admin(org, membership))

        second = User.objects.create_user(username='bob', email='bob@acme.com', password='Password123!')
        Membership.objects.create(user=second, organization=org, role=Membership.ROLE_ADMIN, status=Membership.STATUS_ACTIVE)
        self.assertFalse(is_last_active_admin(org, membership))


class TenantIsolationTests(TestCase):
    """Core Phase 3 requirement: Company A must NEVER access Company B's data."""

    def setUp(self):
        self.alice = User.objects.create_user(username='alice', email='alice@acme.com', password='Password123!')
        self.bob = User.objects.create_user(username='bob', email='bob@beta.com', password='Password123!')

        self.org_a = Organization.objects.create(name='Alpha Corp', created_by=self.alice)
        Membership.objects.create(user=self.alice, organization=self.org_a, role=Membership.ROLE_ADMIN, status=Membership.STATUS_ACTIVE)

        self.org_b = Organization.objects.create(name='Beta Ltd', created_by=self.bob)
        Membership.objects.create(user=self.bob, organization=self.org_b, role=Membership.ROLE_ADMIN, status=Membership.STATUS_ACTIVE)

    def test_org_dashboard_returns_404_for_non_member(self):
        self.client.force_login(self.alice)
        resp = self.client.get(reverse('organizations:dashboard', kwargs={'org_slug': self.org_b.slug}))
        self.assertEqual(resp.status_code, 404)

    def test_org_settings_returns_404_for_non_member(self):
        self.client.force_login(self.alice)
        resp = self.client.post(
            reverse('organizations:settings', kwargs={'org_slug': self.org_b.slug}),
            {'name': 'Hacked', 'description': ''},
        )
        self.assertEqual(resp.status_code, 404)
        self.org_b.refresh_from_db()
        self.assertEqual(self.org_b.name, 'Beta Ltd')

    def test_member_list_returns_404_for_non_member(self):
        self.client.force_login(self.alice)
        resp = self.client.get(reverse('organizations:member_list', kwargs={'org_slug': self.org_b.slug}))
        self.assertEqual(resp.status_code, 404)

    def test_invite_endpoint_blocked_for_non_member(self):
        self.client.force_login(self.alice)
        resp = self.client.post(
            reverse('organizations:invite', kwargs={'org_slug': self.org_b.slug}),
            {'email': 'spy@evil.com', 'role': Membership.ROLE_EMPLOYEE},
        )
        self.assertEqual(resp.status_code, 404)
        self.assertFalse(OrganizationInvitation.objects.filter(organization=self.org_b).exists())

    def test_non_admin_cannot_access_settings(self):
        charlie = User.objects.create_user(username='charlie', email='charlie@acme.com', password='Password123!')
        Membership.objects.create(user=charlie, organization=self.org_a, role=Membership.ROLE_EMPLOYEE, status=Membership.STATUS_ACTIVE)
        self.client.force_login(charlie)
        resp = self.client.post(
            reverse('organizations:settings', kwargs={'org_slug': self.org_a.slug}),
            {'name': 'Hijacked', 'description': ''},
        )
        self.assertEqual(resp.status_code, 403)
        self.org_a.refresh_from_db()
        self.assertEqual(self.org_a.name, 'Alpha Corp')

    def test_unauthenticated_redirected_to_login(self):
        resp = self.client.get(reverse('organizations:dashboard', kwargs={'org_slug': self.org_a.slug}))
        self.assertRedirects(resp, f"{reverse('accounts:login')}?next={reverse('organizations:dashboard', kwargs={'org_slug': self.org_a.slug})}")


class LastAdminProtectionTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user(username='alice', email='alice@acme.com', password='Password123!')
        self.bob = User.objects.create_user(username='bob', email='bob@acme.com', password='Password123!')
        self.org = Organization.objects.create(name='Solo Org', created_by=self.alice)
        self.admin_ms = Membership.objects.create(user=self.alice, organization=self.org, role=Membership.ROLE_ADMIN, status=Membership.STATUS_ACTIVE)
        self.emp_ms = Membership.objects.create(user=self.bob, organization=self.org, role=Membership.ROLE_EMPLOYEE, status=Membership.STATUS_ACTIVE)

    def test_cannot_demote_last_admin(self):
        self.client.force_login(self.alice)
        resp = self.client.post(
            reverse('organizations:change_member_role', kwargs={'org_slug': self.org.slug, 'member_id': self.admin_ms.id}),
            {'role': Membership.ROLE_EMPLOYEE},
        )
        self.assertRedirects(resp, reverse('organizations:member_list', kwargs={'org_slug': self.org.slug}))
        self.admin_ms.refresh_from_db()
        self.assertEqual(self.admin_ms.role, Membership.ROLE_ADMIN)

    def test_cannot_remove_last_admin(self):
        self.client.force_login(self.alice)
        resp = self.client.post(
            reverse('organizations:remove_member', kwargs={'org_slug': self.org.slug, 'member_id': self.admin_ms.id}),
        )
        self.assertRedirects(resp, reverse('organizations:member_list', kwargs={'org_slug': self.org.slug}))
        self.assertTrue(Membership.objects.filter(id=self.admin_ms.id).exists())

    def test_role_change_works_when_second_admin_exists(self):
        second_admin = User.objects.create_user(username='carol', email='carol@acme.com', password='Password123!')
        Membership.objects.create(user=second_admin, organization=self.org, role=Membership.ROLE_ADMIN, status=Membership.STATUS_ACTIVE)
        self.client.force_login(self.alice)
        resp = self.client.post(
            reverse('organizations:change_member_role', kwargs={'org_slug': self.org.slug, 'member_id': self.admin_ms.id}),
            {'role': Membership.ROLE_TEAM_LEAD},
        )
        self.assertRedirects(resp, reverse('organizations:member_list', kwargs={'org_slug': self.org.slug}))
        self.admin_ms.refresh_from_db()
        self.assertEqual(self.admin_ms.role, Membership.ROLE_TEAM_LEAD)


class InvitationFlowTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user(username='alice', email='alice@acme.com', password='Password123!')
        self.bob = User.objects.create_user(username='bob', email='bob@acme.com', password='Password123!')
        self.org = Organization.objects.create(name='Invite Test Org', created_by=self.alice)
        Membership.objects.create(user=self.alice, organization=self.org, role=Membership.ROLE_ADMIN, status=Membership.STATUS_ACTIVE)

    def test_accept_invitation_creates_active_membership(self):
        invite = OrganizationInvitation.objects.create(
            organization=self.org, email='bob@acme.com',
            role=Membership.ROLE_EMPLOYEE, invited_by=self.alice
        )
        membership = accept_organization_invitation(self.bob, invite)
        self.assertEqual(membership.status, Membership.STATUS_ACTIVE)
        self.assertEqual(membership.role, Membership.ROLE_EMPLOYEE)
        invite.refresh_from_db()
        self.assertEqual(invite.status, OrganizationInvitation.STATUS_ACCEPTED)

    def test_expired_invitation_raises_permission_denied(self):
        from django.core.exceptions import PermissionDenied
        invite = OrganizationInvitation.objects.create(
            organization=self.org, email='bob@acme.com',
            role=Membership.ROLE_EMPLOYEE, invited_by=self.alice,
            expires_at=timezone.now() - timedelta(hours=1),
        )
        with self.assertRaises(PermissionDenied):
            accept_organization_invitation(self.bob, invite)

    def test_wrong_email_invitation_raises_permission_denied(self):
        from django.core.exceptions import PermissionDenied
        charlie = User.objects.create_user(username='charlie', email='charlie@other.com', password='Password123!')
        invite = OrganizationInvitation.objects.create(
            organization=self.org, email='bob@acme.com',
            role=Membership.ROLE_EMPLOYEE, invited_by=self.alice,
        )
        with self.assertRaises(PermissionDenied):
            accept_organization_invitation(charlie, invite)

    def test_duplicate_pending_invite_blocked_by_form_validation(self):
        OrganizationInvitation.objects.create(
            organization=self.org, email='bob@acme.com',
            role=Membership.ROLE_EMPLOYEE, invited_by=self.alice,
        )
        self.client.force_login(self.alice)
        resp = self.client.post(
            reverse('organizations:invite', kwargs={'org_slug': self.org.slug}),
            {'email': 'bob@acme.com', 'role': Membership.ROLE_EMPLOYEE},
        )
        self.assertRedirects(resp, reverse('organizations:member_list', kwargs={'org_slug': self.org.slug}))
        self.assertEqual(OrganizationInvitation.objects.filter(organization=self.org, email='bob@acme.com').count(), 1)
