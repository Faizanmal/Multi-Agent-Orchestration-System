from django.test import SimpleTestCase

from orchestration_contracts.effect_diff import compare_manifests


def intent(action, params, key="irrelevant"):
    return {
        "tool": f"crm.{action}",
        "params": params,
        "target": params.get("id"),
        "account": "crm-account-1",
        "idempotency_key": key,
    }


class EffectDiffGoldenTests(SimpleTestCase):
    def diff(self, before, after):
        return compare_manifests(
            {"manifest_schema": 1, "proposed_effects": before},
            {"manifest_schema": 1, "proposed_effects": after},
        )

    def test_add_remove_update_delete_send_and_idempotency_are_semantic(self):
        base = [
            intent("update_record", {"id": "a", "name": "Old"}),
            intent("send_email", {"id": "m", "body": "hi"}),
            intent("create_record", {"id": "gone", "name": "Removed"}),
        ]
        candidate = [
            intent("update_record", {"id": "a", "name": "New"}, "new-key"),
            intent("delete_record", {"id": "d"}),
            intent("send_email", {"id": "m", "body": "hi"}),
        ]
        out = self.diff(base, candidate)
        self.assertEqual(
            out["counts"],
            {"added": 1, "removed": 1, "modified": 1, "unchanged": 1, "unknown": 0},
        )
        update = next(x for x in out["effects"] if x["target"] == "a")
        self.assertEqual(
            update["fields"][0],
            {"field": "name", "before": "Old", "after": "New", "status": "modified"},
        )

    def test_array_order_canonicalization_and_masked_values(self):
        same = self.diff(
            [intent("update_record", {"id": "a", "tags": ["x", "y"]})],
            [intent("update_record", {"id": "a", "tags": ["y", "x"]})],
        )
        self.assertEqual(same["counts"]["unchanged"], 1)
        masked = self.diff(
            [intent("update_record", {"id": "a", "secret": "[REDACTED]"})],
            [intent("update_record", {"id": "a", "secret": "new"})],
        )
        self.assertEqual(masked["effects"][0]["status"], "unknown")

    def test_missing_target_and_unknown_provider_are_never_no_change(self):
        out = self.diff([], [{"tool": "mystery.delete_record", "params": {"id": "x"}}])
        self.assertEqual(out["effects"][0]["status"], "unknown")
        missing = self.diff(
            [], [{"tool": "crm.update_record", "params": {"name": "x"}}]
        )
        self.assertEqual(missing["effects"][0]["status"], "unknown")

    def test_missing_account_does_not_claim_a_removal(self):
        before = [intent("update_record", {"id": "record-1", "name": "Before"})]
        after = [
            {
                "tool": "crm.update_record",
                "target": "record-1",
                "params": {"id": "record-1", "name": "After"},
            }
        ]
        out = self.diff(before, after)
        self.assertEqual(out["counts"]["removed"], 0)
        self.assertEqual(out["counts"]["unknown"], 1)
