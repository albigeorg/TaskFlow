from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse

from .models import UserProfile

User = get_user_model()


class AccountsAuthTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='alice',
            email='alice@example.com',
            password='StrongPassword123!',
        )

    def test_register_creates_user_and_profile_and_logs_in(self):
        response = self.client.post(
            reverse('accounts:register'),
            {
                'username': 'bob',
                'first_name': 'Bob',
                'last_name': 'Builder',
                'email': 'bob@example.com',
                'password1': 'AnotherStrongPass123!',
                'password2': 'AnotherStrongPass123!',
            },
        )
        self.assertRedirects(response, reverse('dashboard'))
        bob = User.objects.get(username='bob')
        self.assertTrue(UserProfile.objects.filter(user=bob).exists())
        self.assertEqual(int(self.client.session['_auth_user_id']), bob.id)

    def test_register_rejects_duplicate_email(self):
        response = self.client.post(
            reverse('accounts:register'),
            {
                'username': 'alice2',
                'email': 'ALICE@example.com',
                'password1': 'AnotherStrongPass123!',
                'password2': 'AnotherStrongPass123!',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='alice2').exists())

    def test_login_and_post_logout(self):
        login_resp = self.client.post(
            reverse('accounts:login'),
            {'username': 'alice', 'password': 'StrongPassword123!'},
        )
        self.assertRedirects(login_resp, reverse('dashboard'))

        get_logout = self.client.get(reverse('accounts:logout'))
        self.assertEqual(get_logout.status_code, 405)

        post_logout = self.client.post(reverse('accounts:logout'))
        self.assertRedirects(post_logout, reverse('accounts:login'))

    def test_profile_requires_login_and_updates_data(self):
        unauth = self.client.get(reverse('accounts:profile'))
        self.assertRedirects(unauth, f"{reverse('accounts:login')}?next={reverse('accounts:profile')}")

        self.client.force_login(self.user)
        resp = self.client.post(
            reverse('accounts:profile'),
            {
                'first_name': 'Alice',
                'last_name': 'Smith',
                'email': 'alice.smith@example.com',
                'job_title': 'Engineering Manager',
                'phone': '+1-555-0100',
                'bio': 'Leads platform delivery.',
            },
        )
        self.assertRedirects(resp, reverse('accounts:profile'))
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, 'alice.smith@example.com')
        self.assertEqual(self.user.profile.job_title, 'Engineering Manager')

    def test_password_change_and_reset_flow(self):
        self.client.force_login(self.user)
        resp = self.client.post(
            reverse('accounts:password_change'),
            {
                'old_password': 'StrongPassword123!',
                'new_password1': 'BrandNewPass456!',
                'new_password2': 'BrandNewPass456!',
            },
        )
        self.assertRedirects(resp, reverse('accounts:profile'))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('BrandNewPass456!'))

        self.client.logout()
        reset_resp = self.client.post(
            reverse('accounts:password_reset'),
            {'email': 'alice@example.com'},
        )
        self.assertRedirects(reset_resp, reverse('accounts:password_reset_done'))
        self.assertEqual(len(mail.outbox), 1)
