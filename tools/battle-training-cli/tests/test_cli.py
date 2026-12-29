from __future__ import annotations

import unittest

from battle_training_cli import summarize_matches, validate_controller_source


class TestBattleTrainingCli(unittest.TestCase):
    def test_summarize_matches_ranks_by_win_rate_and_score(self) -> None:
        sample = [
            {"winner": 0, "score": [12000, 300], "a": {"bot": "alpha"}, "b": {"bot": "beta"}},
            {"winner": 1, "score": [500, 9000], "a": {"bot": "beta"}, "b": {"bot": "alpha"}},
            {"winner": None, "score": [1000, 1000], "a": {"bot": "alpha"}, "b": {"bot": "gamma"}},
        ]
        res = summarize_matches(sample)
        self.assertEqual(res[0]["bot"], "alpha")
        self.assertEqual(res[0]["wins"], 2)
        self.assertEqual(res[0]["draws"], 1)
        self.assertAlmostEqual(res[0]["win_rate"], 0.6667, places=4)
        self.assertEqual(res[-1]["bot"], "beta")
        self.assertEqual(res[-1]["losses"], 2)

    def test_validate_controller_accepts_clean_s3_esm(self) -> None:
        src = """
        export function draft(h) { return []; }
        export function hello(h) { return h.rules.terrainSpeed; }
        export function tick(o) { return {}; }
        """
        res = validate_controller_source(src, theater="armor")
        self.assertTrue(res["ok"])
        self.assertEqual(res["errors"], [])
        self.assertEqual(res["warnings"], [])
        self.assertEqual(set(res["found_hooks"]), {"draft", "hello", "tick"})

    def test_validate_controller_rejects_missing_tick_and_network(self) -> None:
        src = "export function hello(h) { return fetch('https://example.com'); }"
        res = validate_controller_source(src, theater="armor")
        self.assertFalse(res["ok"])
        self.assertGreaterEqual(len(res["errors"]), 2)

    def test_validate_controller_warns_on_missing_terrain_check(self) -> None:
        src = "export function draft() {}\nexport function hello() {}\nexport function tick() {}"
        res = validate_controller_source(src, theater="armor")
        self.assertTrue(res["ok"])
        self.assertTrue(any("terrainSpeed" in w for w in res["warnings"]))


if __name__ == "__main__":
    unittest.main()
