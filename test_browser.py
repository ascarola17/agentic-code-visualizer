"""Chromium tests of the Streamlit UI and its iframe components."""
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener
from urllib.parse import urlsplit

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:
    sync_playwright = None

ROOT = Path(__file__).resolve().parent


class FixtureModel(BaseHTTPRequestHandler):
    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        context = json.loads(payload["messages"][1]["content"])
        mode = context.get("question", "")
        if "unavailable" in mode:
            self.send_error(503)
            return
        if "files" in context:
            chosen = next((file["id"] for file in context["files"] if file["path"] == "main.py"), 0)
            if "agent loop" in mode and context["step"] == 1:
                decision = {"action": "search", "query": "welcome"}
            elif "agent loop" in mode and context["step"] == 2:
                target = next(file["id"] for file in context["files"] if file["path"] == "helpers.py")
                decision = {"action": "inspect", "id": target}
            else:
                if "agent loop" in mode:
                    chosen = next(file["id"] for file in context["files"] if file["path"] == "helpers.py")
                decision = {"action": "finish", "ids": [chosen], "view": "dependencies"}
        else:
            decision = {"view": "array"}
        response = json.dumps({"message": {"content": json.dumps(decision)}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(response)))
        self.end_headers()
        self.wfile.write(response)

    def log_message(self, *_):
        pass


def free_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


@unittest.skipIf(sync_playwright is None, "Install requirements-test.txt for Chromium tests")
class BrowserTests(unittest.TestCase):
    engine = "chromium"

    def start_fixture(self):
        temp = tempfile.TemporaryDirectory(prefix="codelens-test-")
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        self.repo = self.temp / "fixture"
        self.repo.mkdir()
        (self.repo / "main.py").write_text("from helpers import welcome\nprint(welcome('Ada'))\n", encoding="utf-8")
        (self.repo / "helpers.py").write_text(
            "from values import GREETING\n\ndef welcome(name):\n    return GREETING + name\n", encoding="utf-8")
        (self.repo / "values.py").write_text("GREETING = 'Hi '\n", encoding="utf-8")
        self.live = os.getenv("CODELENS_BROWSER_LIVE") == "1"
        model_server = ThreadingHTTPServer(("127.0.0.1", 0), FixtureModel)
        self.addCleanup(model_server.server_close)
        threading.Thread(target=model_server.serve_forever, daemon=True).start()
        self.addCleanup(model_server.shutdown)
        env = {**os.environ}
        if not self.live:
            env |= {"OLLAMA_URL": f"http://127.0.0.1:{model_server.server_port}", "OLLAMA_TIMEOUT": "3"}
        local_port = free_port()
        self.base = f"http://127.0.0.1:{local_port}"
        log_path = self.temp / "streamlit.log"
        with log_path.open("wb") as log:
            process = subprocess.Popen(
                [sys.executable, "-m", "streamlit", "run", "dashboard.py", "--server.port", str(local_port),
                 "--server.headless", "true"], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
        self.addCleanup(self.stop, process)
        opener = build_opener(ProxyHandler({}))
        for _ in range(100):
            try:
                with opener.open(self.base + "/_stcore/health", timeout=.5) as health:
                    if health.read() == b"ok":
                        break
            except (URLError, TimeoutError):
                if process.poll() is not None:
                    raise RuntimeError(log_path.read_text(errors="replace"))
                time.sleep(.1)
        else:
            raise RuntimeError("Streamlit did not become healthy.")
        driver = sync_playwright().start()
        self.addCleanup(driver.stop)
        try:
            self.browser = getattr(driver, self.engine).launch()
        except Exception as exc:
            raise unittest.SkipTest(f"Run `python -m playwright install {self.engine}` for these tests.") from exc
        self.addCleanup(self.browser.close)

    @staticmethod
    def stop(process):
        process.terminate()
        process.wait(timeout=15)

    def setUp(self):
        # A fresh server and browser avoid leaking websocket or session state between workflows.
        self.start_fixture()
        self.context = self.browser.new_context(viewport={"width": 1440, "height": 1100})
        self.addCleanup(self.context.close)
        self.page = self.context.new_page()
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        # Public repo cloning is server-side. Do not wait for unrelated external browser assets.
        self.context.route("**/*", lambda route: route.continue_()
                           if urlsplit(route.request.url).hostname in {"127.0.0.1", "localhost"} else route.abort())
        self.page.goto(self.base, wait_until="commit")

    def tearDown(self):
        self.assertEqual(self.errors, [])

    def load_fixture(self, path=None):
        self.page.get_by_role("textbox", name="Directory or GitHub URL").fill(str(path or self.repo))
        self.page.get_by_role("button", name="Index repository").click()

    def graph(self):
        return self.page.frame_locator('iframe[title="ui.codelens_canvas"]')

    def playback(self):
        return self.graph()

    def settled_transform(self, viewport):
        """Read the graph's position once its frame has stopped resizing, as when a scrollbar appears."""
        value = viewport.get_attribute("transform")
        for _ in range(20):
            self.page.wait_for_timeout(150)
            latest = viewport.get_attribute("transform")
            if latest == value:
                break
            value = latest
        return value

    def expect_frame_height(self):
        """The component's frame must take up room. Content inside a frame of no height is invisible."""
        self.page.wait_for_function(
            """() => { const frame = document.querySelector('iframe[title="ui.codelens_canvas"]');
                       return frame && frame.getBoundingClientRect().height > 200; }""", timeout=10_000)

    def test_every_view_draws_in_a_frame_with_height(self):
        self.load_fixture()
        self.page.get_by_role("button", name="helpers.py", exact=True).click()
        graph = self.graph()
        expect(graph.get_by_role("button", name="main.py", exact=True)).to_be_visible()
        self.expect_frame_height()
        expect(graph.locator(".edge[marker-end]")).to_have_count(2)
        self.page.get_by_text("Walkthrough", exact=True).click()
        expect(graph.locator(".walk-step")).to_contain_text("1 of 3 files")
        self.expect_frame_height()
        self.page.get_by_text("Folders", exact=True).click()
        expect(graph.get_by_role("button", name="Repository root")).to_be_visible()
        self.expect_frame_height()
        self.page.get_by_role("link", name="Execution").click()
        self.page.get_by_role("button", name="Run trace").click()
        expect(self.playback().get_by_role("button", name="Restart")).to_be_visible()
        self.expect_frame_height()

    def test_failed_draw_shows_a_message_in_the_panel(self):
        self.load_fixture()
        self.page.get_by_role("button", name="helpers.py", exact=True).click()
        expect(self.graph().get_by_role("button", name="main.py", exact=True)).to_be_visible()
        element = self.page.locator('iframe[title="ui.codelens_canvas"]')
        frame = element.element_handle().content_frame()
        # Streamlit soon sends the real graph again, so the frame records the message when it appears.
        frame.evaluate(
            """() => new MutationObserver(() => {
                   const alert = document.querySelector('[role="alert"]');
                   if (alert) window.sawMessage = alert.textContent;
               }).observe(document.querySelector("#canvas"), {childList: true, subtree: true})""")
        element.evaluate(
            """frame => frame.contentWindow.postMessage(
                   {type: "streamlit:render", args: {kind: "graph", focus: "missing.py", graph: null}}, "*")""")
        frame.wait_for_function("() => (window.sawMessage || '').includes('This view could not be drawn.')")
        self.expect_frame_height()

    def test_repository_graph_selection_zoom_depth_and_source(self):
        self.load_fixture()
        expect(self.page.get_by_role("heading", name="fixture")).to_be_visible()
        q = self.page.get_by_role("textbox", name="Find files or ask about the code")
        q.fill("main.py")
        self.page.get_by_role("button", name="Find files").click()
        expect(self.page.get_by_text("Weighted lexical search", exact=True)).to_be_visible()
        expect(self.page.get_by_role("radio", name="Symbols")).to_be_checked()
        self.page.get_by_text("Dependencies", exact=True).click()
        graph = self.graph()
        expect(graph.get_by_role("button", name="main.py", exact=True)).to_have_attribute("aria-pressed", "true")
        expect(graph.get_by_role("button", name="helpers.py", exact=True)).to_be_visible()
        viewport = graph.locator("svg.graph > g")
        before = self.settled_transform(viewport)
        graph.get_by_role("button", name="Zoom in").click()
        self.assertNotEqual(viewport.get_attribute("transform"), before)
        graph.get_by_role("button", name="Reset view").click()
        expect(viewport).to_have_attribute("transform", before)
        self.page.get_by_role("combobox", name="Depth").click()
        self.page.get_by_role("option", name="2", exact=True).click()
        expect(graph.get_by_role("button", name="values.py", exact=True)).to_be_visible()
        graph.get_by_role("button", name="helpers.py", exact=True).press("Enter")
        expect(graph.get_by_role("button", name="helpers.py", exact=True)).to_have_attribute("aria-pressed", "true")
        expect(graph.get_by_role("button", name="values.py", exact=True)).to_be_visible()
        self.page.get_by_text("Source", exact=True).click()
        expect(self.page.get_by_text("return GREETING + name", exact=False)).to_be_visible()
        self.page.get_by_role("combobox", name="Jump to a declaration").click()
        self.page.get_by_role("option", name="welcome", exact=False).click()
        expect(self.page.get_by_role("spinbutton", name="First source line")).to_have_value("3")
        self.page.get_by_text("Symbols", exact=True).click()
        expect(self.page.get_by_test_id("stDataFrame").last).to_be_visible()

    def test_dependency_arrow_opens_import_source(self):
        self.load_fixture()
        self.page.get_by_role("button", name="helpers.py", exact=True).click()
        expect(self.page.get_by_text("Files that may be affected · 1 direct · 0 indirect")).to_be_visible()
        edge = self.graph().get_by_role("button", name="Open import from main.py to helpers.py")
        # Use the actual midpoint of the SVG path, since a curved line may miss its bounding-box center.
        point = edge.evaluate("""edge => {
            const midpoint = edge.getPointAtLength(edge.getTotalLength() / 2);
            const position = midpoint.matrixTransform(edge.getScreenCTM());
            return {x: position.x, y: position.y};
        }""")
        iframe = self.page.locator('iframe[title="ui.codelens_canvas"]').bounding_box()
        self.page.mouse.click(iframe["x"] + point["x"], iframe["y"] + point["y"])
        expect(self.page.get_by_role("radio", name="Source")).to_be_checked()
        expect(self.page.get_by_text("Import of helpers.py · line 1")).to_be_visible()
        source = self.page.get_by_role("region", name="Source of main.py")
        expect(source.locator(".cl-mark")).to_contain_text("from helpers import welcome")

    def test_folder_graph_highlights_weighted_imports_and_opens_file_graph(self):
        folder_repo = self.temp / "folders"
        for name, source in {
            "main.py": "from pkg import worker, helper",
            "pkg/worker.py": "from . import helper\nfrom services import net",
            "pkg/helper.py": "",
            "services/net.py": "",
        }.items():
            path = folder_repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(source, encoding="utf-8")
        self.load_fixture(folder_repo)
        q = self.page.get_by_role("textbox", name="Find files or ask about the code")
        q.fill("main.py")
        self.page.get_by_role("button", name="Find files").click()
        expect(self.page.get_by_role("radio", name="Symbols")).to_be_checked()
        self.page.get_by_text("Dependencies", exact=True).click()
        self.page.get_by_text("Folders", exact=True).click()
        graph = self.graph()
        pkg = graph.get_by_role("button", name="pkg", exact=True)
        expect(pkg).to_be_visible()
        viewport = graph.locator("svg.graph > g")
        before = self.settled_transform(viewport)
        graph.get_by_role("button", name="Zoom in").click()
        self.assertNotEqual(viewport.get_attribute("transform"), before)
        graph.get_by_role("button", name="Fit all").click()
        expect(viewport).to_have_attribute("transform", before)
        pkg.hover()
        expect(graph.locator(".graph-status")).to_contain_text("2 incoming")
        expect(graph.locator(".edge.incoming")).to_have_count(1)
        pkg.press("Enter")
        expect(pkg).to_have_attribute("aria-pressed", "true")
        expect(graph.get_by_role("button", name="services", exact=True)).to_be_visible()
        self.page.get_by_role("button", name="Open file graph for this folder").click()
        expect(graph.get_by_role("button", name="pkg/worker.py", exact=True)).to_have_attribute("aria-pressed", "true")

    def test_dependency_walkthrough_plays_scrubs_and_restarts(self):
        self.load_fixture()
        self.page.get_by_role("textbox", name="Find files or ask about the code").fill("main.py")
        self.page.get_by_role("button", name="Find files").click()
        expect(self.page.get_by_role("radio", name="Symbols")).to_be_checked()
        self.page.get_by_text("Dependencies", exact=True).click()
        self.page.get_by_text("Walkthrough", exact=True).click()
        graph = self.graph()
        status = graph.locator(".walk-step")
        expect(status).to_contain_text("1 of 3 files")
        expect(graph.get_by_role("button", name="values.py", exact=True)).to_be_hidden()
        graph.get_by_role("button", name="Next").click()
        expect(status).to_contain_text("Hop 1 of 2")
        expect(graph.get_by_role("button", name="helpers.py", exact=True)).to_be_visible()
        expect(graph.locator(".edge.walk-new")).to_have_count(1)
        slider = graph.get_by_role("slider", name="Dependency hop")
        slider.press("End")
        expect(graph.get_by_role("button", name="values.py", exact=True)).to_be_visible()
        graph.get_by_role("button", name="Restart").click()
        expect(status).to_contain_text("1 of 3 files")
        # Play rests on each hop for three seconds at 1x. The test plays at 2x to keep it short.
        speed = graph.get_by_role("combobox", name="Speed")
        expect(speed).to_have_value("1")
        speed.select_option("2")
        graph.get_by_role("button", name="Play").click()
        expect(status).to_contain_text("Hop 1 of 2")
        self.page.wait_for_timeout(1000)
        expect(status).to_contain_text("Hop 1 of 2")
        expect(status).to_contain_text("Hop 2 of 2", timeout=8000)
        expect(graph.get_by_role("button", name="Play")).to_be_visible()

    def test_qwen_route_and_fallback(self):
        self.load_fixture()
        expect(self.page.get_by_role("heading", name="Start here")).to_be_visible()
        self.page.get_by_role("button", name="helpers.py", exact=True).click()
        expect(self.graph().locator(".node.focus")).to_have_attribute("aria-label", "helpers.py")
        q = self.page.get_by_role("textbox", name="Find files or ask about the code")
        q.fill("Which imports support the main entry point?")
        self.page.get_by_role("button", name="Ask Qwen").click()
        expect(self.page.get_by_text("Qwen route", exact=False)).to_be_visible(timeout=80_000)
        if not self.live:
            expect(self.page.get_by_role("radio", name="Dependencies")).to_be_checked()
            expect(self.graph().locator(".node.focus")).to_have_attribute("aria-label", "main.py", timeout=15_000)
            q.fill("main imports unavailable")
            self.page.get_by_role("button", name="Ask Qwen").click()
            expect(self.page.get_by_text("Ollama returned HTTP 503.", exact=False)).to_be_visible()

    def test_file_navigation_replay_scrubs_and_distinguishes_model_from_source(self):
        if self.live:
            self.skipTest("Uses fixture model and forced fallback")
        self.load_fixture()
        # The file views follow the overview, so a file is opened from it first.
        expect(self.page.get_by_role("heading", name="Start here")).to_be_visible()
        self.page.get_by_role("button", name="helpers.py", exact=True).click()
        self.page.get_by_text("Replay", exact=True).click()
        expect(self.page.get_by_text("Use Find files or Ask Qwen", exact=False)).to_be_visible()
        q = self.page.get_by_role("textbox", name="Find files or ask about the code")
        q.fill("Which imports support the main entry point?")
        self.page.get_by_role("button", name="Ask Qwen").click()
        expect(self.page.get_by_text("Qwen route", exact=False)).to_be_visible()
        self.page.get_by_text("Replay", exact=True).click()
        replay = self.graph()
        expect(replay.locator(".nav-path")).to_have_text("main.py")
        expect(replay.get_by_role("button", name="Back")).to_be_disabled()
        replay.get_by_role("button", name="Next").click()
        expect(replay.get_by_role("heading", name="Included in Qwen request")).to_be_visible()
        expect(replay.get_by_text("Not read or executed by Qwen", exact=False)).to_be_visible()
        expect(replay.locator(".nav-listing")).to_contain_text("from helpers import welcome")
        replay.get_by_role("slider", name="Navigation step").press("End")
        expect(replay.get_by_role("heading", name="Opened first")).to_be_visible()
        replay.get_by_role("button", name="Restart").click()
        replay.get_by_role("button", name="Play").click()
        expect(replay.get_by_role("heading", name="Opened first")).to_be_visible(timeout=7000)
        expect(replay.get_by_role("button", name="Play")).to_be_visible()

        self.page.get_by_role("combobox", name="Focus file").click()
        self.page.get_by_role("option", name="helpers.py", exact=True).click()
        expect(replay.locator(".nav-path")).to_have_text("helpers.py")
        expect(replay.locator(".nav-listing .anchor")).to_contain_text("def welcome(name)")
        replay.get_by_role("button", name="Result").click()
        expect(replay.get_by_role("heading", name="Not on the returned route")).to_be_visible()

        q.fill("main imports unavailable")
        self.page.get_by_role("button", name="Ask Qwen").click()
        expect(self.page.get_by_text("Ollama returned HTTP 503.", exact=False)).to_be_visible()
        self.page.get_by_text("Replay", exact=True).click()
        replay.get_by_role("button", name="Result").click()
        expect(replay.get_by_text("Weighted search fallback selected", exact=False)).to_be_visible()

    def test_agent_loop_replays_real_search_and_inspection_steps(self):
        if self.live:
            self.skipTest("Uses fixture model for deterministic tool calls")
        self.load_fixture()
        self.page.get_by_role("textbox", name="Find files or ask about the code").fill("main agent loop")
        self.page.get_by_role("button", name="Ask Qwen").click()
        expect(self.page.get_by_text("Qwen route", exact=False)).to_be_visible()
        self.page.get_by_text("Replay", exact=True).click()
        replay = self.graph()
        expect(replay.locator(".nav-path")).to_have_text("helpers.py")
        replay.get_by_role("button", name="Search 1").click()
        expect(replay.get_by_role("heading", name="Qwen refined the search")).to_be_visible()
        replay.get_by_role("button", name="Inspect 2").click()
        expect(replay.get_by_role("heading", name="Qwen requested this source window")).to_be_visible()
        expect(replay.get_by_text("it did not execute it", exact=False)).to_be_visible()
        replay.get_by_role("button", name="Result").click()
        expect(replay.get_by_role("heading", name="Opened first")).to_be_visible()
        expect(replay.get_by_role("button", name="Open inspected lines")).to_have_count(0)

        self.page.get_by_role("combobox", name="Focus file").click()
        self.page.get_by_role("option", name="main.py", exact=True).click()
        expect(replay.locator(".nav-path")).to_have_text("main.py")
        replay.get_by_role("button", name="Inspect 2").click()
        expect(replay.get_by_role("heading", name="Qwen inspected another file")).to_be_visible()
        expect(replay.locator(".nav-inspected-path")).to_have_text("helpers.py")
        expect(replay.locator(".nav-line.inspected > span")).to_have_text(["1", "2", "3", "4"])
        replay.get_by_role("button", name="Open inspected lines").click()
        expect(self.page.get_by_role("radio", name="Source")).to_be_checked()
        expect(self.page.get_by_text("Qwen inspected lines 1–4 in this file.")).to_be_visible()
        source = self.page.get_by_role("region", name="Source of helpers.py")
        expect(source.locator(".cl-mark > span")).to_have_text(["1", "2", "3", "4"])

        self.page.get_by_text("Replay", exact=True).click()
        expect(replay.get_by_role("button", name="Back")).to_be_disabled()

    def test_execution_play_seek_restart_and_trace_error(self):
        self.page.get_by_role("link", name="Execution").click()
        expect(self.page.get_by_role("heading", name="Step through Python")).to_be_visible()
        self.page.get_by_text("Let Qwen recommend a view", exact=True).click()
        self.page.get_by_role("button", name="Run trace").click()
        playback = self.playback()
        expect(playback.get_by_role("button", name="Back")).to_be_disabled(timeout=80_000)
        expect(playback.get_by_role("combobox", name="View")).to_have_value("array")
        expect(playback.locator(".terminal")).to_have_text("No output yet")
        playback.get_by_role("button", name="Next").click()
        expect(playback.locator(".step-counter")).to_contain_text("2 /")
        seek = playback.get_by_role("slider", name="Execution step")
        seek.press("ArrowRight")
        expect(playback.locator(".array-cell.changed")).to_have_count(3)
        expect(playback.locator(".code-line.active")).to_contain_text("total = 0")
        seek.press("End")
        expect(playback.locator(".terminal")).to_contain_text("12")
        expect(playback.get_by_role("button", name="Next")).to_be_disabled()
        playback.get_by_role("button", name="Restart").click()
        playback.get_by_role("combobox", name="Speed").select_option("4")
        playback.get_by_role("button", name="Play").click()
        expect(playback.locator(".terminal")).to_contain_text("12", timeout=10_000)
        expect(playback.get_by_role("button", name="Play")).to_be_visible()
        self.page.get_by_role("textbox", name="Python snippet").fill("def broken(")
        self.page.get_by_role("button", name="Run trace").click()
        expect(self.page.get_by_text("SyntaxError:", exact=False)).to_be_visible()
        expect(self.page.get_by_text("No execution events were captured.", exact=True)).to_be_visible()

    def test_recursive_call_tree_follows_the_recorded_trace(self):
        self.page.get_by_role("link", name="Execution").click()
        self.page.get_by_role("combobox", name="Classroom example").click()
        self.page.get_by_role("option", name="Recursive factorial").click()
        self.page.get_by_role("button", name="Run trace").click()
        playback = self.playback()
        playback.get_by_role("combobox", name="View").select_option("tree")
        expect(playback.locator(".call-node.active")).to_contain_text("<module>")
        slider = playback.get_by_role("slider", name="Execution step")
        slider.press("End")
        expect(playback.locator(".call-tree .call-node")).to_have_count(5)
        expect(playback.locator(".call-tree > li > ul > li > .call-node")).to_contain_text("factorial")
        expect(playback.locator(".terminal")).to_contain_text("24")
        slider.press("Home")
        expect(playback.locator(".call-tree .call-node")).to_have_count(1)

    def test_repository_replacement_and_mobile(self):
        self.page.set_viewport_size({"width":390, "height":844})
        self.load_fixture()
        expect(self.page.get_by_role("heading", name="fixture")).to_be_visible()
        q = self.page.get_by_role("textbox", name="Find files or ask about the code")
        q.fill("main")
        self.page.get_by_role("button", name="Find files").click()
        new = self.temp / "replacement"
        new.mkdir(exist_ok=True)
        (new / "fresh.py").write_text("def refresh(): pass", encoding="utf-8")
        self.load_fixture(new)
        expect(self.page.get_by_role("heading", name="replacement")).to_be_visible()
        expect(q).to_have_value("")
        expect(self.graph().get_by_role("button", name="fresh.py")).to_be_visible()
        self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth <= innerWidth + 2"))

    @unittest.skipUnless(os.getenv("CODELENS_DJANGO_PATH"), "Set CODELENS_DJANGO_PATH for the pinned large repo")
    def test_large_repo_in_browser(self):
        self.load_fixture(os.environ["CODELENS_DJANGO_PATH"])
        expect(self.page.get_by_text("2,864", exact=True)).to_be_visible(timeout=75_000)
        self.page.get_by_role("textbox", name="Find files or ask about the code").fill("collect_sql")
        self.page.get_by_role("button", name="Find files").click()
        expect(self.page.get_by_text("Weighted lexical search", exact=True)).to_be_visible(timeout=25_000)
        expect(self.page.get_by_role("radio", name="Symbols")).to_be_checked()
        self.page.get_by_text("Dependencies", exact=True).click()
        graph = self.graph()
        loader = "django/db/migrations/loader.py"
        expect(graph.get_by_role("button", name=loader, exact=True)).to_have_attribute("aria-pressed", "true")
        expect(self.page.get_by_text("12 direct · 1,975 indirect importers")).to_be_visible()
        target = "django/db/migrations/recorder.py"
        graph.get_by_role("button", name=f"Open import from {loader} to {target}", exact=True).press("Enter")
        source = self.page.get_by_role("region", name=f"Source of {loader}")
        expect(source.locator(".cl-mark")).to_contain_text("from django.db.migrations.recorder import MigrationRecorder")

    @unittest.skipUnless(os.getenv("CODELENS_REMOTE_BROWSER"), "Set CODELENS_REMOTE_BROWSER to exercise GitHub")
    def test_public_github_checkout(self):
        self.page.get_by_role("combobox", name="Repository source").click()
        self.page.get_by_text("Public GitHub URL", exact=True).click()
        self.load_fixture("https://github.com/pallets/click")
        expect(self.page.get_by_role("heading", name="click", exact=True)).to_be_visible(timeout=75_000)
        self.page.get_by_role("textbox", name="Find files or ask about the code").fill("make_pass_decorator")
        self.page.get_by_role("button", name="Find files").click()
        expect(self.page.get_by_text("Weighted lexical search", exact=True)).to_be_visible()
        expect(self.page.get_by_role("radio", name="Symbols")).to_be_checked()
        self.page.get_by_text("Dependencies", exact=True).click()
        expect(self.graph().get_by_role("button", name="src/click/decorators.py", exact=True)).to_have_attribute("aria-pressed", "true")


class WebKitTests(BrowserTests):
    """The same checks in WebKit, the engine behind Safari."""
    engine = "webkit"


if __name__ == "__main__":
    unittest.main()
