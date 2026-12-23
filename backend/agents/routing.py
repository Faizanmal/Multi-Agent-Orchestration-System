from django.urls import re_path

from . import consumers

websocket_urlpatterns = [
    # Main session consumer with Groq AI integration
    re_path(
        r"^ws/session/(?P<session_id>[^/]+)/$", consumers.SessionConsumer.as_asgi()
    ),
    # Other consumers
    re_path(r"^agents/user/(?P<user_id>[\w-]+)/$", consumers.UserConsumer.as_asgi()),
    re_path(r"^agents/agent/(?P<agent_id>[\w-]+)/$", consumers.AgentConsumer.as_asgi()),
    re_path(r"^run/(?P<run_id>[\w-]+)/$", consumers.RunConsumer.as_asgi()),
]
