"""DRF ViewSets and API endpoints for TaskFlow v1."""

from django.db import transaction
from django.db.models import Count, Q
from rest_framework import generics, status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from organizations.models import Membership, Organization, Team
from projects.models import Project, ProjectMember
from projects.services import (
    can_create_org_project,
    can_manage_project_tasks,
    get_membership_for_project,
)
from tasks.models import Notification, Task, TaskActivity
from tasks.services import notify_user, record_task_activity
from .permissions import IsOrganizationMember, IsProjectAuthorized, IsTaskAuthorized
from .serializers import (
    NotificationSerializer,
    OrganizationSerializer,
    ProjectSerializer,
    RegisterSerializer,
    TaskCommentSerializer,
    TaskSerializer,
    TeamSerializer,
    UserSummarySerializer,
)


@api_view(['GET'])
@permission_classes([AllowAny])
def api_root(request):
    """Discovery endpoint listing TaskFlow REST API v1 resources."""
    return Response(
        {
            'name': 'TaskFlow REST API',
            'version': 'v1',
            'endpoints': {
                'register': '/api/v1/auth/register/',
                'token': '/api/v1/auth/token/',
                'token_refresh': '/api/v1/auth/token/refresh/',
                'me': '/api/v1/auth/me/',
                'organizations': '/api/v1/organizations/',
                'teams': '/api/v1/teams/',
                'projects': '/api/v1/projects/',
                'tasks': '/api/v1/tasks/',
                'notifications': '/api/v1/notifications/',
            },
        }
    )


class RegisterAPIView(generics.CreateAPIView):
    """Public endpoint to register a new TaskFlow account."""

    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]


class MeAPIView(generics.RetrieveAPIView):
    """Return authenticated user profile and organization memberships."""

    permission_classes = [IsAuthenticated]
    serializer_class = UserSummarySerializer

    def retrieve(self, request, *args, **kwargs):
        memberships = Membership.objects.filter(
            user=request.user, status=Membership.STATUS_ACTIVE
        ).select_related('organization')
        data = UserSummarySerializer(request.user).data
        data['organizations'] = [
            {
                'id': m.organization_id,
                'name': m.organization.name,
                'slug': m.organization.slug,
                'role': m.role,
            }
            for m in memberships
        ]
        return Response(data)


class OrganizationViewSet(viewsets.ModelViewSet):
    """Multi-tenant Organization CRUD strictly filtered to user's active memberships."""

    serializer_class = OrganizationSerializer
    permission_classes = [IsAuthenticated, IsOrganizationMember]

    def get_queryset(self):
        return (
            Organization.objects.filter(
                memberships__user=self.request.user,
                memberships__status=Membership.STATUS_ACTIVE,
            )
            .annotate(
                member_count=Count(
                    'memberships',
                    filter=Q(memberships__status=Membership.STATUS_ACTIVE),
                    distinct=True,
                )
            )
            .distinct()
            .order_by('name')
        )

    def perform_create(self, serializer):
        with transaction.atomic():
            org = serializer.save(created_by=self.request.user)
            Membership.objects.create(
                user=self.request.user,
                organization=org,
                role=Membership.ROLE_ADMIN,
                status=Membership.STATUS_ACTIVE,
            )


class TeamViewSet(viewsets.ModelViewSet):
    """Team CRUD strictly scoped to organizations the user belongs to."""

    serializer_class = TeamSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = Team.objects.filter(
            organization__memberships__user=self.request.user,
            organization__memberships__status=Membership.STATUS_ACTIVE,
        ).select_related('organization', 'team_lead__user').distinct()
        org_slug = (self.request.query_params.get('org') or '').strip()
        if org_slug:
            qs = qs.filter(organization__slug=org_slug)
        return qs.order_by('name')

    def perform_create(self, serializer):
        org = serializer.validated_data['organization']
        membership = Membership.objects.filter(
            organization=org,
            user=self.request.user,
            status=Membership.STATUS_ACTIVE,
        ).first()
        if not membership or membership.role not in {Membership.ROLE_ADMIN, Membership.ROLE_TEAM_LEAD}:
            raise PermissionDenied('Only Company Admins and Team Leads can create teams.')
        serializer.save(created_by=self.request.user)

    def perform_update(self, serializer):
        team = self.get_object()
        membership = Membership.objects.filter(
            organization=team.organization,
            user=self.request.user,
            status=Membership.STATUS_ACTIVE,
        ).first()
        if not membership or (not membership.is_admin and team.team_lead_id != membership.id):
            raise PermissionDenied('You do not have permission to edit this team.')
        serializer.save()

    def perform_destroy(self, instance):
        membership = Membership.objects.filter(
            organization=instance.organization,
            user=self.request.user,
            status=Membership.STATUS_ACTIVE,
        ).first()
        if not membership or not membership.is_admin:
            raise PermissionDenied('Only Company Admins can delete teams.')
        instance.delete()


class ProjectViewSet(viewsets.ModelViewSet):
    """Role-scoped multi-tenant Project CRUD with optional `?org=<slug>` filtering."""

    serializer_class = ProjectSerializer
    permission_classes = [IsAuthenticated, IsProjectAuthorized]

    def get_queryset(self):
        user = self.request.user
        active_memberships = Membership.objects.filter(
            user=user, status=Membership.STATUS_ACTIVE
        )
        admin_org_ids = active_memberships.filter(role=Membership.ROLE_ADMIN).values_list(
            'organization_id', flat=True
        )
        qs = Project.objects.filter(
            Q(owner=user, organization__isnull=True)
            | Q(organization_id__in=admin_org_ids)
            | Q(
                organization__memberships__user=user,
                organization__memberships__status=Membership.STATUS_ACTIVE,
            )
            & (
                Q(owner=user)
                | Q(team__team_lead__user=user)
                | Q(project_members__membership__user=user)
                | Q(tasks__assigned_to__user=user)
            )
        ).select_related('owner', 'organization', 'team').annotate(
            task_count=Count('tasks', distinct=True),
            completed_count=Count('tasks', filter=Q(tasks__status=Task.STATUS_COMPLETED), distinct=True),
        ).distinct()

        org_slug = (self.request.query_params.get('org') or '').strip()
        if org_slug:
            qs = qs.filter(organization__slug=org_slug)
        return qs.order_by('-updated_at')

    def perform_create(self, serializer):
        org = serializer.validated_data.get('organization')
        if org is not None:
            membership = Membership.objects.filter(
                organization=org,
                user=self.request.user,
                status=Membership.STATUS_ACTIVE,
            ).first()
            if not can_create_org_project(membership):
                raise PermissionDenied('Only Company Admins and Team Leads can create organization projects.')
            with transaction.atomic():
                project = serializer.save(owner=self.request.user)
                ProjectMember.objects.get_or_create(
                    project=project,
                    membership=membership,
                    defaults={'role': ProjectMember.ROLE_MANAGER},
                )
        else:
            serializer.save(owner=self.request.user)


class TaskViewSet(viewsets.ModelViewSet):
    """Multi-tenant Task CRUD plus status transition, assignment, and comment endpoints."""

    serializer_class = TaskSerializer
    permission_classes = [IsAuthenticated, IsTaskAuthorized]

    def get_queryset(self):
        user = self.request.user
        admin_org_ids = Membership.objects.filter(
            user=user, status=Membership.STATUS_ACTIVE, role=Membership.ROLE_ADMIN
        ).values_list('organization_id', flat=True)
        qs = Task.objects.filter(
            Q(project__owner=user, project__organization__isnull=True)
            | Q(project__organization_id__in=admin_org_ids)
            | (
                Q(
                    project__organization__memberships__user=user,
                    project__organization__memberships__status=Membership.STATUS_ACTIVE,
                )
                & (
                    Q(project__owner=user)
                    | Q(project__team__team_lead__user=user)
                    | Q(project__project_members__membership__user=user)
                    | Q(assigned_to__user=user)
                )
            )
        ).select_related('project', 'project__organization', 'assigned_to__user', 'created_by').distinct()

        project_id = (self.request.query_params.get('project') or '').strip()
        if project_id.isdigit():
            qs = qs.filter(project_id=int(project_id))
        status_val = (self.request.query_params.get('status') or '').strip()
        if status_val:
            qs = qs.filter(status=status_val)
        search = (self.request.query_params.get('q') or '').strip()
        if search:
            qs = qs.filter(Q(title__icontains=search) | Q(description__icontains=search))
        return qs.order_by('-created_at')

    def perform_create(self, serializer):
        project = serializer.validated_data['project']
        membership = get_membership_for_project(self.request.user, project)
        if not can_manage_project_tasks(self.request.user, project, membership):
            raise PermissionDenied('You do not have permission to create tasks in this project.')
        task = serializer.save(created_by=self.request.user)
        record_task_activity(
            task,
            self.request.user,
            TaskActivity.ACTION_CREATED,
            f'Created task "{task.title}" via API.',
        )
        if task.assigned_to_id:
            notify_user(
                task.assigned_to.user,
                'task_assigned',
                f'{self.request.user.username} assigned you to "{task.title}".',
                organization=project.organization,
                actor=self.request.user,
            )

    @action(detail=True, methods=['post'], url_path='status')
    def update_status(self, request, pk=None):
        task = self.get_object()
        new_status = (request.data.get('status') or '').strip()
        valid = dict(Task.STATUS_CHOICES)
        if new_status not in valid:
            return Response({'detail': 'Invalid task status.'}, status=status.HTTP_400_BAD_REQUEST)
        if new_status != task.status and not task.can_transition_to(new_status):
            return Response(
                {'detail': f'Cannot transition from {task.status} to {new_status}.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        old_label = task.get_status_display()
        task.status = new_status
        task.save(update_fields=['status', 'updated_at'])
        record_task_activity(
            task,
            request.user,
            TaskActivity.ACTION_STATUS_CHANGED,
            f'Status changed from {old_label} to {task.get_status_display()} via API.',
            old_value=old_label,
            new_value=task.get_status_display(),
        )
        return Response(TaskSerializer(task).data)

    @action(detail=True, methods=['get', 'post'], url_path='comments')
    def comments(self, request, pk=None):
        task = self.get_object()
        if request.method == 'GET':
            qs = task.comments.filter(is_deleted=False).select_related('author')
            return Response(TaskCommentSerializer(qs, many=True).data)
        serializer = TaskCommentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        comment = serializer.save(task=task, author=request.user)
        record_task_activity(
            task,
            request.user,
            TaskActivity.ACTION_COMMENTED,
            f'Commented on "{task.title}" via API.',
        )
        return Response(TaskCommentSerializer(comment).data, status=status.HTTP_201_CREATED)


class NotificationViewSet(viewsets.ReadOnlyModelViewSet):
    """Recipient-scoped notifications API."""

    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Notification.objects.filter(recipient=self.request.user).select_related('actor')

    @action(detail=True, methods=['post'], url_path='read')
    def mark_read(self, request, pk=None):
        notification = self.get_object()
        notification.is_read = True
        notification.save(update_fields=['is_read'])
        return Response(NotificationSerializer(notification).data)

    @action(detail=False, methods=['post'], url_path='read-all')
    def mark_all_read(self, request):
        updated = self.get_queryset().filter(is_read=False).update(is_read=True)
        return Response({'marked_read': updated})
