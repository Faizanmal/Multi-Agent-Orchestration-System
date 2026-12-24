"""ASGI contract tests using only local auth fixtures and an in-memory channel layer."""

import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from channels.routing import URLRouter
from channels.testing import WebsocketCommunicator
from django.test import SimpleTestCase, override_settings
from django.urls import re_path

from agents.consumers import RunConsumer


@override_settings(
    CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}
)
@unittest.skipIf(
    os.name == "nt" and os.getenv("RUN_WINDOWS_ASGI_TESTS") != "1",
    "Run with RUN_WINDOWS_ASGI_TESTS=1 when local asyncio socketpair access is permitted.",
)
class RunWebsocketRecoveryTests(SimpleTestCase):
    run_id = "10000000-0000-4000-8000-000000000001"
    workspace_id = "20000000-0000-4000-8000-000000000002"

    def setUp(self):
        self.owner = SimpleNamespace(
            pk="30000000-0000-4000-8000-000000000003", is_authenticated=True
        )
        self.application = URLRouter(
            [re_path(r"^ws/run/(?P<run_id>[\w-]+)/$", RunConsumer.as_asgi())]
        )

    def test_snapshot_and_live_wakeup_are_notification_only(self):
        async def exercise():
            communicator = WebsocketCommunicator(
                self.application,
                f"/ws/run/{self.run_id}/?workspace_id={self.workspace_id}",
            )
            communicator.scope["user"] = self.owner
            with patch.object(
                RunConsumer, "get_owned_run", new_callable=AsyncMock
            ) as lookup:
                lookup.return_value = {
                    "workspace_id": self.workspace_id,
                    "status": "running",
                    "last_sequence": 4,
                }
                connected, _ = await communicator.connect(timeout=2)
                self.assertTrue(connected)
                snapshot = await communicator.receive_json_from(timeout=2)
                self.assertEqual(snapshot["type"], "run_snapshot_required")
                self.assertEqual(snapshot["last_sequence"], 4)
                layer = get_channel_layer()
                await layer.group_send(
                    f"run_{self.workspace_id}_{self.run_id}",
                    {
                        "type": "run.event",
                        "event_id": "40000000-0000-4000-8000-000000000004",
                        "sequence": 5,
                    },
                )
                wakeup = await communicator.receive_json_from(timeout=2)
                self.assertEqual(
                    wakeup,
                    {
                        "type": "run_event_available",
                        "event_id": "40000000-0000-4000-8000-000000000004",
                        "sequence": 5,
                    },
                )
                self.assertNotIn("payload", wakeup)
                await communicator.disconnect()

        async_to_sync(exercise)()

    def test_cross_workspace_or_foreign_run_is_rejected(self):
        async def exercise():
            communicator = WebsocketCommunicator(
                self.application,
                f"/ws/run/{self.run_id}/?workspace_id={self.workspace_id}",
            )
            communicator.scope["user"] = self.owner
            with patch.object(
                RunConsumer, "get_owned_run", new_callable=AsyncMock
            ) as lookup:
                lookup.return_value = None
                connected, code = await communicator.connect(timeout=2)
                self.assertFalse(connected)
                self.assertEqual(code, 4404)

        async_to_sync(exercise)()
