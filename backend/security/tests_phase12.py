"""Negative policy tests for SSRF, path, archive and resource abuse cases."""

import io
import os
import socket
import tempfile
import unittest
import zipfile
from unittest import mock

from api_integrations.replay_adapter import replay_tool_result
from Mcp_Integration.services import MCPService
from security.documents import validate_and_scan
from security.egress import EgressDenied, safe_fetch, validate_destination
from security.operations import evaluate_expression
from security.paths import normalize_scoped_path


def _dns(address):
    family = socket.AF_INET6 if ":" in address else socket.AF_INET
    return [
        (
            family,
            socket.SOCK_STREAM,
            6,
            "",
            (address, 443, 0, 0) if family == socket.AF_INET6 else (address, 443),
        )
    ]


class EgressPolicyTests(unittest.TestCase):
    def test_blocks_loopback_link_local_ipv6_and_metadata_destinations(self):
        for host, address in [
            ("127.0.0.1", "127.0.0.1"),
            ("169.254.169.254", "169.254.169.254"),
            ("[::1]", "::1"),
            ("[fe80::1]", "fe80::1"),
            ("[fd00::1]", "fd00::1"),
            ("metadata.example", "169.254.169.254"),
        ]:
            with (
                self.subTest(host=host),
                mock.patch(
                    "security.egress.socket.getaddrinfo", return_value=_dns(address)
                ),
                self.assertRaises(EgressDenied),
            ):
                validate_destination(f"https://{host}/", allowlist={host.strip("[]")})

    def test_dns_rebinding_private_answer_is_denied(self):
        answers = [_dns("93.184.216.34"), _dns("10.0.0.8")]
        with mock.patch("security.egress.socket.getaddrinfo", side_effect=answers):
            validate_destination("https://example.com/", allowlist={"example.com"})
            with self.assertRaises(EgressDenied):
                validate_destination("https://example.com/", allowlist={"example.com"})

    def test_redirect_to_private_address_is_revalidated_and_blocked(self):
        class Response:
            status = 302

            def getheaders(self):
                return [("Location", "https://127.0.0.1/admin?token=secret")]

        class Connection:
            sock = None

            def __init__(self, *args, **kwargs):
                pass

            def request(self, *args, **kwargs):
                pass

            def getresponse(self):
                return Response()

            def close(self):
                pass

        class TLS:
            def wrap_socket(self, raw, server_hostname):
                return raw

        def resolve(host, port, **kwargs):
            address = "93.184.216.34" if host == "example.com" else "127.0.0.1"
            return _dns(address)

        with (
            mock.patch("security.egress.socket.getaddrinfo", side_effect=resolve),
            mock.patch(
                "security.egress.socket.create_connection", return_value=object()
            ),
            mock.patch(
                "security.egress.ssl.create_default_context", return_value=TLS()
            ),
            mock.patch("security.egress.http.client.HTTPSConnection", Connection),
            self.assertLogs("security.egress", level="WARNING") as captured,
            self.assertRaises(EgressDenied),
        ):
            safe_fetch(
                "https://example.com/start", allowlist={"example.com", "127.0.0.1"}
            )
            self.assertNotIn("secret", " ".join(captured.output))

    def test_response_size_and_port_limits(self):
        with self.assertRaises(EgressDenied):
            validate_destination("https://example.com:8443/", allowlist={"example.com"})
        with self.assertRaises(EgressDenied):
            safe_fetch("https://example.com/", max_bytes=1_000_001)

    def test_connection_timeout_is_bounded_and_sanitized(self):
        with (
            mock.patch(
                "security.egress.socket.getaddrinfo", return_value=_dns("93.184.216.34")
            ),
            mock.patch(
                "security.egress.socket.create_connection", side_effect=TimeoutError()
            ),
            self.assertLogs("security.egress", level="WARNING") as captured,
            self.assertRaises(EgressDenied),
        ):
            safe_fetch(
                "https://example.com/?token=secret",
                allowlist={"example.com"},
                timeout=1,
            )
        self.assertNotIn("secret", " ".join(captured.output))

    def test_oversized_response_and_url_secret_denials_do_not_echo_url(self):
        class Response:
            status = 200

            def getheaders(self):
                return [("Content-Length", "10")]

        class Connection:
            sock = None

            def __init__(self, *args, **kwargs):
                pass

            def request(self, *args, **kwargs):
                pass

            def getresponse(self):
                return Response()

            def close(self):
                pass

        class TLS:
            def wrap_socket(self, raw, server_hostname):
                return raw

        with (
            mock.patch(
                "security.egress.socket.getaddrinfo", return_value=_dns("93.184.216.34")
            ),
            mock.patch(
                "security.egress.socket.create_connection", return_value=object()
            ),
            mock.patch(
                "security.egress.ssl.create_default_context", return_value=TLS()
            ),
            mock.patch("security.egress.http.client.HTTPSConnection", Connection),
            self.assertRaises(EgressDenied),
        ):
            safe_fetch("https://example.com/", allowlist={"example.com"}, max_bytes=5)

        with mock.patch.dict(os.environ, {"EGRESS_ALLOWED_HOSTS": "approved.example"}):
            with (
                self.assertLogs("security.egress", level="WARNING") as captured,
                self.assertRaises(EgressDenied),
            ):
                safe_fetch("https://evil.example/?token=super-secret")
            self.assertNotIn("super-secret", " ".join(captured.output))


class PathAndDocumentTests(unittest.TestCase):
    def test_path_traversal_and_symlink_escape_are_denied(self):
        with (
            tempfile.TemporaryDirectory() as root,
            tempfile.TemporaryDirectory() as outside,
        ):
            with self.assertRaises(ValueError):
                normalize_scoped_path("../outside.txt", root)
            outside_file = os.path.join(outside, "outside.txt")
            with open(outside_file, "w", encoding="utf-8") as stream:
                stream.write("x")
            with self.assertRaises(ValueError):
                normalize_scoped_path(outside_file, root)

    def test_zip_bomb_ratio_and_mime_mismatch_are_rejected(self):
        archive_buffer = io.BytesIO()
        with zipfile.ZipFile(
            archive_buffer, "w", compression=zipfile.ZIP_DEFLATED
        ) as archive:
            archive.writestr("[Content_Types].xml", "a" * 100_000)
            archive.writestr("word/document.xml", "b" * 100_000)
        with self.assertRaises(ValueError):
            validate_and_scan(archive_buffer.getvalue(), "docx")
        with self.assertRaises(ValueError):
            validate_and_scan(b"not a pdf", "pdf")

    def test_oversized_document_rejected_before_parse(self):
        with self.assertRaises(ValueError):
            validate_and_scan(b"%PDF-" + b"x" * (20 * 1024 * 1024), "pdf")

    def test_arithmetic_payload_bounds_prevent_exhaustion(self):
        with self.assertRaises(ValueError):
            evaluate_expression("9 ** 999999999")
        with self.assertRaises(ValueError):
            evaluate_expression(" + ".join(["1"] * 100))


class ToolIsolationTests(unittest.TestCase):
    def test_mcp_server_allowlist_blocks_filesystem_shell_and_unknown_operations(self):
        service = MCPService()
        self.assertTrue(
            service.execute_tool("calculator", {"expression": "1+1"})["success"]
        )
        for name, args in [
            ("file_system", {"operation": "read", "path": "/etc/passwd"}),
            ("shell", {"command": "cat /etc/passwd"}),
            ("manifest_claimed_admin", {}),
        ]:
            with self.subTest(name=name):
                self.assertFalse(service.execute_tool(name, args)["success"])

    def test_oversized_tool_result_is_rejected(self):
        service = MCPService()
        with mock.patch.object(
            service,
            "_execute_tool_implementation",
            return_value={"data": "x" * 300_000},
        ):
            result = service.execute_tool("calculator", {"expression": "1+1"})
        self.assertFalse(result["success"])
        self.assertIn("response limit", result["error"])

    def test_replay_adapter_uses_recorded_value_without_live_provider(self):
        class Run:
            def __init__(self):
                self.output_data = {
                    "_provider_replay_results": {
                        "gmail.read_inbox:node-1": {"messages": []}
                    }
                }

        result = replay_tool_result(Run(), "gmail.read_inbox", "node-1")
        self.assertEqual(result["status"], "replay")
        self.assertEqual(result["result"], {"messages": []})
        self.assertEqual(
            replay_tool_result(Run(), "gmail.send:node-2")["status"],
            "replay_unavailable",
        )


if __name__ == "__main__":
    unittest.main()
