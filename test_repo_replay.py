import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ollama_client import ModelError
from repo_agent import decision_schema, explore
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

    def test_rule_flag_is_off_by_default_and_keeps_the_model_file(self):
        decision = ({"action": "finish", "ids": [2, 1], "view": "dependencies"}, {})
        with patch("repo_agent.ask", return_value=decision), patch.dict("os.environ", {}, clear=False) as env:
            env.pop("CODELENS_RULE_VIEW", None)
            default = explore(self.data, "welcome", matches=self.ranked)
        with patch("repo_agent.ask", return_value=decision) as model, \
                patch.dict("os.environ", {"CODELENS_RULE_VIEW": "1"}):
            flagged = explore(self.data, "welcome", matches=self.ranked)
        self.assertEqual(default["view"], "dependencies")
        self.assertEqual(flagged["view"], explore.__globals__["default_view"]("welcome"))
        self.assertEqual(flagged["paths"], default["paths"])
        self.assertEqual(flagged["source"], "model")
        self.assertEqual(model.call_count, 1)

    def test_pad_flag_fills_the_route_from_ranker_order_only_when_set(self):
        decision = ({"action": "finish", "ids": [2], "view": "source"}, {})
        with patch("repo_agent.ask", return_value=decision), patch.dict("os.environ", {}, clear=False) as env:
            env.pop("CODELENS_PAD_ROUTE", None)
            default = explore(self.data, "welcome", matches=self.ranked)
        with patch("repo_agent.ask", return_value=decision), patch.dict("os.environ", {"CODELENS_PAD_ROUTE": "1"}):
            padded = explore(self.data, "welcome", matches=self.ranked)
        top = [item["path"] for item in self.ranked]
        self.assertEqual(default["paths"], [top[2]])
        self.assertEqual(default["padded_from_ranker"], 0)
        self.assertEqual(padded["paths"], [top[2], top[0], top[1]])
        self.assertEqual(padded["padded_from_ranker"], 2)

    def test_match_flag_starts_the_inspect_window_at_the_matching_symbol(self):
        with tempfile.TemporaryDirectory() as folder:
            body = "\n".join(["def setup_logging():", "    pass", *["# pad"] * 30,
                               "def parse_etags(value):", "    return value"]) + "\n"
            (Path(folder) / "http.py").write_text(body, encoding="utf-8")
            data = index(Path(folder))
            ranked = search(data, "http", 10)
            def model(_, context, schema, **kwargs):
                if context["step"] == 1:
                    return {"action": "inspect", "id": 0}, {}
                return {"action": "finish", "ids": [0], "view": "source"}, {}
            firsts = {}
            for flag in (None, "1"):
                env = {"CODELENS_INSPECT_MATCH": flag} if flag else {}
                with patch("repo_agent.ask", side_effect=model), patch.dict("os.environ", env, clear=False) as live:
                    if not flag:
                        live.pop("CODELENS_INSPECT_MATCH", None)
                    plan = explore(data, "Where are etags parsed?", matches=ranked)
                firsts[flag] = plan["events"][0]["first"]
        self.assertEqual(firsts[None], 1)
        self.assertEqual(firsts["1"], 31)

    def test_action_schema_flag_requires_each_action_fields(self):
        with patch.dict("os.environ", {}, clear=False) as env:
            env.pop("CODELENS_ACTION_SCHEMA", None)
            plain = decision_schema(10, False, [0, 1])
        self.assertEqual(plain["required"], ["action"])
        with patch.dict("os.environ", {"CODELENS_ACTION_SCHEMA": "1"}):
            loose = decision_schema(10, False, [0, 1])
            final = decision_schema(10, True, [])
        branches = {b["properties"]["action"]["enum"][0]: b for b in loose["anyOf"]}
        self.assertEqual(set(branches), {"finish", "search", "inspect"})
        self.assertEqual(branches["inspect"]["required"], ["action", "id"])
        self.assertNotIn("ids", branches["inspect"]["properties"])
        self.assertEqual(branches["finish"]["required"], ["action", "ids", "view"])
        self.assertEqual(branches["search"]["required"], ["action", "query"])
        self.assertTrue(all(b["additionalProperties"] is False for b in branches.values()))
        self.assertEqual(final["properties"]["action"]["enum"], ["finish"])
        self.assertEqual(final["required"], ["action", "ids", "view"])

    def test_words_flag_stops_how_matching_inside_other_words(self):
        rule = explore.__globals__["default_view"]
        texts = ("show me the parser class", "somehow the cache entry is stale", "How is the cache built?")
        with patch.dict("os.environ", {}, clear=False) as env:
            env.pop("CODELENS_VIEW_WORDS", None)
            before = [rule(text) for text in texts]
        with patch.dict("os.environ", {"CODELENS_VIEW_WORDS": "1"}):
            after = [rule(text) for text in texts]
        self.assertEqual(before, ["source", "source", "source"])
        self.assertEqual(after, ["symbols", "symbols", "source"])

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
