"""Phase 4: Team management tests."""

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.test import Client, TestCase
from django.urls import reverse

from organizations.forms import OrganizationForm
from organizations.models import Membership, Team, TeamMember
from organizations.services import create_organization_with_admin

User = get_user_model()


def _make_user(username, email=None):
    return User.objects.create_user(
        username=username,
        password='TestPass!1',
        email=email or f'{username}@example.com',
    )


def _make_org(user, name='Acme Corp'):
    """Create an organization with admin membership for user."""
    form = OrganizationForm(data={'name': name, 'description': ''})
    form.is_valid()
    return create_organization_with_admin(user, form)


def _get_membership(user, org):
    return Membership.objects.get(user=user, organization=org)


class TeamModelTests(TestCase):
    def setUp(self):
        self.admin_user = _make_user('admin_t')
        self.org = _make_org(self.admin_user, 'Model Org')
        self.admin_mb = _get_membership(self.admin_user, self.org)

    def test_team_str(self):
        team = Team.objects.create(organization=self.org, name='Dev Team')
        self.assertIn('Dev Team', str(team))
        self.assertIn('Model Org', str(team))

    def test_team_unique_name_per_org(self):
        Team.objects.create(organization=self.org, name='Dev Team')
        with self.assertRaises(IntegrityError):
            Team.objects.create(organization=self.org, name='Dev Team')

    def test_same_team_name_different_org(self):
        """Two different orgs can have a team with the same name."""
        admin2 = _make_user('admin2_t')
        org2 = _make_org(admin2, 'Other Corp')
        Team.objects.create(organization=self.org, name='Dev Team')
        Team.objects.create(organization=org2, name='Dev Team')

    def test_team_member_unique_constraint(self):
        team = Team.objects.create(organization=self.org, name='Dev Team')
        TeamMember.objects.create(team=team, membership=self.admin_mb)
        with self.assertRaises(IntegrityError):
            TeamMember.objects.create(team=team, membership=self.admin_mb)

    def test_team_member_cross_org_validation(self):
        """TeamMember.clean() must reject cross-org assignments."""
        admin2 = _make_user('admin3_t')
        org2 = _make_org(admin2, 'Other Corp 2')
        mb2 = _get_membership(admin2, org2)
        team = Team.objects.create(organization=self.org, name='Dev Team')
        tm = TeamMember(team=team, membership=mb2)
        with self.assertRaises(ValidationError):
            tm.clean()


class TeamCRUDTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = _make_user('admin_crud')
        self.org = _make_org(self.admin, 'CRUD Org')
        self.admin_mb = _get_membership(self.admin, self.org)
        self.client.login(username='admin_crud', password='TestPass!1')

    def test_create_team(self):
        url = reverse('organizations:create_team', kwargs={'org_slug': self.org.slug})
        resp = self.client.post(url, {'name': 'QA Team', 'description': 'Testers'})
        self.assertEqual(Team.objects.filter(organization=self.org, name='QA Team').count(), 1)
        team = Team.objects.get(name='QA Team', organization=self.org)
        self.assertRedirects(
            resp, reverse('organizations:team_detail', kwargs={'org_slug': self.org.slug, 'team_id': team.pk})
        )

    def test_create_team_duplicate_name_rejected(self):
        Team.objects.create(organization=self.org, name='Dev Team')
        url = reverse('organizations:create_team', kwargs={'org_slug': self.org.slug})
        self.client.post(url, {'name': 'Dev Team', 'description': ''})
        self.assertEqual(Team.objects.filter(organization=self.org, name='Dev Team').count(), 1)

    def test_team_list_view(self):
        Team.objects.create(organization=self.org, name='Alpha Team')
        url = reverse('organizations:team_list', kwargs={'org_slug': self.org.slug})
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Alpha Team')

    def test_edit_team(self):
        team = Team.objects.create(organization=self.org, name='Old Name')
        url = reverse('organizations:edit_team', kwargs={'org_slug': self.org.slug, 'team_id': team.pk})
        self.client.post(url, {'name': 'New Name', 'description': ''})
        team.refresh_from_db()
        self.assertEqual(team.name, 'New Name')

    def test_delete_team(self):
        team = Team.objects.create(organization=self.org, name='To Delete')
        url = reverse('organizations:delete_team', kwargs={'org_slug': self.org.slug, 'team_id': team.pk})
        self.client.post(url)
        self.assertFalse(Team.objects.filter(pk=team.pk).exists())


class TeamMemberManagementTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = _make_user('admin_tmm')
        self.lead = _make_user('lead_tmm')
        self.employee = _make_user('emp_tmm')
        self.org = _make_org(self.admin, 'Member Org')
        self.admin_mb = _get_membership(self.admin, self.org)
        self.lead_mb = Membership.objects.create(
            user=self.lead,
            organization=self.org,
            role=Membership.ROLE_TEAM_LEAD,
            status=Membership.STATUS_ACTIVE,
        )
        self.emp_mb = Membership.objects.create(
            user=self.employee,
            organization=self.org,
            role=Membership.ROLE_EMPLOYEE,
            status=Membership.STATUS_ACTIVE,
        )
        self.team = Team.objects.create(organization=self.org, name='Dev Team', team_lead=self.lead_mb)
        self.other_team = Team.objects.create(organization=self.org, name='Ops Team')
        self.client.login(username='admin_tmm', password='TestPass!1')

    def test_add_team_member(self):
        url = reverse('organizations:add_team_member', kwargs={'org_slug': self.org.slug, 'team_id': self.team.pk})
        self.client.post(url, {'membership': self.emp_mb.pk})
        self.assertTrue(TeamMember.objects.filter(team=self.team, membership=self.emp_mb).exists())

    def test_remove_team_member(self):
        tm = TeamMember.objects.create(team=self.team, membership=self.emp_mb)
        url = reverse('organizations:remove_team_member', kwargs={
            'org_slug': self.org.slug, 'team_id': self.team.pk, 'member_id': tm.pk
        })
        self.client.post(url)
        self.assertFalse(TeamMember.objects.filter(pk=tm.pk).exists())

    def test_assign_team_lead(self):
        url = reverse('organizations:assign_team_lead', kwargs={'org_slug': self.org.slug, 'team_id': self.team.pk})
        self.client.post(url, {'team_lead': self.emp_mb.pk})
        self.team.refresh_from_db()
        self.assertEqual(self.team.team_lead_id, self.emp_mb.pk)

    def test_team_lead_can_manage_own_team_only(self):
        self.client.login(username='lead_tmm', password='TestPass!1')
        own_add = reverse('organizations:add_team_member', kwargs={'org_slug': self.org.slug, 'team_id': self.team.pk})
        self.client.post(own_add, {'membership': self.emp_mb.pk})
        self.assertTrue(TeamMember.objects.filter(team=self.team, membership=self.emp_mb).exists())

        other_add = reverse('organizations:add_team_member', kwargs={'org_slug': self.org.slug, 'team_id': self.other_team.pk})
        self.client.post(other_add, {'membership': self.emp_mb.pk})
        self.assertFalse(TeamMember.objects.filter(team=self.other_team, membership=self.emp_mb).exists())

    def test_cross_tenant_add_rejected(self):
        other_admin = _make_user('other_admin_tmm')
        other_org = _make_org(other_admin, 'Other Org TMM')
        other_mb = _get_membership(other_admin, other_org)
        url = reverse('organizations:add_team_member', kwargs={'org_slug': self.org.slug, 'team_id': self.team.pk})
        self.client.post(url, {'membership': other_mb.pk})
        self.assertFalse(TeamMember.objects.filter(team=self.team, membership=other_mb).exists())

    def test_non_member_cannot_view_team(self):
        _make_user('outsider_tmm')
        self.client.login(username='outsider_tmm', password='TestPass!1')
        url = reverse('organizations:team_detail', kwargs={'org_slug': self.org.slug, 'team_id': self.team.pk})
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 404)

    def test_employee_cannot_create_team_or_delete_team(self):
        self.client.login(username='emp_tmm', password='TestPass!1')
        url = reverse('organizations:create_team', kwargs={'org_slug': self.org.slug})
        resp = self.client.post(url, {'name': 'Rogue Team', 'description': ''})
        self.assertEqual(resp.status_code, 403)
        self.assertFalse(Team.objects.filter(name='Rogue Team').exists())

        del_url = reverse('organizations:delete_team', kwargs={'org_slug': self.org.slug, 'team_id': self.team.pk})
        del_resp = self.client.post(del_url)
        self.assertEqual(del_resp.status_code, 403)
        self.assertTrue(Team.objects.filter(pk=self.team.pk).exists())
