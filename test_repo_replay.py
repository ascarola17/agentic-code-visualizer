import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ollama_client import ModelError
from repo_agent import explore
from repo_index import index, search
from repo_replay import record_navigation, replay_for_file


class ReplayTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        for i in range(12):
            (root / f"file_{i:02}.py").write_text(
                "def welcome():\n    return 'SOURCE_ONLY'\n", encoding="utf-8")
        (root / "irrelevant.py").write_text("x = 1", encoding="utf-8")
        self.data = index(root)
        self.ranked = search(self.data, "welcome", 100)

    def test_only_recorded_metadata_is_sent_and_routes_are_file_specific(self):
        with patch("repo_agent.ask", return_value=({"ids": [2, 1], "view": "source"}, {})) as model:
            plan = explore(self.data, "welcome", matches=self.ranked)
        record = record_navigation("welcome", self.ranked, plan)
        payload = model.call_args.args[1]
        self.assertEqual(record["model_inputs"], tuple(payload["files"]))
        self.assertNotIn("SOURCE_ONLY", str(payload))
        self.assertNotIn("SOURCE_ONLY", str(record))
        selected = replay_for_file(record, self.ranked[2])
        self.assertEqual(selected["steps"][2]["title"], "Opened first")
        self.assertEqual(selected["steps"][1]["metadata"], payload["files"][2])
        self.assertEqual(selected["source_lines"], ["def welcome():", "    return 'SOURCE_ONLY'"])
        self.assertEqual(replay_for_file(record, self.ranked[1])["steps"][2]["title"], "Suggested follow-up #1")
        self.assertEqual(replay_for_file(record, self.ranked[10])["steps"][1]["title"], "Not shortlisted")

    def test_fallback_and_no_match_do_not_invent_a_model_decision(self):
        with patch("repo_agent.ask", side_effect=ModelError("test failure")):
            plan = explore(self.data, "welcome", matches=self.ranked)
        record = record_navigation("welcome", self.ranked, plan)
        selected = replay_for_file(record, self.ranked[0])
        self.assertIn("No valid model result", selected["steps"][1]["note"])
        self.assertIn("Weighted search fallback", selected["steps"][2]["note"])
        with patch("repo_agent.ask") as ask:
            plan = explore(self.data, "unmatched", matches=[])
        ask.assert_not_called()
        unranked = replay_for_file(record_navigation("unmatched", [], plan), self.ranked[0])
        self.assertEqual(unranked["steps"][0]["title"], "Not in the recorded results")
        self.assertEqual(unranked["steps"][2]["route"], [])

    def test_exact_path_and_lexical_mode(self):
        path = self.ranked[0]["path"]
        with patch("repo_agent.ask") as ask, patch("repo_agent.search") as reused:
            plan = explore(self.data, path, use_model=False, matches=self.ranked)
        ask.assert_not_called()
        reused.assert_not_called()
        replay = replay_for_file(record_navigation(path, self.ranked, plan, exact_path=path), self.ranked[0])
        self.assertIn("exact indexed path", replay["steps"][0]["note"])
        self.assertIsNone(replay["steps"][1]["metadata"])


    def test_loop_refines_then_inspects_and_records_only_provenance(self):
        data = self.data
        questions = ["welcome", "irrelevant"]
        def model(_, context, schema, **kwargs):
            if context["step"] == 1:
                return {"action": "search", "query": questions[1]}, {"seconds": .2}
            if context["step"] == 2:
                self.assertEqual(context["files"][0]["path"], "irrelevant.py")
                return {"action": "inspect", "id": 0}, {"seconds": .3}
            self.assertEqual(schema["properties"]["action"]["enum"], ["finish"])
            self.assertEqual(context["last_observation"]["excerpt"], "x = 1")
            return {"action": "finish", "ids": [0], "view": "source"}, {"seconds": .4}
        with patch("repo_agent.ask", side_effect=model) as ask:
            plan = explore(data, questions[0], matches=self.ranked)
        self.assertEqual(ask.call_count, 3)
        self.assertEqual(plan["paths"], ["irrelevant.py"])
        self.assertEqual(plan["seconds"], .9)
        record = record_navigation(questions[0], self.ranked, plan)
        self.assertNotIn("x = 1", str(record))
        replay = replay_for_file(record, data["by_path"]["irrelevant.py"])
        self.assertEqual([s["label"] for s in replay["steps"]],
                         ["Ranked", "Shortlisted", "Search 1", "Inspect 2", "Result"])
        self.assertTrue(replay["inspected"])

    def test_invalid_or_repeated_tools_fall_back_without_exceeding_budget(self):
        cases = [
            ([{"action": "inspect", "id": True}], 1),
            ([{"action": "inspect", "id": 99}], 1),
            ([{"action": "search", "query": "  WELCOME  "}], 1),
            ([{"action": "inspect", "id": 0}, {"action": "inspect", "id": 0}], 2),
            ([{"action": "inspect", "id": 0}, {"action": "inspect", "id": 1},
              {"action": "inspect", "id": 2}], 3),
        ]
        for actions, calls in cases:
            with self.subTest(actions=actions), patch(
                    "repo_agent.ask", side_effect=[(action, {}) for action in actions]) as ask:
                plan = explore(self.data, "welcome", matches=self.ranked)
                self.assertEqual(ask.call_count, calls)
                self.assertEqual(plan["paths"], [x["path"] for x in self.ranked[:3]])
                self.assertEqual(plan["source"], "lexical")
