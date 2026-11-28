import io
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

NOTICE_TEXT = "EFMIS121 Between A2001 and A2310. Only these serial numbers are included."
NOTICE = {"id": "26199", "title": "Expands Recall", "date": "2026-01-15"}
COVERED = {"status": "covered", "reason": "within range", "evidence": "EFMIS121 · A2001–A2310"}
OUTSIDE = {"status": "outside_serial", "reason": "outside range", "evidence": "EFMIS121 · A2001–A2310"}


class GroundingTest(unittest.TestCase):
    def test_accepts_text_that_cites_only_notice_codes(self):
        text = "Your fridge EFMIS121 with A2210 is covered because the range is A2001 to A2310."
        self.assertTrue(llm.grounded(text, NOTICE_TEXT, "EFMIS121", "A2210", "covered"))

    def test_rejects_invented_serial_or_model(self):
        self.assertFalse(llm.grounded("A2999 is covered.", NOTICE_TEXT, "EFMIS121", "A2210", "covered"))
        self.assertFalse(llm.grounded("EFMIS999 is affected.", NOTICE_TEXT, "EFMIS121", "A2210", "covered"))

    def test_rejects_contradiction_links_and_length(self):
        self.assertFalse(llm.grounded("Your fridge is not covered.", NOTICE_TEXT, "EFMIS121", "A2210", "covered"))
        self.assertFalse(llm.grounded("Your fridge is covered.", NOTICE_TEXT, "EFMIS121", "A2401", "outside_serial"))
        self.assertFalse(llm.grounded("See https://evil.example now.", NOTICE_TEXT, "EFMIS121", "A2210", "covered"))
        self.assertFalse(llm.grounded("x" * 800, NOTICE_TEXT, "EFMIS121", "A2210", "covered"))

    def test_newly_covered_wording_is_allowed(self):
        text = "The July notice did not list A2210, but the January range A2001 to A2310 does."
        self.assertTrue(llm.grounded(text, NOTICE_TEXT, "EFMIS121", "A2210", "covered"))


class ExplainTest(unittest.TestCase):
    def setUp(self):
        llm._cache.clear()
        llm._calls.clear()

    def test_explain_caches_and_serves_a_grounded_reply(self):
        with patch.object(llm, "chat", return_value="A2210 is inside A2001 to A2310, so it is covered.") as chat:
            first = llm.explain(NOTICE, NOTICE_TEXT, "EFMIS121", "A2210", COVERED)
            second = llm.explain(NOTICE, NOTICE_TEXT, "EFMIS121", "A2210", COVERED)
        self.assertEqual(first, second)
        self.assertEqual(chat.call_count, 1)

    def test_ungrounded_reply_is_never_returned(self):
        with patch.object(llm, "chat", return_value="A2210 is covered, also A2777."):
            with self.assertRaises(llm.Unavailable):
                llm.explain(NOTICE, NOTICE_TEXT, "EFMIS121", "A2210", COVERED)

    def test_provider_failure_is_unavailable(self):
        with patch.object(llm, "chat", side_effect=llm.Unavailable("OSError")):
            with self.assertRaises(llm.Unavailable):
                llm.explain(NOTICE, NOTICE_TEXT, "EFMIS121", "A2401", OUTSIDE)

    def test_rate_limit(self):
        with patch.object(llm, "RATE_LIMIT", 1), patch.object(llm, "chat", return_value="A2401 is outside A2001 to A2310."):
            llm.explain(NOTICE, NOTICE_TEXT, "EFMIS121", "A2401", OUTSIDE)
            with self.assertRaises(llm.Unavailable):
                llm.explain(NOTICE, NOTICE_TEXT, "EFMIS121", "A2210", COVERED)

    def test_waits_out_a_short_rate_limit_then_succeeds(self):
        limited = HTTPError("u", 402, "Payment Required", {}, io.BytesIO(b'{"error":{"message":"Retry after 3s"}}'))
        good = io.BytesIO(json.dumps({"choices": [{"message": {"content": "OK"}}]}).encode())
        good.__enter__ = lambda self: self
        good.__exit__ = lambda *args: None
        with patch.object(llm, "urlopen", side_effect=[limited, good]), patch.object(llm.time, "sleep") as sleep:
            self.assertEqual(llm.chat([{"role": "user", "content": "x"}]), "OK")
        sleep.assert_called_once_with(4)

    def test_does_not_wait_out_a_long_rate_limit(self):
        limited = HTTPError("u", 402, "Payment Required", {}, io.BytesIO(b"Retry after 600s"))
        with patch.object(llm, "urlopen", side_effect=[limited]), patch.object(llm.time, "sleep") as sleep:
            with self.assertRaises(llm.Unavailable):
                llm.chat([{"role": "user", "content": "x"}])
        sleep.assert_not_called()

    def test_disabled(self):
        with patch.object(llm, "ENABLED", False):
            with self.assertRaises(llm.Unavailable):
                llm.explain(NOTICE, NOTICE_TEXT, "EFMIS121", "A2210", COVERED)

    def test_endpoint_forms(self):
        for base, expected in (
            ("http://localhost:11434/v1", "http://localhost:11434/v1/chat/completions"),
            ("https://text.pollinations.ai/openai", "https://text.pollinations.ai/openai"),
        ):
            with patch.object(llm, "URL", base):
                self.assertEqual(llm.endpoint(), expected)


class ExplainEndpointTest(unittest.TestCase):
    def setUp(self):
        llm._cache.clear()
        llm._calls.clear()
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        override = patch.object(app, "DB", Path(temporary.name) / "test.sqlite")
        override.start()
        self.addCleanup(override.stop)
        replay = patch.object(app, "REPLAY", app.load_replay(), create=True)
        replay.start()
        self.addCleanup(replay.stop)
        app.init_db()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def post(self, payload):
        request = Request(self.base + "/api/explain", json.dumps(payload).encode(), {"Content-Type": "application/json"})
        try:
            with urlopen(request, timeout=10) as response:
                return response.status, json.loads(response.read())
        except HTTPError as error:
            return error.code, json.loads(error.read())

    def test_demo_explanation_for_both_serials(self):
        replies = {"A2210": "A2210 sits inside A2001 to A2310, so it is covered.", "A2401": "A2401 is outside A2001 to A2310."}
        for serial, reply in replies.items():
            with patch.object(llm, "chat", return_value=reply):
                status, body = self.post({"demo": True, "serial": serial})
            self.assertEqual(status, 200)
            self.assertEqual(body["explanation"], reply)

    def test_explanation_is_stored_and_survives_a_cold_cache(self):
        with patch.object(llm, "chat", return_value="A2210 sits inside A2001 to A2310, so it is covered.") as chat:
            self.post({"demo": True, "serial": "A2210"})
            llm._cache.clear()
            status, body = self.post({"demo": True, "serial": "A2210"})
        self.assertEqual(status, 200)
        self.assertEqual(chat.call_count, 1)
        with app.database() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM explanations").fetchone()[0], 1)

    def test_warm_up_stores_both_demo_explanations(self):
        replies = iter(["A2210 sits inside A2001 to A2310, so it is covered.", "A2401 is outside A2001 to A2310."])
        with patch.object(llm, "chat", side_effect=lambda *args, **kwargs: next(replies)):
            app.warm_explanations()
        with app.database() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM explanations").fetchone()[0], 2)

    def test_requires_a_saved_label_and_rejects_other_serials(self):
        self.assertEqual(self.post({})[0], 409)
        self.assertEqual(self.post({"demo": True, "serial": "A9999"})[0], 400)

    def test_unavailable_model_returns_503_not_a_fabricated_answer(self):
        with patch.object(llm, "chat", side_effect=llm.Unavailable("OSError")):
            status, body = self.post({"demo": True, "serial": "A2210"})
        self.assertEqual(status, 503)
        self.assertNotIn("explanation", body)


if __name__ == "__main__":
    unittest.main()
