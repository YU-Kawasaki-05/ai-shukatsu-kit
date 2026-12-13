"""SPEC §7 (1): schema validation positive/negative cases."""

import unittest

from tools.jh.schema import (
    normalize_company,
    validate_company,
    validate_event,
    validate_tasks,
)


def _valid_company(**overrides):
    data = {
        "id": "テスト社",
        "name": "テスト株式会社",
        "cluster": 3,
        "tier": "○",
        "axes": {"w": 3, "f": 3, "m": 3, "e": 3, "r": 3},
        "lane": "active",
        "next_action": "何かする",
    }
    data.update(overrides)
    return data


class TestCompanySchema(unittest.TestCase):
    def test_valid_company_passes(self):
        self.assertEqual(validate_company(_valid_company(), expected_id="テスト社"), [])

    def test_tier_maru_requires_win_path(self):
        errs = validate_company(_valid_company(tier="◎"))
        self.assertTrue(any("(R4)" in e for e in errs))
        # supplying win_path clears it
        errs2 = validate_company(_valid_company(tier="◎", win_path="勝ち筋あり"))
        self.assertEqual(errs2, [])

    def test_cluster_out_of_range(self):
        self.assertTrue(any("cluster" in e for e in validate_company(_valid_company(cluster=11))))
        self.assertTrue(any("cluster" in e for e in validate_company(_valid_company(cluster=0))))

    def test_bad_tier_and_lane(self):
        self.assertTrue(any("tier" in e for e in validate_company(_valid_company(tier="△"))))
        self.assertTrue(any("lane" in e for e in validate_company(_valid_company(lane="someday"))))

    def test_axes_keys_and_range(self):
        self.assertTrue(
            any("axes" in e for e in validate_company(_valid_company(axes={"w": 3})))
        )
        self.assertTrue(
            any("axes.m" in e for e in validate_company(_valid_company(
                axes={"w": 3, "f": 3, "m": 6, "e": 3, "r": 3}
            )))
        )

    def test_id_forbidden_chars_and_mismatch(self):
        self.assertTrue(any("id" in e for e in validate_company(_valid_company(id="a/b"))))
        self.assertTrue(
            any("filename" in e for e in validate_company(_valid_company(), expected_id="別名"))
        )

    def test_bad_layer_and_deadline_kind(self):
        self.assertTrue(any("layer" in e for e in validate_company(_valid_company(layer=5))))
        bad_dl = _valid_company(deadlines=[{"date": "2026-08-01", "label": "x", "kind": "bogus"}])
        self.assertTrue(any("kind" in e for e in validate_company(bad_dl)))

    def test_deadline_bad_date(self):
        bad = _valid_company(deadlines=[{"date": "not-a-date", "label": "x"}])
        self.assertTrue(any("date" in e for e in validate_company(bad)))

    def test_normalize_field_order(self):
        norm = normalize_company(
            _valid_company(tier="◎", win_path="w", flags=["x"], stage="s", updated="2026-07-13")
        )
        keys = list(norm.keys())
        self.assertLess(keys.index("id"), keys.index("name"))
        self.assertLess(keys.index("axes"), keys.index("lane"))
        self.assertLess(keys.index("win_path"), keys.index("updated"))
        # axes serialised in canonical w,f,m,e,r order
        self.assertEqual(list(norm["axes"].keys()), ["w", "f", "m", "e", "r"])
        # None/absent optional fields are omitted, not emitted as null
        self.assertNotIn("concerns", norm)


class TestDeadlineStatusSchema(unittest.TestCase):
    def _with_status(self, **status):
        return _valid_company(deadline_status=status)

    def test_confirmed_minimal_ok(self):
        errs = validate_company(self._with_status(state="confirmed", checked="2026-07-15"))
        self.assertEqual(errs, [])

    def test_state_required_enum(self):
        errs = validate_company(self._with_status(state="bogus", checked="2026-07-15"))
        self.assertTrue(any("deadline_status.state" in e for e in errs))
        errs2 = validate_company(_valid_company(deadline_status={"checked": "2026-07-15"}))
        self.assertTrue(any("deadline_status.state" in e for e in errs2))

    def test_recheck_states_require_checked_and_next_check(self):
        for state in ("unpublished", "access_required", "closed"):
            errs = validate_company(self._with_status(state=state))
            self.assertTrue(any("checked" in e for e in errs), state)
            self.assertTrue(any("next_check" in e for e in errs), state)
            ok = validate_company(
                self._with_status(state=state, checked="2026-07-15", next_check="2026-08-01")
            )
            self.assertEqual(ok, [], f"{state}: {ok}")

    def test_not_target_requires_reason_and_decided_by(self):
        errs = validate_company(self._with_status(state="not_target", checked="2026-07-15"))
        self.assertTrue(any("reason" in e for e in errs))
        self.assertTrue(any("decided_by" in e for e in errs))
        ok = validate_company(
            self._with_status(state="not_target", reason="通年", decided_by="本人")
        )
        self.assertEqual(ok, [])

    def test_decided_by_enum(self):
        errs = validate_company(
            self._with_status(state="not_target", reason="x", decided_by="だれか")
        )
        self.assertTrue(any("decided_by: must be one of" in e for e in errs))

    def test_bad_date_fields(self):
        errs = validate_company(self._with_status(state="confirmed", checked="not-a-date"))
        self.assertTrue(any("deadline_status.checked" in e for e in errs))

    def test_normalize_orders_status_fields(self):
        norm = normalize_company(
            _valid_company(
                deadline_status={
                    "decided_by": "AI",
                    "reason": "見送り",
                    "state": "not_target",
                    "checked": "2026-07-15",
                }
            )
        )
        keys = list(norm["deadline_status"].keys())
        self.assertEqual(keys[0], "state")
        self.assertLess(keys.index("checked"), keys.index("reason"))
        self.assertLess(keys.index("reason"), keys.index("decided_by"))


class TestTaskSchema(unittest.TestCase):
    def test_valid_tasks(self):
        tasks = [{"id": "t1", "title": "a", "kind": "active", "priority": "high"}]
        self.assertEqual(validate_tasks(tasks), [])

    def test_bad_kind_and_missing_title(self):
        errs = validate_tasks([{"id": "t1", "kind": "bogus"}])
        self.assertTrue(any("kind" in e for e in errs))
        self.assertTrue(any("title" in e for e in errs))

    def test_duplicate_id_is_r8(self):
        errs = validate_tasks(
            [
                {"id": "dup", "title": "a", "kind": "done"},
                {"id": "dup", "title": "b", "kind": "done"},
            ]
        )
        self.assertTrue(any("(R8)" in e for e in errs))

    def test_bad_due_and_bool(self):
        errs = validate_tasks([{"id": "t", "title": "a", "kind": "done", "due": "nope"}])
        self.assertTrue(any("due" in e for e in errs))
        errs2 = validate_tasks(
            [{"id": "t", "title": "a", "kind": "done", "applyDecision": "yes"}]
        )
        self.assertTrue(any("applyDecision" in e for e in errs2))


class TestEventSchema(unittest.TestCase):
    def test_valid_event(self):
        ev = {"ts": "2026-07-13T09:00:00+09:00", "company": "x", "type": "note"}
        self.assertEqual(validate_event(ev), [])

    def test_bad_type_and_ts(self):
        self.assertTrue(
            any("type" in e for e in validate_event({"ts": "2026-07-13", "type": "bogus"}))
        )
        self.assertTrue(
            any("ts" in e for e in validate_event({"ts": "xxx", "type": "note"}))
        )

    def test_contact_type_is_valid(self):
        """会社側からの実際の連絡を記録する `jh event <社> contact` 用の型。

        note との混同を避けるため独立の type にした（bin/deadline-alert の
        💤 判定は note を動きに数えず、contact/stage_change/deadline_set/
        result/es_submitted だけを見る）。
        """
        ev = {"ts": "2026-09-26T09:00:00+09:00", "company": "x", "type": "contact"}
        self.assertEqual(validate_event(ev), [])


if __name__ == "__main__":
    unittest.main()
