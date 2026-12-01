import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from repo_agent import explore
from repo_index import (filesystem_path, folder_index, folder_neighborhood, importer_counts, index, neighborhood,
                        search, source_window)
from repo_source import load_repository


class RepoTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def put(self, path, code):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(code, encoding="utf-8")

    def test_index(self):
        self.put("main.py", "import auth\n")
        self.put("auth.py", "def login(): pass\n")
        data = index(self.root)
        self.assertIn(("main.py", "auth.py"), data["edges"])
        self.assertEqual(search(data, "login")[0]["path"], "auth.py")

    def test_import_sites_and_distinct_importers(self):
        self.put("main.py", "from helpers import (\n    greet,\n)\nimport helpers\n")
        self.put("helpers.py", "import main\n")
        self.put("other.py", "import main\nimport helpers\n")
        self.put("start.py", "import other\n")
        data = index(self.root)
        self.assertEqual(data["import_sites"]["main.py", "helpers.py"], (1, 3))
        self.assertEqual(data["import_sites"]["helpers.py", "main.py"], (1, 1))
        self.assertEqual(importer_counts(data, "helpers.py"), (2, 1))

    def test_python_src_and_relative_sibling_resolution(self):
        self.put("src/service/__init__.py", "")
        self.put("src/service/core.py", "from . import codec\nfrom ..shared import config\nimport service.codec")
        self.put("src/service/codec.py", "def to_bytes(): pass")
        self.put("src/shared/config.py", "")
        edges = index(self.root)["edges"]
        self.assertIn(("src/service/core.py", "src/service/codec.py"), edges)
        self.assertIn(("src/service/core.py", "src/shared/config.py"), edges)
        self.assertEqual(edges.count(("src/service/core.py", "src/service/codec.py")), 1)

    def test_javascript_imports_reexports_dynamic_and_commonjs(self):
        self.put("src/main.ts", """// import './noise'
const example = "require('./noise')";
import {value} from './foo.js';
export {bar} from './bar';
const lazy = import('./lazy.cjs');
const old = require('./old');
function buildHTTPResponse() {}""")
        for path in ("foo.ts", "bar/index.ts", "lazy.cts", "old.js", "noise.ts"):
            self.put("src/" + path, "export const value = 2;")
        data = index(self.root)
        self.assertEqual(data["outgoing"]["src/main.ts"], [
            "src/bar/index.ts", "src/foo.ts", "src/lazy.cts", "src/old.js"])
        self.assertEqual(data["import_sites"]["src/main.ts", "src/bar/index.ts"], (4, 4))
        self.assertEqual(data["import_sites"]["src/main.ts", "src/lazy.cts"], (5, 5))
        self.assertEqual(search(data, "build HTTP response")[0]["path"], "src/main.ts")
        self.assertIn("buildHTTPResponse", source_window(data["by_path"]["src/main.ts"], 7)[0])

    def test_source_snapshot_after_repository_removal(self):
        self.put("long.py", ("# header\n" * 420) + "def late_symbol(): pass")
        data = index(self.root)
        (self.root / "long.py").unlink()
        text, last, clipped = source_window(data["by_path"]["long.py"], 421)
        self.assertEqual((text, last, clipped), ("def late_symbol(): pass", 421, False))

    def test_ignore_binary_vendor_and_read_failure(self):
        self.put("node_modules/noisy.js", "require('./pretend')")
        self.put(".cache/noisy.py", "")
        self.put("bad.py", "def invalid(")
        (self.root / "binary.py").write_bytes(b"data\0")
        (self.root / "large.py").write_bytes(b" " * 512_001)
        data = index(self.root)
        self.assertEqual(set(data["by_path"]), {"bad.py"})
        self.assertEqual(data["skipped"], {"parse failure": 1, "binary or oversize file": 1, "oversize file": 1})

    def test_limit_and_large_repository_search(self):
        for folder in range(60):
            directory = self.root / f"segment_{folder:02}"
            directory.mkdir()
            for n in range(60):
                (directory / f"source_{n:02}.py").touch()
        self.put("zzz/unique.py", "def classifyPaymentStatus(): pass\n")
        capped = index(self.root, limit=3)
        self.assertTrue(capped["truncated"])
        self.assertEqual(len(capped["files"]), 3)
        data = index(self.root)
        self.assertFalse(data["truncated"])
        self.assertEqual(len(data["files"]), 3601)
        self.assertEqual(search(data, "classify payment status")[0]["path"], "zzz/unique.py")
        self.assertEqual(search(data, "vuvuvu"), [])

    def test_exact_qualified_identifier_ranks_ahead_of_overlapping_terms(self):
        self.put("a_sql_collect.py", "def sql_collect(): pass")
        self.put("b.py", "def collect_sql(): pass")
        self.assertEqual(search(index(self.root), "collect_sql")[0]["path"], "b.py")

    def test_deep_source_paths(self):
        deep = filesystem_path(self.root / "deep")
        self.addCleanup(shutil.rmtree, deep)
        relative = "/".join(["package" * 5] * 8 + ["target.py"])
        target = deep / relative
        target.parent.mkdir(parents=True)
        target.write_text("def distant_symbol(): pass", encoding="utf-8")
        result = index(self.root)
        self.assertEqual(search(result, "distant_symbol")[0]["path"], "deep/" + relative)

    def test_folder_neighborhood_counts_cross_folder_imports(self):
        self.put("main.py", "from pkg import worker, helper")
        self.put("pkg/worker.py", "from . import helper\nfrom services import net")
        self.put("pkg/helper.py", "")
        self.put("services/net.py", "")
        folders = folder_index(index(self.root))
        graph = folder_neighborhood(folders, ".", depth=2, direction="Imports")
        self.assertCountEqual(graph["edges"], [(".", "pkg", 2), ("pkg", "services", 1)])
        self.assertEqual(folders["by_path"]["pkg"], "pkg/worker.py")
        self.assertEqual([node["subtitle"] for node in graph["nodes"] if node["path"] == "pkg"], ["2 files"])
        incoming = folder_neighborhood(folders, "services", direction="Imported by")
        self.assertEqual(incoming["edges"], [("pkg", "services", 1)])

    def test_neighborhood_depth_direction_and_cycle(self):
        self.put("a.py", "import b")
        self.put("b.py", "import c")
        self.put("c.py", "import a")
        self.put("d.py", "import b")
        data = index(self.root)
        imported = neighborhood(data, "b.py", direction="Imported by")
        self.assertEqual({node["path"] for node in imported["nodes"]}, {"b.py", "a.py", "d.py"})
        outgoing = neighborhood(data, "b.py", direction="Imports", depth=2)
        self.assertEqual({node["path"] for node in outgoing["nodes"]}, {"b.py", "c.py", "a.py"})
        self.assertIn(("a.py", "b.py"), outgoing["edges"])
        both = neighborhood(data, "a.py", direction="Both", depth=2)
        sibling = next(node for node in both["nodes"] if node["path"] == "d.py")
        self.assertEqual((sibling["layer"], sibling["hops"]), (0, 2))
        self.assertTrue(neighborhood(data, "b.py", limit=2)["clipped"])

    def test_agent_validates_ids_and_initial_view(self):
        self.put("main.py", "def launch(): pass")
        self.put("launch.py", "def run(): pass")
        data = index(self.root)
        with patch("repo_agent.ask", return_value=({"ids": [1, 0], "view": "source"}, {"seconds": .4})):
            result = explore(data, "launch")
        self.assertEqual(result["paths"], ["main.py", "launch.py"])
        self.assertEqual(result["view"], "source")
        self.assertEqual(result["source"], "model")
        for ids in ([False], [-1], [2], [1, 1], "1", []):
            with self.subTest(ids=ids), patch("repo_agent.ask", return_value=({"ids": ids, "view": "source"}, {})):
                result = explore(data, "launch")
                self.assertEqual(result["source"], "lexical")
                self.assertIn("reason", result)

    def test_empty_matches_do_not_call_model(self):
        self.put("a.py", "print(1)")
        with patch("repo_agent.ask") as ask:
            self.assertEqual(explore(index(self.root), "unfindable")["paths"], [])
        ask.assert_not_called()

    def test_local_and_rejected_remote(self):
        self.put("a.py", "")
        name, result = load_repository(str(self.root))
        self.assertEqual(name, self.root.name)
        self.assertIn("a.py", result["by_path"])
        for url in ("", "http://github.com/a/b", "https://github.com.example/a/b",
                    "https://github.com/a/b/tree/main", "https://github.com/a/.."):
            with self.subTest(url=url), self.assertRaises(ValueError):
                load_repository(url, remote=True)


if __name__ == "__main__":
    unittest.main()
