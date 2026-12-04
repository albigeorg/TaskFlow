"""Celery background tasks for organization invitations."""

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail


@shared_task(bind=True, max_retries=3, default_retry_delay=30)
def send_invitation_email_task(self, recipient_email: str, organization_name: str, role_label: str, accept_url: str, expires_str: str):
    """Send organization invitation email asynchronously via Celery (or eagerly when Redis is disabled)."""
    subject = f'Invitation to join {organization_name} on TaskFlow'
    body = (
        f'Hello,\n\n'
        f'You have been invited to join "{organization_name}" on TaskFlow as {role_label}.\n\n'
        f'Accept your invitation here:\n{accept_url}\n\n'
        f'This invitation expires on {expires_str}.\n'
    )
    send_mail(
        subject=subject,
        message=body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[recipient_email],
        fail_silently=True,
    )
