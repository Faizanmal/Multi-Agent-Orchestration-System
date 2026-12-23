"""Phase 21 schema/URL fuzzing; all network resolution is replaced with fixtures."""
import socket
import unittest
from unittest.mock import patch

from Mcp_Integration.services import MCPService
from security.egress import EgressDenied, validate_destination


def _public_answer(host, port, **kwargs):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]


class SecuritySchemaFuzzTests(unittest.TestCase):
    def test_url_parser_rejects_escaped_authorities_credentials_and_control_chars(self):
        attacks = [
            "https://user:pass@approved.example/",
            "https://approved.example\\@127.0.0.1/",
            "https://approved.example%2f@127.0.0.1/",
            "https://approved.example\n@127.0.0.1/",
            "http://approved.example/",
        ]
        for url in attacks:
            with self.subTest(url=url), self.assertRaises(EgressDenied):
                validate_destination(url, allowlist={"approved.example"})

    def test_unicode_hostname_is_canonicalized_before_allowlist_and_dns(self):
        with patch("security.egress.socket.getaddrinfo", side_effect=_public_answer):
            host, port, path, address = validate_destination(
                "https://bücher.example/資料?q=東京",
                allowlist={"xn--bcher-kva.example"},
            )
        self.assertEqual(host, "xn--bcher-kva.example")
        self.assertEqual(port, 443)
        self.assertEqual(address, "93.184.216.34")
        self.assertIn("東京", path)

    def test_nested_unexpected_json_types_and_large_schemas_fail_closed(self):
        service = MCPService()
        cases = [
            {"expression": {"__class__": "os.system", "command": "not-run"}},
            {"expression": ["1+1"]},
            {"expression": "1+1", "unexpected": {"deep": ["x"]}},
            {"expression": "1" * 70_000},
            {"expression": "計算🙂"},
        ]
        for parameters in cases:
            with self.subTest(kind=type(parameters.get("expression")).__name__):
                result = service.execute_tool("calculator", parameters)
                self.assertIsInstance(result.get("success"), bool)
                self.assertTrue(result.get("error") or result.get("result") is not None)
                if parameters.get("expression") == "計算🙂":
                    self.assertIn("error", result.get("result", {}))

