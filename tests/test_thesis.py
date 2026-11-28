"""The thesis: the rule engine decides coverage; the model can only explain.

Each test would fail if the model could influence a verdict or a stored decision.
"""
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import app
import llm


class ThesisTest(unittest.TestCase):
    def setUp(self):
        llm._cache.clear()
        llm._calls.clear()
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        for target in (patch.object(app, "DB", Path(temporary.name) / "test.sqlite"), patch.object(app, "REPLAY", app.load_replay(), create=True)):
            target.start()
            self.addCleanup(target.stop)
        app.init_db()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def post(self, path, payload):
        request = Request(self.base + path, json.dumps(payload).encode(), {"Content-Type": "application/json"})
        try:
            with urlopen(request, timeout=10) as response:
                return response.status, json.loads(response.read())
        except HTTPError as error:
            return error.code, json.loads(error.read())

    def test_a_model_that_contradicts_the_rule_engine_is_rejected_and_the_verdict_is_unchanged(self):
        lies = {"A2210": "A2210 is not covered by this recall.", "A2401": "A2401 is covered by this recall."}
        for serial, lie in lies.items():
            with self.subTest(serial=serial):
                before = self.post("/api/demo", {"serial": serial})[1]["expansion"]["status"]
                with patch.object(llm, "chat", return_value=lie):
                    status, body = self.post("/api/explain", {"demo": True, "serial": serial})
                after = self.post("/api/demo", {"serial": serial})[1]["expansion"]["status"]
                self.assertEqual(status, 503)
                self.assertNotIn("explanation", body)
                self.assertEqual(before, after)
        self.assertEqual(self.post("/api/demo", {"serial": "A2210"})[1]["expansion"]["status"], "covered")
        self.assertEqual(self.post("/api/demo", {"serial": "A2401"})[1]["expansion"]["status"], "outside_serial")

    def test_a_model_that_invents_a_serial_range_is_rejected_and_nothing_is_stored(self):
        with patch.object(llm, "chat", return_value="A2210 is covered; the real range is A2001 to A2999."):
            status, _ = self.post("/api/explain", {"demo": True, "serial": "A2210"})
        self.assertEqual(status, 503)
        with app.database() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM explanations").fetchone()[0], 0)

    def test_alerts_and_state_never_depend_on_the_model(self):
        with patch.object(llm, "chat", side_effect=AssertionError("the model must not be consulted")):
            self.assertEqual(self.post("/api/demo", {"serial": "A2210"})[0], 200)
            self.assertEqual(self.post("/api/check", {"model": "EFMIS121", "serial": "A2210", "current": True})[0], 200)
            self.assertTrue(app.historical_notification()["title"])


class SchedulerTest(unittest.TestCase):
    def test_tick_refreshes_then_delivers_and_survives_failures(self):
        with patch.object(app, "refresh_feed", side_effect=OSError("offline")) as refresh, \
             patch.object(app.watch_push, "dispatch", side_effect=RuntimeError("push service down")) as dispatch:
            app.scheduled_tick()
        refresh.assert_called_once_with(app.SCHEDULED_REFRESH_INTERVAL)
        dispatch.assert_called_once()

    def test_loop_runs_until_stopped(self):
        stop = threading.Event()
        calls = []

        def tick():
            calls.append(1)
            if len(calls) == 2:
                stop.set()

        with patch.object(app, "scheduled_tick", tick):
            worker = threading.Thread(target=app.run_scheduler, args=(stop, 0.01))
            worker.start()
            worker.join(timeout=5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
