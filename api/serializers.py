"""DRF Serializers for TaskFlow SaaS REST API."""

from django.contrib.auth import get_user_model
from rest_framework import serializers

from organizations.models import Membership, Organization, Team
from projects.models import Project
from tasks.models import Notification, Task, TaskComment

User = get_user_model()


class UserSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('id', 'username', 'email', 'first_name', 'last_name')
        read_only_fields = fields


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)

    class Meta:
        model = User
        fields = ('id', 'username', 'email', 'first_name', 'last_name', 'password')

    def validate_email(self, value):
        email = (value or '').strip().lower()
        if not email:
            raise serializers.ValidationError('Email address is required.')
        if User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError('A user with this email already exists.')
        return email

    def create(self, validated_data):
        password = validated_data.pop('password')
        user = User(**validated_data)
        user.set_password(password)
        user.save()
        return user


class OrganizationSerializer(serializers.ModelSerializer):
    member_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Organization
        fields = ('id', 'name', 'slug', 'description', 'created_by', 'created_at', 'updated_at', 'member_count')
        read_only_fields = ('id', 'slug', 'created_by', 'created_at', 'updated_at', 'member_count')


class MembershipSerializer(serializers.ModelSerializer):
    user = UserSummarySerializer(read_only=True)
    organization_slug = serializers.CharField(source='organization.slug', read_only=True)

    class Meta:
        model = Membership
        fields = ('id', 'user', 'organization', 'organization_slug', 'role', 'status', 'joined_at')
        read_only_fields = fields


class TeamSerializer(serializers.ModelSerializer):
    organization_slug = serializers.CharField(source='organization.slug', read_only=True)
    team_lead_username = serializers.CharField(source='team_lead.user.username', read_only=True, default=None)

    class Meta:
        model = Team
        fields = (
            'id',
            'organization',
            'organization_slug',
            'name',
            'description',
            'team_lead',
            'team_lead_username',
            'created_at',
            'updated_at',
        )
        read_only_fields = ('id', 'created_at', 'updated_at')

    def validate(self, attrs):
        org = attrs.get('organization') or getattr(self.instance, 'organization', None)
        lead = attrs.get('team_lead')
        if lead and org and lead.organization_id != org.id:
            raise serializers.ValidationError({'team_lead': 'Team lead must belong to the same organization.'})
        return attrs


class ProjectSerializer(serializers.ModelSerializer):
    owner_username = serializers.CharField(source='owner.username', read_only=True)
    organization_slug = serializers.CharField(source='organization.slug', read_only=True, default=None)
    task_count = serializers.IntegerField(read_only=True)
    completed_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Project
        fields = (
            'id',
            'name',
            'description',
            'status',
            'organization',
            'organization_slug',
            'team',
            'owner',
            'owner_username',
            'start_date',
            'end_date',
            'task_count',
            'completed_count',
            'created_at',
            'updated_at',
        )
        read_only_fields = ('id', 'owner', 'created_at', 'updated_at', 'task_count', 'completed_count')

    def validate(self, attrs):
        start = attrs.get('start_date', getattr(self.instance, 'start_date', None))
        end = attrs.get('end_date', getattr(self.instance, 'end_date', None))
        if start and end and end < start:
            raise serializers.ValidationError({'end_date': 'End date cannot be earlier than start date.'})
        org = attrs.get('organization', getattr(self.instance, 'organization', None))
        team = attrs.get('team', getattr(self.instance, 'team', None))
        if team and (not org or team.organization_id != org.id):
            raise serializers.ValidationError({'team': 'Team must belong to the project organization.'})
        return attrs


class TaskSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source='project.name', read_only=True)
    assigned_to_username = serializers.CharField(source='assigned_to.user.username', read_only=True, default=None)
    is_overdue = serializers.BooleanField(read_only=True)

    class Meta:
        model = Task
        fields = (
            'id',
            'project',
            'project_name',
            'title',
            'description',
            'status',
            'priority',
            'due_date',
            'assigned_to',
            'assigned_to_username',
            'created_by',
            'is_overdue',
            'created_at',
            'updated_at',
        )
        read_only_fields = ('id', 'created_by', 'created_at', 'updated_at', 'is_overdue')

    def validate_title(self, value):
        cleaned = (value or '').strip()
        if not cleaned:
            raise serializers.ValidationError('Task title cannot be empty.')
        return cleaned

    def validate(self, attrs):
        project = attrs.get('project') or getattr(self.instance, 'project', None)
        assignee = attrs.get('assigned_to')
        if assignee:
            if not project or not project.organization_id:
                raise serializers.ValidationError({'assigned_to': 'Only organization project tasks can be assigned.'})
            if assignee.organization_id != project.organization_id:
                raise serializers.ValidationError({'assigned_to': 'Assignee must belong to the same organization.'})
        if self.instance and 'status' in attrs and attrs['status'] != self.instance.status:
            if not self.instance.can_transition_to(attrs['status']):
                raise serializers.ValidationError(
                    {'status': f'Cannot transition status from {self.instance.status} to {attrs["status"]}.'}
                )
        return attrs


class TaskCommentSerializer(serializers.ModelSerializer):
    author_username = serializers.CharField(source='author.username', read_only=True, default='unknown')

    class Meta:
        model = TaskComment
        fields = ('id', 'task', 'author', 'author_username', 'body', 'created_at', 'updated_at')
        read_only_fields = ('id', 'task', 'author', 'author_username', 'created_at', 'updated_at')

    def validate_body(self, value):
        cleaned = (value or '').strip()
        if not cleaned:
            raise serializers.ValidationError('Comment cannot be empty.')
        return cleaned


class NotificationSerializer(serializers.ModelSerializer):
    actor_username = serializers.CharField(source='actor.username', read_only=True, default=None)

    class Meta:
        model = Notification
        fields = ('id', 'verb', 'message', 'target_url', 'is_read', 'actor_username', 'created_at')
        read_only_fields = fields
