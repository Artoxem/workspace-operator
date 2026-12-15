"""Tests for the browser approval page (no Google calls)."""

import io
import logging
import os
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from mcp.server import Server
from starlette.testclient import TestClient

from workspace_operator.approval_browser import REEXEC_ENV, source_signature, watch
from workspace_operator.approvals import ApprovalError, ApprovalStore
from workspace_operator.config import Config
from workspace_operator.http_transport import HttpOptions, build_asgi_app
from workspace_operator.server import create_server


class ApprovalPageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        config = Config(
            client_secrets_file="x",
            token_file="x",
            backup_dir="x",
            log_file=None,
            mcp_auth_token="t",
            scopes=[],
            approval_dir=self.tmp.name,
        )
        self.store = ApprovalStore(config)
        self.record = self.store.request("calendar_delete", None, {"event_id": "e1"})
        app = build_asgi_app(
            Server("test"),
            HttpOptions(tokens={"default": "t"}),
            "test",
            approval_store=self.store,
            approval_url="http://127.0.0.1:8765",
        )
        self.client = TestClient(app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def _k(self):
        # The human obtains the secret through the link; rotating mints a fresh one.
        link = self.store.human_link(self.record["id"], "http://127.0.0.1:8765")
        return link.split("?k=", 1)[1]

    def test_page_shows_summary_and_approves(self):
        rid, k = self.record["id"], self._k()
        page = self.client.get(f"/approvals/{rid}?k={k}")
        self.assertEqual(page.status_code, 200)
        self.assertIn("calendar_delete", page.text)
        self.assertIn("approve", page.text.lower())
        self.assertEqual(page.headers["referrer-policy"], "no-referrer")

        response = self.client.post(f"/approvals/{rid}/approve", data={"k": k}, follow_redirects=False)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(self.store.get(rid)["status"], "approved")

    def test_page_denies(self):
        rid = self.record["id"]
        self.client.post(f"/approvals/{rid}/deny", data={"k": self._k()}, follow_redirects=False)
        self.assertEqual(self.store.get(rid)["status"], "denied")

    def test_page_without_secret_is_hidden(self):
        rid = self.record["id"]
        self.assertEqual(self.client.get(f"/approvals/{rid}").status_code, 404)
        self.assertEqual(self.client.get(f"/approvals/{rid}?k=wrong").status_code, 404)

    def test_post_without_secret_is_rejected(self):
        rid = self.record["id"]
        for data in ({}, {"k": "wrong"}):
            response = self.client.post(f"/approvals/{rid}/approve", data=data, follow_redirects=False)
            self.assertEqual(response.status_code, 403)
        self.assertEqual(self.store.get(rid)["status"], "pending")

    def test_cross_origin_post_is_rejected(self):
        rid = self.record["id"]
        response = self.client.post(
            f"/approvals/{rid}/approve",
            data={"k": self._k()},
            headers={"Origin": "http://evil.example"},
            follow_redirects=False,
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.store.get(rid)["status"], "pending")

    def test_unknown_page(self):
        self.assertEqual(self.client.get("/approvals/apr_missing?k=x").status_code, 404)

    def test_secret_not_in_agent_challenge(self):
        from workspace_operator.approvals import challenge_text

        k = self._k()
        text = challenge_text(self.store.get(self.record["id"]), "http://127.0.0.1:8765")
        self.assertNotIn(k, text)

    def test_human_link_rotation_invalidates_old_link(self):
        rid = self.record["id"]
        old = self._k()
        new = self._k()
        self.assertNotEqual(old, new)
        self.assertEqual(self.client.get(f"/approvals/{rid}?k={old}").status_code, 404)
        self.assertEqual(self.client.get(f"/approvals/{rid}?k={new}").status_code, 200)

    def test_forged_status_in_file_is_rejected(self):
        import json
        from pathlib import Path

        rid = self.record["id"]
        path = Path(self.tmp.name) / f"{rid}.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["status"] = "approved"
        path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(Exception):
            self.store.get(rid)
        self.assertEqual(self.client.get(f"/approvals/{rid}?k=x").status_code, 404)


class BrowserApprovalFlowTests(unittest.TestCase):
    def test_browser_decides_the_waiting_call(self):
        for decision in ("approve", "deny"):
            with self.subTest(decision=decision), tempfile.TemporaryDirectory() as folder:
                self._exercise_browser_decision(folder, decision)

    def _exercise_browser_decision(self, folder, decision):
        config = Config(
            "x",
            "x",
            folder,
            None,
            "t",
            [],
            approval_dir=folder,
            approval_browser_wait=5,
            scope_routing=False,
            tool_profile="full",
        )
        store = ApprovalStore(config)
        client_store = ApprovalStore(config)
        app = build_asgi_app(
            create_server(config, logging.getLogger(__name__)),
            HttpOptions(tokens={"default": "t"}),
            "test",
            approval_store=store,
        )
        headers = {"Authorization": "Bearer t", "Accept": "application/json, text/event-stream"}
        with (
            mock.patch("workspace_operator.server.calendar_delete_event_handler", return_value="DELETED") as handler,
            mock.patch("workspace_operator.tool_router.prepare_review", return_value=(None, None)),
            TestClient(app, base_url="http://127.0.0.1:8765") as client,
            ThreadPoolExecutor() as pool,
        ):
            call = pool.submit(
                client.post,
                "/mcp",
                headers=headers,
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": "calendar_delete", "arguments": {"event_id": "e1"}},
                },
            )
            deadline = time.monotonic() + 3
            while not (pending := client_store.list_pending()):
                if time.monotonic() >= deadline:
                    self.fail("No pending approval appeared")
                time.sleep(0.01)
            record = pending[0]
            url = urlsplit(client_store.browser_link(record, "http://127.0.0.1:8765"))
            page = client.get(f"{url.path}?{url.query}")
            self.assertEqual(page.status_code, 200)
            self.assertIn("approve", page.text.lower())
            self.assertIn("deny", page.text.lower())
            handler.assert_not_called()  # Opening the page isn't consent.
            response = client.post(
                f"{url.path}/{decision}",
                data={"k": parse_qs(url.query)["k"][0]},
                headers={"Origin": "http://127.0.0.1:8765"},
                follow_redirects=False,
            )
            self.assertEqual(response.status_code, 303)
            answer = call.result(timeout=6)
            self.assertEqual(answer.status_code, 200)
            self.assertNotIn(parse_qs(url.query)["k"][0], answer.text)
            if decision == "approve":
                handler.assert_called_once()
                self.assertEqual(store.get(record["id"])["status"], "used")
            else:
                handler.assert_not_called()
                self.assertIn("denied", answer.text)
                self.assertEqual(store.get(record["id"])["status"], "denied")


class WatcherTests(unittest.TestCase):
    """The helper shows requests; catch-up, state and heartbeat keep it honest."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        config = Config(
            "x",
            "x",
            self.tmp.name,
            None,
            "t",
            [],
            approval_dir=self.tmp.name,
            approval_url="http://127.0.0.1:8765",
        )
        self.store = ApprovalStore(config)

    def _watch(self, **kwargs):
        # A previous helper is gone: clear its marker so the instance check passes.
        try:
            self.store.heartbeat_file.unlink()
        except OSError:
            pass
        opened = []

        def opener(link):
            opened.append(link)
            return True

        rounds = {"count": 0}

        def fake_sleep(_seconds):
            rounds["count"] += 1
            if rounds["count"] >= 3:
                raise KeyboardInterrupt

        with mock.patch("workspace_operator.approval_browser.time.sleep", side_effect=fake_sleep):
            watch(
                self.store,
                "http://127.0.0.1:8765",
                check=False,
                opener=opener,
                interval=0.01,
                **kwargs,
            )
        return opened

    def test_catch_up_opens_pending_requests(self):
        record = self.store.request("calendar_delete", None, {"event_id": "e1"})
        opened = self._watch()
        self.assertEqual(len(opened), 1)
        self.assertIn(record["id"], opened[0])
        self.assertEqual(self.store.get(record["id"])["status"], "pending")

    def test_state_file_prevents_reopening(self):
        record = self.store.request("calendar_delete", None, {"event_id": "e1"})
        self.assertEqual(len(self._watch()), 1)
        self.assertEqual(self._watch(), [])
        self.assertEqual(self.store.get(record["id"])["status"], "pending")

    def test_new_request_is_opened_once(self):
        self.assertEqual(self._watch(), [])
        record = self.store.request("calendar_delete", None, {"event_id": "e2"})
        opened = self._watch()
        self.assertEqual(len(opened), 1)
        self.assertIn(record["id"], opened[0])
        self.assertEqual(self._watch(), [])

    def test_no_catch_up_skips_pending_but_opens_new(self):
        self.store.request("calendar_delete", None, {"event_id": "old"})
        self.assertEqual(self._watch(catch_up=False), [])
        record = self.store.request("calendar_delete", None, {"event_id": "new"})
        opened = self._watch()
        self.assertEqual(len(opened), 1)
        self.assertIn(record["id"], opened[0])

    def test_helper_never_decides(self):
        record = self.store.request("calendar_delete", None, {"event_id": "e1"})
        self._watch()
        self.assertEqual(self.store.get(record["id"])["status"], "pending")
        self.assertTrue(self.store.heartbeat_fresh())

    def test_watcher_refuses_a_second_instance(self):
        self.store.touch_heartbeat()
        with self.assertRaises(ApprovalError):
            watch(self.store, "http://127.0.0.1:8765", check=False)

    def test_unreachable_page_fails_before_watching(self):
        with mock.patch(
            "workspace_operator.approval_browser.urllib.request.urlopen",
            side_effect=OSError("connection refused"),
        ):
            with self.assertRaises(ApprovalError) as caught:
                watch(self.store, "http://127.0.0.1:8765")
        self.assertIn("published port", str(caught.exception))

    def test_wait_for_server_retries_the_probe(self):
        with (
            mock.patch(
                "workspace_operator.approval_browser.probe",
                side_effect=[ApprovalError("not up"), None],
            ) as probe,
            mock.patch("workspace_operator.approval_browser.time.monotonic", return_value=0.0),
            mock.patch("workspace_operator.approval_browser.time.sleep"),
        ):
            watch(
                self.store,
                "http://127.0.0.1:8765",
                wait_for_server=5,
                once=True,
            )
        self.assertEqual(probe.call_count, 2)

    def test_watcher_writes_status_log_without_secret_links(self):
        record = self.store.request("calendar_delete", None, {"event_id": "e1"})
        log = Path(self.tmp.name) / "watch.log"
        with mock.patch("workspace_operator.approval_browser.time.sleep", side_effect=KeyboardInterrupt):
            watch(
                self.store,
                "http://127.0.0.1:8765",
                check=False,
                once=True,
                opener=lambda _link: False,
                log_file=str(log),
            )
        text = log.read_text(encoding="utf-8")
        self.assertIn(record["id"], text)
        self.assertNotIn("?k=", text)

    def test_print_only_does_not_open_a_browser(self):
        record = self.store.request("calendar_delete", None, {"event_id": "e1"})
        output = io.StringIO()
        with (
            mock.patch("workspace_operator.approval_browser.time.sleep", side_effect=KeyboardInterrupt),
            mock.patch("workspace_operator.approval_browser.webbrowser.open") as browser,
            redirect_stdout(output),
        ):
            watch(
                self.store,
                "http://127.0.0.1:8765",
                check=False,
                print_only=True,
                once=True,
            )
        browser.assert_not_called()
        self.assertIn(record["id"], output.getvalue())

    def test_watcher_rejects_an_insecure_remote_url(self):
        with self.assertRaises(ApprovalError):
            watch(mock.Mock(spec=ApprovalStore), "http://example.com")

    def test_source_signature_changes_when_code_changes(self):
        root = Path(self.tmp.name) / "package"
        root.mkdir()
        module = root / "watcher.py"
        module.write_text("value = 1\n", encoding="utf-8")
        before = source_signature(root)
        module.write_text("value = 2\n", encoding="utf-8")
        os.utime(module, ns=(before[0] + 1_000_000, before[0] + 1_000_000))
        self.assertNotEqual(before, source_signature(root))

    def test_watcher_reexecs_when_source_signature_changes(self):
        clock = iter([0.0] + [100.0] * 20)
        with (
            mock.patch(
                "workspace_operator.approval_browser.source_signature",
                side_effect=[(1, 10), (2, 20)],
            ),
            mock.patch(
                "workspace_operator.approval_browser.time.monotonic",
                side_effect=lambda: next(clock),
            ),
            mock.patch("workspace_operator.approval_browser._reexec_with_current_code") as restart,
            mock.patch(
                "workspace_operator.approval_browser.time.sleep",
                side_effect=KeyboardInterrupt,
            ),
        ):
            watch(self.store, "http://127.0.0.1:8765", check=False)
        restart.assert_called_once_with()

    def test_reexec_does_not_claim_the_instance_twice(self):
        self.store.touch_heartbeat()
        with (
            mock.patch.dict(os.environ, {REEXEC_ENV: "1"}),
            mock.patch(
                "workspace_operator.approval_browser.time.sleep",
                side_effect=KeyboardInterrupt,
            ),
        ):
            watch(
                self.store,
                "http://127.0.0.1:8765",
                check=False,
                reload_on_change=False,
            )


class HeartbeatDegradationTests(unittest.TestCase):
    """Without a live helper the server must not block the call for 45 seconds."""

    def _router(self, folder, **overrides):
        from workspace_operator.tool_router import ToolRouter

        values = dict(
            client_secrets_file="x",
            token_file="x",
            backup_dir=folder,
            log_file=None,
            mcp_auth_token="t",
            scopes=[],
            approval_dir=folder,
            approval_browser_wait=5,
            approval_helper_heartbeat=True,
        )
        values.update(overrides)
        config = Config(**values)
        router = ToolRouter.__new__(ToolRouter)
        router.config = config
        router.approvals = ApprovalStore(config)
        router.logger = logging.getLogger("test.heartbeat")
        return router

    def test_no_helper_means_no_wait(self):
        with tempfile.TemporaryDirectory() as folder:
            router = self._router(folder)
            self.assertFalse(router._browser_mode())
            router.approvals.touch_heartbeat()
            self.assertTrue(router._browser_mode())

    def test_heartbeat_flag_off_keeps_the_old_behaviour(self):
        with tempfile.TemporaryDirectory() as folder:
            router = self._router(folder, approval_helper_heartbeat=False)
            self.assertTrue(router._browser_mode())

    def test_degraded_call_logs_how_to_open_the_page_without_a_secret(self):
        with tempfile.TemporaryDirectory() as folder:
            router = self._router(folder)
            record = router.approvals.request("calendar_delete", None, {"event_id": "e1"})
            captured = []

            class Capture(logging.Handler):
                def emit(self, rec):
                    captured.append(rec.getMessage())

            handler = Capture()
            router.logger.addHandler(handler)
            router.logger.setLevel(logging.WARNING)
            try:
                router._announce_to_operator(record)
            finally:
                router.logger.removeHandler(handler)

            joined = "\n".join(captured)
            self.assertIn(record["id"], joined)
            self.assertIn("approvals open", joined)
            self.assertNotIn("/approvals/", joined)
            self.assertNotIn("?k=", joined)


if __name__ == "__main__":
    unittest.main()
