import json
import logging
from datetime import UTC, datetime
from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer

from .models import Agent, Message, MessageType, Session

logger = logging.getLogger(__name__)


class AgentPresenceTracker:
    """Track online agents and their status"""

    def __init__(self):
        self.online_agents = (
            {}
        )  # {agent_id: {'channel_name': ..., 'status': ..., 'last_seen': ...}}

    def agent_online(self, agent_id, channel_name):
        """Mark agent as online"""
        self.online_agents[agent_id] = {
            "channel_name": channel_name,
            "status": "available",
            "last_seen": datetime.now(UTC).isoformat(),
        }

    def agent_offline(self, agent_id):
        """Mark agent as offline"""
        if agent_id in self.online_agents:
            del self.online_agents[agent_id]

    def update_status(self, agent_id, status):
        """Update agent status"""
        if agent_id in self.online_agents:
            self.online_agents[agent_id]["status"] = status
            self.online_agents[agent_id]["last_seen"] = datetime.now(UTC).isoformat()

    def get_online_agents(self):
        """Get list of online agents"""
        return list(self.online_agents.keys())

    def is_online(self, agent_id):
        """Check if agent is online"""
        return agent_id in self.online_agents


# Global presence tracker
presence_tracker = AgentPresenceTracker()


class SessionConsumer(AsyncWebsocketConsumer):
    """WebSocket consumer for session-based communication with real-time coordination"""

    async def connect(self):
        self.session_id = self.scope["url_route"]["kwargs"]["session_id"]
        self.session_group_name = None
        self.user = self.scope.get("user")
        if not self.user or not self.user.is_authenticated:
            await self.close(code=4401)
            return

        query = parse_qs(
            self.scope.get("query_string", b"").decode("utf-8", errors="ignore")
        )
        selected_workspace_id = (query.get("workspace_id") or [None])[0]
        self.workspace_id = await self.get_billing_workspace(
            self.user.pk, selected_workspace_id
        )
        if not self.workspace_id:
            await self.close(code=4403)
            return

        session = await self.get_owned_session(
            self.session_id, self.user.pk, self.workspace_id
        )
        if not session:
            await self.close(code=4404)
            return

        self.session_db_id = session["id"]
        self.session_group_name = f"session_{self.session_db_id}"

        # Join session group
        await self.channel_layer.group_add(self.session_group_name, self.channel_name)

        await self.accept()

        # Send connection confirmation
        await self.send(
            text_data=json.dumps(
                {
                    "type": "connection_established",
                    "session_id": self.session_id,
                    "message": "Connected to session",
                }
            )
        )

    async def disconnect(self, close_code):
        # Leave session group
        if self.session_group_name:
            await self.channel_layer.group_discard(
                self.session_group_name, self.channel_name
            )

    async def receive(self, text_data):
        try:
            data = json.loads(text_data)
            message_type = data.get("type", "message")

            logger.info(
                "Received WebSocket event type=%s session=%s",
                message_type,
                self.session_db_id,
            )

            if message_type == "chat_message":
                await self.handle_chat_message(data)
            elif message_type == "agent_command":
                await self.handle_agent_command(data)
            elif message_type == "stream_request":
                await self.handle_stream_request(data)
            elif message_type == "ping":
                # Respond to ping with pong
                await self.send(text_data=json.dumps({"type": "pong"}))
            else:
                await self.send_error("Unknown message type")

        except json.JSONDecodeError:
            await self.send_error("Invalid JSON format")
        except Exception as e:  # noqa: BLE001
            logger.error(f"WebSocket receive error: {e!s}")
            await self.send_error("The request could not be processed.")

    async def handle_chat_message(self, data):
        """Handle incoming chat message"""
        content = data.get("content", "")
        message_type = data.get("message_type", "text")

        if not isinstance(content, str):
            await self.send_error("Message content must be text.")
            return
        if len(content) > 100_000:
            await self.send_error("Message content cannot exceed 100,000 characters.")
            return
        if message_type not in MessageType.values:
            await self.send_error("Unsupported message type.")
            return

        if not content and message_type == "text":
            await self.send_error("Message content is required")
            return

        # Get session and user
        session = await self.get_session()
        user = self.user

        if not session:
            await self.send_error("Session not found")
            return

        idempotency_key = data.get("idempotency_key")
        if (
            not isinstance(idempotency_key, str)
            or not idempotency_key
            or len(idempotency_key) > 200
        ):
            await self.send_error("A unique message idempotency key is required.")
            return
        try:
            admission = await self.admit_workspace_message(
                self.workspace_id, self.user.pk, idempotency_key
            )
        except Exception as exc:  # noqa: BLE001
            from billing.usage import QuotaExceeded

            if isinstance(exc, QuotaExceeded):
                await self.send_error("Workspace usage limit reached.")
                return
            logger.error("WebSocket usage admission failed (%s)", type(exc).__name__)
            await self.send_error("Workspace usage is unavailable.")
            return
        if admission == "duplicate":
            await self.send_error(
                "This message request was already admitted; check the conversation before retrying."
            )
            return

        # Create message and get sender info
        message_info = await self.create_message_with_sender_info(
            session,
            user,
            content,
            message_type,
            data.get("metadata") if isinstance(data.get("metadata"), dict) else {},
        )
        message_id = message_info["id"]
        sender_name = message_info["sender"]
        created_at = message_info["created_at"]

        # Broadcast to session group
        await self.channel_layer.group_send(
            self.session_group_name,
            {
                "type": "chat_message",
                "message": {
                    "id": message_id,
                    "content": content,
                    "message_type": message_type,
                    "sender": sender_name,
                    "timestamp": created_at,
                },
            },
        )

        # Process with agents (async)
        try:
            from billing.context import billing_scope

            with billing_scope(self.workspace_id):
                await self.process_with_agents(
                    session, message_id, content, self.session_group_name
                )
        except Exception:
            logger.exception("WebSocket agent processing failed")
            await self.send_error("The message was saved, but agent processing failed.")

    async def handle_agent_command(self, data):
        """Handle agent-specific commands"""
        command = data.get("command")
        agent_id = data.get("agent_id")

        if command == "activate":
            await self.activate_agent(agent_id)
        elif command == "deactivate":
            await self.deactivate_agent(agent_id)
        elif command == "status":
            await self.get_agent_status(agent_id)
        else:
            await self.send_error(f"Unknown command: {command}")

    async def handle_stream_request(self, data):
        """
        Handle streaming request — sends real token-by-token output from Groq.
        Runs the synchronous Groq streaming generator in a thread-pool so the
        async WebSocket event loop is never blocked.
        """
        content = data.get("content", "") or data.get("message", "")
        model = data.get("model")

        await self.send(
            text_data=json.dumps(
                {
                    "type": "stream_start",
                    "message": "Generating response...",
                }
            )
        )

        import asyncio
        from concurrent.futures import ThreadPoolExecutor

        from django.conf import settings

        from .services.groq_service import GroqService

        if not settings.GROQ_API_KEY:
            await self.send(
                text_data=json.dumps(
                    {
                        "type": "stream_chunk",
                        "chunk": "Groq API key not configured.",
                        "full_content": "Groq API key not configured.",
                        "done": False,
                    }
                )
            )
            await self.send(
                text_data=json.dumps(
                    {"type": "stream_end", "done": True, "full_content": ""}
                )
            )
            return

        messages_payload = [
            {
                "role": "system",
                "content": (
                    "You are a helpful AI assistant in a multi-agent system. "
                    "Format responses using Markdown."
                ),
            },
            {"role": "user", "content": content},
        ]

        groq_service = GroqService()
        full_content = ""
        loop = asyncio.get_event_loop()

        # Collect streaming chunks in a background thread so we don't block the event loop
        def _run_stream():
            chunks = []
            try:
                chunks.extend(
                    list(groq_service.stream_completion(messages_payload, model=model))
                )
            except Exception as exc:  # noqa: BLE001
                chunks.append({"error": str(exc), "content": "", "done": True})
            return chunks

        try:
            with ThreadPoolExecutor(max_workers=1) as executor:
                chunks = await loop.run_in_executor(executor, _run_stream)

            for chunk in chunks:
                if chunk.get("error"):
                    await self.send(
                        text_data=json.dumps(
                            {
                                "type": "stream_chunk",
                                "chunk": f"[Error: {chunk['error']}]",
                                "full_content": full_content,
                                "done": False,
                            }
                        )
                    )
                    break

                token = chunk.get("content", "")
                if token:
                    full_content += token
                    await self.send(
                        text_data=json.dumps(
                            {
                                "type": "stream_chunk",
                                "chunk": token,
                                "full_content": full_content,
                                "done": False,
                            }
                        )
                    )

            await self.send(
                text_data=json.dumps(
                    {
                        "type": "stream_end",
                        "full_content": full_content,
                        "done": True,
                    }
                )
            )

        except Exception as e:  # noqa: BLE001
            logger.error(f"Streaming error: {e}")
            await self.send(
                text_data=json.dumps(
                    {
                        "type": "stream_end",
                        "full_content": full_content,
                        "error": str(e),
                        "done": True,
                    }
                )
            )

    # WebSocket message handlers
    async def chat_message(self, event):
        """Send chat message to WebSocket"""
        await self.send(
            text_data=json.dumps({"type": "chat_message", "message": event["message"]})
        )

    async def agent_response(self, event):
        """Send agent response to WebSocket"""
        await self.send(
            text_data=json.dumps(
                {
                    "type": "agent_response",
                    "response": event["response"],
                    "original_message_id": event.get("original_message_id"),
                    "timestamp": event.get("timestamp"),
                }
            )
        )

    async def task_completed(self, event):
        """Send task completion notification"""
        await self.send(
            text_data=json.dumps(
                {
                    "type": "task_completed",
                    "task_id": event["task_id"],
                    "agent_name": event["agent_name"],
                    "status": event["status"],
                    "result": event["result"],
                }
            )
        )

    async def stream_start(self, event):
        """Handle stream start"""
        await self.send(
            text_data=json.dumps({"type": "stream_start", "message": event["message"]})
        )

    async def stream_update(self, event):
        """Handle stream update"""
        await self.send(
            text_data=json.dumps(
                {
                    "type": "stream_chunk",
                    "chunk": event["chunk"],
                    "full_content": event["full_content"],
                    "done": False,
                }
            )
        )

    async def stream_end(self, event):
        """Handle stream end"""
        await self.send(
            text_data=json.dumps(
                {
                    "type": "stream_end",
                    "full_content": event.get("full_content", ""),
                    "done": True,
                }
            )
        )

    # Helper methods
    async def send_error(self, error_message):
        """Send error message"""
        await self.send(
            text_data=json.dumps({"type": "error", "message": error_message})
        )

    @database_sync_to_async
    def get_owned_session(self, session_id, user_id, workspace_id):
        """Resolve a UUID session only when it belongs to the authenticated user."""
        import uuid as uuid_module

        try:
            session_uuid = uuid_module.UUID(session_id)
        except (TypeError, ValueError):
            return None

        try:
            session = Session.objects.prefetch_related("agents").get(
                id=session_uuid,
                user_id=user_id,
                workspace_id=workspace_id,
                is_active=True,
            )
        except Session.DoesNotExist:
            return None

        return {
            "id": str(session.id),
            "name": session.name,
            "user_id": str(session.user_id),
            "agents_count": session.agents.count(),
            "is_active": session.is_active,
            "context": session.context,
            "session_obj": session,
        }

    @database_sync_to_async
    def get_billing_workspace(self, user_id, selected_workspace_id):
        from authentication.models import WorkspaceMembership

        memberships = WorkspaceMembership.objects.filter(
            user_id=user_id, role__in=("admin", "member")
        )
        if selected_workspace_id:
            row = (
                memberships.filter(workspace_id=selected_workspace_id)
                .values_list("workspace_id", flat=True)
                .first()
            )
            return str(row) if row else None
        rows = list(memberships.values_list("workspace_id", flat=True)[:2])
        return str(rows[0]) if len(rows) == 1 else None

    @database_sync_to_async
    def admit_workspace_message(self, workspace_id, user_id, idempotency_key):
        from billing.usage import admit_usage

        admission = admit_usage(
            workspace_id,
            "messages",
            event_key=f"websocket-message:{user_id}:{idempotency_key}",
            source="session_websocket",
        )
        return "duplicate" if admission.duplicate else "admitted"

    @database_sync_to_async
    def get_session(self):
        """Get session from database with eager loaded data"""
        try:
            session = Session.objects.prefetch_related("agents").get(
                id=self.session_db_id,
                user_id=self.user.pk,
                workspace_id=self.workspace_id,
                is_active=True,
            )
            return {
                "id": str(session.id),
                "name": session.name,
                "user_id": str(session.user_id),
                "agents_count": session.agents.count(),
                "is_active": session.is_active,
                "context": session.context,
                "session_obj": session,
            }
        except Session.DoesNotExist:
            return None

    @database_sync_to_async
    def create_message_with_sender_info(
        self, session, user, content, message_type, metadata
    ):
        """Create message in database and return serialized info"""
        session_obj = Session.objects.get(
            id=self.session_db_id, user_id=self.user.pk, is_active=True
        )

        message = Message.objects.create(
            session=session_obj,
            sender=user,
            content=content,
            message_type=message_type,
            metadata=metadata,
        )

        return {
            "id": str(message.id),
            "sender": user.username,
            "created_at": message.created_at.isoformat(),
        }

    async def process_with_agents(
        self, session_data, message_id, message_content, group_name
    ):
        """
        Process message through the full multi-agent orchestration pipeline.
        Routes through LangchainAgentCoordinator (ReAct loop) for real agent reasoning,
        then sends the response back over WebSocket.
        """
        from django.conf import settings

        from .services.groq_service import GroqService

        if not settings.GROQ_API_KEY:
            await self._async_send_fallback_response(
                message_id, group_name, "Groq API key not configured"
            )
            return {"status": "fallback", "reason": "no_api_key"}

        try:
            # ── Run the full agent coordinator in a thread (it's sync Django ORM) ──
            import asyncio
            from concurrent.futures import ThreadPoolExecutor

            def _run_coordinator():
                import uuid as uuid_module

                from .models import Message as AgentMessage
                from .models import Session
                from .services.langchain_coordinator import LangchainAgentCoordinator

                try:
                    session_uuid = uuid_module.UUID(session_data["id"])
                    session_obj = Session.objects.get(id=session_uuid)
                except Exception:  # noqa: BLE001
                    # Fallback to simple Groq call if session can't be loaded
                    return None, None

                # Get the message object
                try:
                    msg_uuid = uuid_module.UUID(message_id)
                    message_obj = AgentMessage.objects.get(id=msg_uuid)
                except Exception:  # noqa: BLE001
                    return None, None

                coordinator = LangchainAgentCoordinator(session_obj)
                result = coordinator.process_message(message_obj)
                return result, None

            loop = asyncio.get_event_loop()
            with ThreadPoolExecutor(max_workers=1) as executor:
                result, _ = await loop.run_in_executor(executor, _run_coordinator)

            if result is None:
                # Coordinator failed — fall back to direct Groq call
                raise RuntimeError("Coordinator returned None")

            # Extract final response content
            response_data = result.get("response", result)
            if isinstance(response_data, dict):
                response_content = (
                    response_data.get("content")
                    or response_data.get("message")
                    or str(response_data)
                )
            else:
                response_content = str(response_data)

            agent_name = (
                result.get("agents_involved", ["Orchestrator"])[0]
                if result.get("agents_involved")
                else "Orchestrator"
            )
            agent_id = await self.get_first_active_agent_id(session_data["id"])

        except Exception as e:  # noqa: BLE001
            logger.warning(f"Full coordinator failed, using direct Groq: {e}")
            # Direct Groq fallback
            try:
                groq_service = GroqService()
                agent_name = (
                    await self.get_first_active_agent(session_data["id"])
                    or "Master Orchestrator"
                )
                messages_history = [
                    {
                        "role": "system",
                        "content": (
                            f"You are {agent_name}, a helpful AI assistant in a multi-agent system. "
                            "Format responses using Markdown with headers, bullet points, and code blocks."
                        ),
                    },
                    {"role": "user", "content": message_content},
                ]
                groq_response = groq_service.chat_completion(messages_history)
                response_content = groq_response.get(
                    "content", "Unable to process request."
                )
                agent_id = await self.get_first_active_agent_id(session_data["id"])
            except Exception as e2:  # noqa: BLE001
                await self._async_send_fallback_response(
                    message_id, group_name, str(e2)
                )
                return {"status": "error", "error": str(e2)}

        await self.channel_layer.group_send(
            group_name,
            {
                "type": "agent_response",
                "response": {
                    "content": response_content,
                    "synthesized": True,
                    "orchestrator": agent_name,
                    "agent_id": agent_id,
                },
                "original_message_id": message_id,
                "timestamp": datetime.now(UTC).isoformat(),
            },
        )
        return {"status": "processed", "agent": agent_name}

    async def _async_send_fallback_response(self, message_id, group_name, reason):
        """Send a fallback response when API is not available"""
        fallback_content = f"I received your message. However, I'm currently running in limited mode ({reason}). Please configure the GROQ_API_KEY environment variable for full AI capabilities."

        await self.channel_layer.group_send(
            group_name,
            {
                "type": "agent_response",
                "response": {
                    "content": fallback_content,
                    "synthesized": False,
                    "orchestrator": "System",
                    "fallback": True,
                },
                "original_message_id": message_id,
                "timestamp": datetime.now(UTC).isoformat(),
            },
        )

    async def _async_send_error_response(self, message_id, group_name, error):
        """Send an error response"""
        await self.channel_layer.group_send(
            group_name,
            {
                "type": "agent_response",
                "response": {
                    "content": f"I encountered an issue processing your request. Error: {error}",
                    "synthesized": False,
                    "orchestrator": "System",
                    "error": True,
                },
                "original_message_id": message_id,
                "timestamp": datetime.now(UTC).isoformat(),
            },
        )

    @database_sync_to_async
    def get_first_active_agent(self, session_id):
        """Get the name of the first active agent for a session"""
        try:
            session = Session.objects.get(id=session_id)
            agent = session.agents.filter(is_active=True).first()
            return agent.name if agent else None
        except Session.DoesNotExist:
            return None

    @database_sync_to_async
    def get_first_active_agent_id(self, session_id):
        """Get the ID of the first active agent for a session"""
        try:
            session = Session.objects.get(id=session_id)
            agent = session.agents.filter(is_active=True).first()
            return str(agent.id) if agent else None
        except Session.DoesNotExist:
            return None

    @database_sync_to_async
    def activate_agent(self, agent_id):
        """Activate agent"""
        try:
            agent = Agent.objects.get(
                id=agent_id, owner_id=self.user.pk, sessions__id=self.session_db_id
            )
            agent.status = "active"
            agent.save()
            return True
        except Agent.DoesNotExist:
            return False

    @database_sync_to_async
    def deactivate_agent(self, agent_id):
        """Deactivate agent"""
        try:
            agent = Agent.objects.get(
                id=agent_id, owner_id=self.user.pk, sessions__id=self.session_db_id
            )
            agent.status = "idle"
            agent.save()
            return True
        except Agent.DoesNotExist:
            return False

    @database_sync_to_async
    def get_agent_status(self, agent_id):
        """Get agent status"""
        try:
            agent = Agent.objects.get(
                id=agent_id, owner_id=self.user.pk, sessions__id=self.session_db_id
            )
            return {
                "id": str(agent.id),
                "name": agent.name,
                "status": agent.status,
                "type": agent.type,
            }
        except Agent.DoesNotExist:
            return None


class UserConsumer(AsyncWebsocketConsumer):
    """WebSocket consumer for user-specific notifications"""

    async def connect(self):
        self.user_id = self.scope["url_route"]["kwargs"]["user_id"]
        self.user_group_name = None
        self.user = self.scope.get("user")
        if (
            not self.user
            or not self.user.is_authenticated
            or str(self.user.pk) != self.user_id
        ):
            await self.close(code=4401)
            return
        self.user_group_name = f"user_{self.user_id}"

        # Join user group
        await self.channel_layer.group_add(self.user_group_name, self.channel_name)

        await self.accept()

        # Send connection confirmation
        await self.send(
            text_data=json.dumps(
                {
                    "type": "connection_established",
                    "user_id": self.user_id,
                    "message": "Connected to user notifications",
                }
            )
        )

    async def disconnect(self, close_code):
        # Leave user group
        if self.user_group_name:
            await self.channel_layer.group_discard(
                self.user_group_name, self.channel_name
            )

    async def receive(self, text_data):
        try:
            # Handle user-specific commands if needed
            pass
        except json.JSONDecodeError:
            await self.send_error("Invalid JSON format")

    async def agent_status_update(self, event):
        """Handle agent status updates"""
        await self.send(
            text_data=json.dumps(
                {
                    "type": "agent_status_update",
                    "agent_id": event["agent_id"],
                    "status": event["status"],
                }
            )
        )

    async def notification(self, event):
        """Handle general notifications"""
        await self.send(
            text_data=json.dumps(
                {
                    "type": "notification",
                    "message": event["message"],
                    "level": event.get("level", "info"),
                }
            )
        )

    async def send_error(self, error_message):
        """Send error message"""
        await self.send(
            text_data=json.dumps({"type": "error", "message": error_message})
        )


class RunConsumer(AsyncWebsocketConsumer):
    """Workspace authorized wakeup channel; durable state is read over REST."""

    async def connect(self):
        self.run_id = self.scope["url_route"]["kwargs"]["run_id"]
        self.user = self.scope.get("user")
        self.group_name = None
        if not self.user or not self.user.is_authenticated:
            await self.close(code=4401)
            return
        query = parse_qs(
            self.scope.get("query_string", b"").decode("utf-8", errors="ignore")
        )
        workspace_id = (query.get("workspace_id") or [None])[0]
        run = await self.get_owned_run(self.run_id, self.user.pk, workspace_id)
        if not run:
            await self.close(code=4404)
            return
        self.workspace_id = run["workspace_id"]
        self.group_name = f"run_{self.workspace_id}_{self.run_id}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()
        await self.send(
            text_data=json.dumps(
                {
                    "type": "run_snapshot_required",
                    "run_id": self.run_id,
                    "status": run["status"],
                    "last_sequence": run["last_sequence"],
                }
            )
        )

    async def disconnect(self, close_code):
        if self.group_name:
            await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def run_event(self, event):
        await self.send(
            text_data=json.dumps(
                {
                    "type": "run_event_available",
                    "event_id": event["event_id"],
                    "sequence": event["sequence"],
                }
            )
        )

    @database_sync_to_async
    def get_owned_run(self, run_id, user_id, selected_workspace_id):
        from authentication.models import WorkspaceMembership
        from workflow_builder.models import WorkflowExecution

        memberships = WorkspaceMembership.objects.filter(user_id=user_id)
        if selected_workspace_id:
            memberships = memberships.filter(workspace_id=selected_workspace_id)
        try:
            run = WorkflowExecution.objects.filter(
                pk=run_id,
                workflow__user_id=user_id,
                workspace_id__in=memberships.values_list("workspace_id", flat=True),
            ).first()
        except (TypeError, ValueError):
            return None
        if not run:
            return None
        sequence = (
            run.run_events.order_by("-sequence")
            .values_list("sequence", flat=True)
            .first()
            or 0
        )
        return {
            "workspace_id": str(run.workspace_id),
            "status": run.status,
            "last_sequence": sequence,
        }


class AgentConsumer(AsyncWebsocketConsumer):
    """WebSocket consumer for agent-specific monitoring"""

    async def connect(self):
        self.agent_id = self.scope["url_route"]["kwargs"]["agent_id"]
        self.agent_group_name = None
        self.user = self.scope.get("user")
        if not self.user or not self.user.is_authenticated:
            await self.close(code=4401)
            return
        agent_info = await self.get_agent_info()
        if not agent_info:
            await self.close(code=4404)
            return
        self.agent_group_name = f"agent_{self.agent_id}"

        # Join agent group
        await self.channel_layer.group_add(self.agent_group_name, self.channel_name)

        await self.accept()

        # Send agent info
        await self.send(
            text_data=json.dumps({"type": "agent_connected", "agent": agent_info})
        )

    async def disconnect(self, close_code):
        # Leave agent group
        if self.agent_group_name:
            await self.channel_layer.group_discard(
                self.agent_group_name, self.channel_name
            )

    async def receive(self, text_data):
        try:
            # Handle agent-specific commands
            pass
        except json.JSONDecodeError:
            await self.send_error("Invalid JSON format")

    async def performance_update(self, event):
        """Handle performance metric updates"""
        await self.send(
            text_data=json.dumps(
                {"type": "performance_update", "metrics": event["metrics"]}
            )
        )

    async def task_assigned(self, event):
        """Handle task assignment"""
        await self.send(
            text_data=json.dumps({"type": "task_assigned", "task": event["task"]})
        )

    async def send_error(self, error_message):
        """Send error message"""
        await self.send(
            text_data=json.dumps({"type": "error", "message": error_message})
        )

    @database_sync_to_async
    def get_agent_info(self):
        """Get agent information"""
        try:
            agent = Agent.objects.get(id=self.agent_id, owner_id=self.user.pk)
            return {
                "id": str(agent.id),
                "name": agent.name,
                "type": agent.type,
                "status": agent.status,
                "capabilities": agent.capabilities,
            }
        except Agent.DoesNotExist:
            return None
