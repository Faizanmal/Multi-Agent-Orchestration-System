# Collaboration Views

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .collaboration_models import (
    ActivityLog,
    CollaborationSession,
    Comment,
    Notification,
    TeamMember,
)

# Get the custom user model
User = get_user_model()


class CollaborationViewSet(viewsets.ViewSet):
    """Real-time collaboration features."""

    permission_classes = [IsAuthenticated]  # noqa: RUF012

    @staticmethod
    def _get_member_session(request, session_id, *, owner_only=False):
        sessions = CollaborationSession.objects.filter(owner=request.user)
        if not owner_only:
            sessions = CollaborationSession.objects.filter(
                Q(owner=request.user) | Q(members__user=request.user)
            )
        return sessions.distinct().get(id=session_id)

    @action(detail=False, methods=["get"])
    def list_sessions(self, request):
        """List collaboration workspaces visible to the signed-in user."""
        sessions = (
            CollaborationSession.objects.filter(
                Q(owner=request.user) | Q(members__user=request.user), is_active=True
            )
            .annotate(member_count=Count("members", distinct=True))
            .distinct()
            .order_by("-last_activity")
        )
        return Response(
            {
                "sessions": [
                    {
                        "session_id": str(session.id),
                        "name": session.name,
                        "description": session.description,
                        "is_public": session.is_public,
                        "owner_id": session.owner_id,
                        "is_owner": session.owner_id == request.user.id,
                        "member_count": session.member_count,
                        "created_at": session.created_at.isoformat(),
                        "last_activity": session.last_activity.isoformat(),
                    }
                    for session in sessions
                ]
            }
        )

    @action(detail=False, methods=["post"])
    def create_session(self, request):
        """Create a new collaboration session."""
        session_name = str(request.data.get("name", "Collaboration Session")).strip()
        description = request.data.get("description", "")
        is_public = request.data.get("is_public", False)
        if not session_name or len(session_name) > 200:
            return Response(
                {"error": "Workspace name must be between 1 and 200 characters."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            session = CollaborationSession.objects.create(
                name=session_name,
                description=description,
                is_public=is_public,
                owner=request.user,
            )

            # Add owner as team member
            TeamMember.objects.create(
                session=session, user=request.user, role="owner", status="online"
            )

            return Response(
                {
                    "session_id": str(session.id),
                    "name": session.name,
                    "description": session.description,
                    "is_public": session.is_public,
                    "created_at": session.created_at.isoformat(),
                }
            )

        except Exception as e:  # noqa: BLE001
            return Response(
                {"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    @action(detail=True, methods=["post"])
    def invite_member(self, request, pk=None):
        """Invite a team member to the session."""
        email = str(request.data.get("email", "")).strip()
        role = request.data.get("role", "viewer")
        permissions = request.data.get("permissions", [])

        if not email:
            return Response(
                {"error": "Email is required"}, status=status.HTTP_400_BAD_REQUEST
            )
        if role not in {"editor", "viewer", "commenter"}:
            return Response(
                {"error": "Invalid member role"}, status=status.HTTP_400_BAD_REQUEST
            )
        if not isinstance(permissions, list) or not all(
            isinstance(item, str) for item in permissions
        ):
            return Response(
                {"error": "Permissions must be a list of strings"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            session = self._get_member_session(request, pk, owner_only=True)

            # Check if user exists
            try:
                user = User.objects.get(email__iexact=email)
            except User.DoesNotExist:
                return Response(
                    {"error": "User with this email does not exist"},
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Check if already a member
            if TeamMember.objects.filter(session=session, user=user).exists():
                return Response(
                    {"error": "User is already a member of this session"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if session.members.count() >= session.max_members:
                return Response(
                    {"error": "This workspace has reached its member limit."},
                    status=status.HTTP_409_CONFLICT,
                )

            # Create team member
            team_member = TeamMember.objects.create(
                session=session,
                user=user,
                role=role,
                permissions=permissions,
                invited_by=request.user,
            )

            # Log activity
            ActivityLog.objects.create(
                session=session,
                user=request.user,
                action="member_invited",
                details={"invited_user": user.username, "role": role},
            )

            return Response(
                {
                    "member_id": str(team_member.id),
                    "user": {
                        "id": user.id,
                        "username": user.username,
                        "email": user.email,
                    },
                    "role": team_member.role,
                    "permissions": team_member.permissions,
                    "status": team_member.status,
                    "joined_at": team_member.joined_at.isoformat(),
                }
            )

        except CollaborationSession.DoesNotExist:
            return Response(
                {"error": "Session not found"}, status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:  # noqa: BLE001
            return Response(
                {"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    @action(detail=True, methods=["get"])
    def team_members(self, request, pk=None):
        """Get all team members for a session."""
        try:
            session = self._get_member_session(request, pk)
            members = TeamMember.objects.filter(session=session).select_related("user")

            members_data = []
            for member in members:
                members_data.append(
                    {
                        "id": str(member.id),
                        "user": {
                            "id": member.user.id,
                            "username": member.user.username,
                            "email": member.user.email,
                            "first_name": member.user.first_name,
                            "last_name": member.user.last_name,
                        },
                        "role": member.role,
                        "permissions": member.permissions,
                        "status": member.status,
                        "last_active": (
                            member.last_active.isoformat()
                            if member.last_active
                            else None
                        ),
                        "joined_at": member.joined_at.isoformat(),
                    }
                )

            return Response({"members": members_data})

        except CollaborationSession.DoesNotExist:
            return Response(
                {"error": "Session not found"}, status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:  # noqa: BLE001
            return Response(
                {"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    @action(detail=True, methods=["post"])
    def add_comment(self, request, pk=None):
        """Add a comment to the session."""
        content = request.data.get("content")
        node_id = request.data.get("node_id")  # Optional: for node-specific comments

        if not content:
            return Response(
                {"error": "Content is required"}, status=status.HTTP_400_BAD_REQUEST
            )

        try:
            session = self._get_member_session(request, pk)

            comment = Comment.objects.create(
                session=session,
                author=request.user,
                content=content,
                node_id=node_id,
            )

            # Log activity
            ActivityLog.objects.create(
                session=session,
                user=request.user,
                action="comment_added",
                details={"comment_id": str(comment.id), "node_id": node_id},
            )

            return Response(
                {
                    "comment_id": str(comment.id),
                    "content": comment.content,
                    "node_id": comment.node_id,
                    "author": {
                        "id": comment.author.id if comment.author else None,
                        "username": (
                            comment.author.username if comment.author else "Anonymous"
                        ),
                    },
                    "created_at": comment.created_at.isoformat(),
                    "resolved": comment.resolved,
                }
            )

        except CollaborationSession.DoesNotExist:
            return Response(
                {"error": "Session not found"}, status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:  # noqa: BLE001
            return Response(
                {"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    @action(detail=True, methods=["get"])
    def comments(self, request, pk=None):
        """Get all comments for a session."""
        node_id = request.query_params.get("node_id")

        try:
            session = self._get_member_session(request, pk)

            comments = Comment.objects.filter(session=session).select_related("author")

            if node_id:
                comments = comments.filter(node_id=node_id)

            comments_data = []
            for comment in comments.order_by("created_at"):
                comments_data.append(
                    {
                        "id": str(comment.id),
                        "content": comment.content,
                        "node_id": comment.node_id,
                        "author": {
                            "id": comment.author.id if comment.author else None,
                            "username": (
                                comment.author.username
                                if comment.author
                                else "Anonymous"
                            ),
                            "first_name": (
                                comment.author.first_name if comment.author else ""
                            ),
                            "last_name": (
                                comment.author.last_name if comment.author else ""
                            ),
                        },
                        "created_at": comment.created_at.isoformat(),
                        "resolved": comment.resolved,
                    }
                )

            return Response({"comments": comments_data})

        except CollaborationSession.DoesNotExist:
            return Response(
                {"error": "Session not found"}, status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:  # noqa: BLE001
            return Response(
                {"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    @action(detail=True, methods=["get"])
    def activity(self, request, pk=None):
        """Get activity log for a session."""
        try:
            limit = max(1, min(int(request.query_params.get("limit", 50)), 100))
        except (TypeError, ValueError):
            return Response(
                {"error": "Limit must be a number between 1 and 100."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            session = self._get_member_session(request, pk)

            activities = (
                ActivityLog.objects.filter(session=session)
                .select_related("user")
                .order_by("-timestamp")[:limit]
            )

            activities_data = []
            for activity in activities:
                activities_data.append(
                    {
                        "id": str(activity.id),
                        "action": activity.action,
                        "details": activity.details,
                        "user": {
                            "id": activity.user.id if activity.user else None,
                            "username": (
                                activity.user.username if activity.user else "System"
                            ),
                        },
                        "timestamp": activity.timestamp.isoformat(),
                    }
                )

            return Response({"activities": activities_data})

        except CollaborationSession.DoesNotExist:
            return Response(
                {"error": "Session not found"}, status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:  # noqa: BLE001
            return Response(
                {"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    @action(detail=True, methods=["post"])
    def update_presence(self, request, pk=None):
        """Update user presence in the session."""
        cursor_position = request.data.get("cursor_position")

        try:
            session = self._get_member_session(request, pk)

            team_member = TeamMember.objects.filter(
                session=session, user=request.user
            ).first()

            if not team_member:
                return Response(
                    {"error": "Team membership required"},
                    status=status.HTTP_403_FORBIDDEN,
                )

            presence_status = request.data.get("status", "online")
            if presence_status not in {
                choice for choice, _label in TeamMember.STATUS_CHOICES
            }:
                return Response(
                    {"error": "Invalid presence status"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            team_member.status = presence_status
            team_member.last_active = timezone.now()
            team_member.cursor_position = cursor_position or {}
            team_member.save(update_fields=["status", "last_active", "cursor_position"])

            return Response({"status": "Presence updated"})

        except CollaborationSession.DoesNotExist:
            return Response(
                {"error": "Session not found"}, status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:  # noqa: BLE001
            return Response(
                {"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class NotificationViewSet(viewsets.ViewSet):
    """Notification management for collaboration."""

    permission_classes = [IsAuthenticated]  # noqa: RUF012

    @action(detail=False, methods=["get"])
    def list_notifications(self, request):
        """Get notifications for the current user."""
        notifications = Notification.objects.filter(
            recipient=request.user, created_at__gte=timezone.now() - timedelta(days=30)
        ).order_by("-created_at")[:50]

        notifications_data = []
        for notification in notifications:
            notifications_data.append(
                {
                    "id": str(notification.id),
                    "type": notification.notification_type,
                    "title": notification.title,
                    "message": notification.message,
                    "read": notification.read,
                    "data": notification.data,
                    "created_at": notification.created_at.isoformat(),
                }
            )

        return Response({"notifications": notifications_data})

    @action(detail=True, methods=["post"])
    def mark_read(self, request, pk=None):
        """Mark a notification as read."""
        try:
            notification = Notification.objects.get(id=pk, recipient=request.user)
            notification.read = True
            notification.save()

            return Response({"status": "Notification marked as read"})

        except Notification.DoesNotExist:
            return Response(
                {"error": "Notification not found"}, status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:  # noqa: BLE001
            return Response(
                {"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
