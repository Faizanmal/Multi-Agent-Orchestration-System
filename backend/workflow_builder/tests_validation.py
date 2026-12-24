from django.test import SimpleTestCase

from .validation import validate_definition


class WorkflowValidationTests(SimpleTestCase):
    def test_rejects_cycle(self):
        nodes = [
            {"id": "a", "type": "trigger", "data": {"nodeType": "trigger"}},
            {"id": "b", "type": "agent", "data": {"nodeType": "agent"}},
        ]
        errors = validate_definition(
            nodes,
            [{"source": "a", "target": "b"}, {"source": "b", "target": "a"}],
            object(),
        )
        self.assertTrue(any("cycle" in error for error in errors))

    def test_rejects_invalid_edge_and_unavailable_node(self):
        nodes = [
            {"id": "t", "type": "trigger", "data": {"nodeType": "trigger"}},
            {
                "id": "x",
                "type": "document_intake",
                "data": {"nodeType": "document_intake"},
            },
        ]
        errors = validate_definition(
            nodes, [{"source": "t", "target": "missing"}], object()
        )
        self.assertTrue(any("unsupported" in error for error in errors))
        self.assertTrue(any("missing node" in error for error in errors))

    def test_rejects_condition_missing_expression(self):
        nodes = [
            {"id": "t", "type": "trigger", "data": {"nodeType": "trigger"}},
            {"id": "c", "type": "condition", "data": {"nodeType": "condition"}},
        ]
        errors = validate_definition(nodes, [{"source": "t", "target": "c"}], object())
        self.assertTrue(any("requires an expression" in error for error in errors))

    def test_rejects_missing_output_handle_and_cost_over_budget(self):
        nodes = [
            {
                "id": "t",
                "type": "trigger",
                "data": {
                    "nodeType": "trigger",
                    "outputs": ["payload"],
                    "estimated_cost": 2,
                },
            },
            {"id": "a", "type": "agent", "data": {"nodeType": "agent"}},
        ]
        errors = validate_definition(
            nodes,
            [{"source": "t", "sourceHandle": "missing", "target": "a"}],
            object(),
            {"cost_budget": 1},
        )
        self.assertTrue(any("missing output" in error for error in errors))
        self.assertTrue(any("exceeds" in error for error in errors))

    def test_rejects_invalid_json_schema(self):
        nodes = [
            {
                "id": "t",
                "type": "trigger",
                "data": {
                    "nodeType": "trigger",
                    "output_schema": {"type": "not-a-json-schema-type"},
                },
            }
        ]
        errors = validate_definition(nodes, [], object())
        self.assertTrue(any("invalid output_schema" in error for error in errors))
