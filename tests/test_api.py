import http.client
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import server  # noqa: E402


class TestLifePlanCalendarAPI(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.data_path = Path(self.tmpdir.name) / "calendar.json"
        self._orig_data = server.PATHS.data
        self._orig_health = server.PATHS.health
        server.PATHS.data = self.data_path
        server.PATHS.health = self.data_path.with_name("health.json")
        server.ensure_data_file(self.data_path)
        self.httpd = server.ReusableThreadingHTTPServer(("127.0.0.1", 0), server.LifePlanHandler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.port}"

    def tearDown(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        server.PATHS.data = self._orig_data
        server.PATHS.health = self._orig_health
        self.tmpdir.cleanup()

    def _req(self, path: str, method: str = "GET", body: dict | None = None) -> tuple[int, dict]:
        data = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Content-Type": "application/json"} if data is not None else {}
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request(method, path, body=data, headers=headers)
            resp = conn.getresponse()
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw)
        finally:
            conn.close()

    def test_auto_init_shifts_anchor_date_to_today(self) -> None:
        self.assertTrue(self.data_path.exists())
        raw = json.loads(self.data_path.read_text(encoding="utf-8"))
        self.assertNotIn("anchor_date", raw)
        today_s = server.today_msk_str()
        dates = {t["date"] for t in raw["tasks"]}
        self.assertIn(today_s, dates)

    def test_health_and_data_endpoints(self) -> None:
        code, health = self._req("/api/health")
        self.assertEqual(code, 200)
        self.assertEqual(health["status"], "ok")
        self.assertGreaterEqual(health["tasks_count"], 10)

        code, payload = self._req("/api/data")
        self.assertEqual(code, 200)
        self.assertIn("goals", payload)
        self.assertIn("stats", payload)
        self.assertIn("reference", payload)

    def test_crud_close_comment_and_followup_chain(self) -> None:
        today_s = server.today_msk_str()
        code, created = self._req(
            "/api/tasks",
            "POST",
            {
                "date": today_s,
                "title": "Позвонить подрядчику",
                "goal_id": "G01",
                "category": "critical",
                "urgent": True,
                "note": "Уточнить смету",
            },
        )
        self.assertEqual(code, 201)
        task_id = created["task"]["id"]

        # Close with close_comment
        code, patched = self._req(
            f"/api/tasks/{task_id}",
            "PATCH",
            {"done": True, "close_comment": "Согласовали смету на вторник"},
        )
        self.assertEqual(code, 200)
        self.assertTrue(patched["task"]["done"])
        self.assertEqual(patched["task"]["close_comment"], "Согласовали смету на вторник")
        self.assertIsNotNone(patched["task"]["completed_at"])

        # Uncheck must preserve close_comment
        code, unchecked = self._req(f"/api/tasks/{task_id}", "PATCH", {"done": False})
        self.assertEqual(code, 200)
        self.assertFalse(unchecked["task"]["done"])
        self.assertIsNone(unchecked["task"]["completed_at"])
        self.assertEqual(unchecked["task"]["close_comment"], "Согласовали смету на вторник")

        # Re-close and create linked follow-up
        self._req(f"/api/tasks/{task_id}", "PATCH", {"done": True})
        code, child = self._req(
            "/api/tasks",
            "POST",
            {
                "date": today_s,
                "title": "Проверить договор",
                "parent_id": task_id,
            },
        )
        self.assertEqual(code, 201)
        self.assertEqual(child["task"]["parent_id"], task_id)
        self.assertEqual(child["task"]["goal_id"], "G01")

        # Review summary should include close_comment
        code, summary = self._req("/api/review-summary")
        self.assertEqual(code, 200)
        self.assertIn("Итоги закрытых дел (14 дн.):", summary["summary_text"])
        self.assertIn("Согласовали смету на вторник", summary["summary_text"])

        # Delete created tasks
        code, deleted = self._req(f"/api/tasks/{child['task']['id']}", "DELETE")
        self.assertEqual(code, 200)
        self.assertEqual(deleted["deleted"], child["task"]["id"])

    def test_reschedule_and_carry_overdue(self) -> None:
        today_s = server.today_msk_str()
        code, created = self._req(
            "/api/tasks",
            "POST",
            {"date": "2020-01-01", "title": "Просроченная задача"},
        )
        self.assertEqual(code, 201)
        tid = created["task"]["id"]

        code, carried = self._req("/api/tasks/carry-overdue", "POST", {"target_date": today_s})
        self.assertEqual(code, 200)
        self.assertGreaterEqual(carried["moved"], 1)

        _, payload = self._req("/api/data")
        moved_task = next(t for t in payload["tasks"] if t["id"] == tid)
        self.assertEqual(moved_task["date"], today_s)
        self.assertGreaterEqual(moved_task["moved_count"], 1)


if __name__ == "__main__":
    unittest.main()
