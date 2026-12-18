"""Интеграционные тесты REST API вкладок «Еда» и «Спорт»."""

from __future__ import annotations

import http.client
import json
import sys
import tempfile
import threading
import unittest
from datetime import date, timedelta
from pathlib import Path
from typing import Any

WEB_DIR = Path(__file__).resolve().parents[1]
if str(WEB_DIR) not in sys.path:
    sys.path.insert(0, str(WEB_DIR))

import health_store  # noqa: E402  (модуль приложения рядом с tests/)
import server  # noqa: E402  (модуль приложения рядом с tests/)


class HealthApiTestCase(unittest.TestCase):
    """Тесты API health.json и обратной совместимости календаря."""

    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        root = Path(self._tmpdir.name)
        self.calendar_path = root / "calendar.json"
        self.health_path = root / "health.json"
        seed_cal = {
            "version": 1,
            "timezone": "Europe/Moscow",
            "updated_at": "2026-12-15T10:00:00+03:00",
            "goals": {
                "G06": {"id": "G06", "short": "Спорт", "color": "#3FB950"},
            },
            "reference": {"finance": [], "fitness": [], "rhythm": []},
            "tasks": [],
        }
        self.calendar_path.write_text(json.dumps(seed_cal), encoding="utf-8")

        self._orig_data = server.PATHS.data
        self._orig_health = server.PATHS.health
        server.PATHS.data = self.calendar_path
        server.PATHS.health = self.health_path
        health_store.ensure_health_data(self.health_path)

        self.httpd = server.ReusableThreadingHTTPServer(("127.0.0.1", 0), server.LifePlanHandler)
        self.port = self.httpd.server_address[1]
        self._thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self._thread.start()

    def tearDown(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self._thread.join(timeout=2)
        server.PATHS.data = self._orig_data
        server.PATHS.health = self._orig_health
        self._tmpdir.cleanup()

    def _req(
        self, path: str, method: str = "GET", payload: dict[str, Any] | None = None
    ) -> tuple[int, dict[str, Any]]:
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json"} if body is not None else {}
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request(method, path, body=body, headers=headers)
            resp = conn.getresponse()
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw)
        finally:
            conn.close()

    def test_seed_and_static_routes(self) -> None:
        status, hdata = self._req("/api/health-data")
        self.assertEqual(status, 200)
        foods = hdata["health"]["foods"]
        self.assertGreaterEqual(len(foods), 10)
        self.assertTrue(any(f["id"] == "f-eggs" for f in foods))
        self.assertEqual(hdata["health"]["measurements"], [])
        self.assertEqual(hdata["health"]["workouts"], [])

        st_data, data_payload = self._req("/api/data")
        self.assertEqual(st_data, 200)
        self.assertIn("health_stats", data_payload)

        for static_path in ("/", "/static/app.js", "/static/health.js", "/static/styles.css"):
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            try:
                conn.request("GET", static_path)
                resp = conn.getresponse()
                resp.read()
                self.assertEqual(resp.status, 200)
            finally:
                conn.close()

    def test_food_logs_weighted_combo_custom_and_delete(self) -> None:
        today = health_store.today_msk_str()
        # Продукт с весов: курица филе готовое (165/31/3.6/0 на 100 г), 200 г -> 330 ккал / 62 г
        st, res = self._req(
            "/api/food-logs",
            method="POST",
            payload={"date": today, "food_id": "f-chicken-cooked", "grams": 200},
        )
        self.assertEqual(st, 201)
        log = res["logs"][0]
        self.assertEqual(log["kcal"], 330)
        self.assertEqual(log["protein"], 62.0)

        # Комбо из 4 позиций
        st_c, res_c = self._req(
            "/api/food-logs",
            method="POST",
            payload={"date": today, "combo_id": "c-eggs-salad"},
        )
        self.assertEqual(st_c, 201)
        self.assertEqual(len(res_c["logs"]), 4)

        # Ручной ввод
        st_m, res_m = self._req(
            "/api/food-logs",
            method="POST",
            payload={"date": today, "name": "Домашний суп", "kcal": 250, "protein": 15},
        )
        self.assertEqual(st_m, 201)
        custom_log_id = res_m["logs"][0]["id"]

        # Удаление
        st_del, _ = self._req(f"/api/food-logs/{custom_log_id}", method="DELETE")
        self.assertEqual(st_del, 200)
        st_404, _ = self._req(f"/api/food-logs/{custom_log_id}", method="DELETE")
        self.assertEqual(st_404, 404)

    def test_foods_catalog_crud_and_validation(self) -> None:
        st, res = self._req(
            "/api/foods",
            method="POST",
            payload={
                "name": "Индейка запечённая",
                "group": "protein",
                "kcal_100": 140,
                "protein_100": 28,
                "default_grams": 160,
            },
        )
        self.assertEqual(st, 201)
        fid = res["food"]["id"]
        self.assertTrue(res["food"]["custom"])

        st_bad, _ = self._req("/api/foods", method="POST", payload={"name": "", "kcal_100": 100})
        self.assertEqual(st_bad, 400)

        st_del, _ = self._req(f"/api/foods/{fid}", method="DELETE")
        self.assertEqual(st_del, 200)

    def test_workouts_and_measurements(self) -> None:
        today = health_store.today_msk_str()
        # Силовая с записью результата
        st_w, res_w = self._req(
            "/api/workouts",
            method="POST",
            payload={
                "date": today,
                "kind": "strength",
                "template_id": "wt-b",
                "title": "Набор B",
                "duration_min": 40,
                "exercises": [
                    {
                        "name": "Жим гантели одной рукой",
                        "target": "2–3 × 10/10",
                        "actual": "16 кг × 11/11",
                    }
                ],
            },
        )
        self.assertEqual(st_w, 201)
        self.assertEqual(
            res_w["stats"]["last_exercise_results"]["Жим гантели одной рукой"], "16 кг × 11/11"
        )

        # Кардио с авторасчётом ккал
        st_k, res_k = self._req(
            "/api/workouts",
            method="POST",
            payload={
                "date": today,
                "kind": "cardio",
                "subtype": "run",
                "title": "Бег 5 км",
                "duration_min": 35,
                "distance_km": 5.0,
            },
        )
        self.assertEqual(st_k, 201)
        self.assertEqual(res_k["workout"]["kcal_burned"], 350)

        # Базовый замер и дельта
        base_day = (date.fromisoformat(today) - timedelta(days=1)).isoformat()
        st_b, _res_b = self._req(
            "/api/measurements",
            method="POST",
            payload={"date": base_day, "weight_kg": 80.0, "waist_cm": 90.0},
        )
        self.assertEqual(st_b, 201)
        st_m, res_m = self._req(
            "/api/measurements",
            method="POST",
            payload={"date": today, "weight_kg": 78.8, "waist_cm": 88.5},
        )
        self.assertEqual(st_m, 201)
        self.assertEqual(res_m["stats"]["weight_delta_kg"], -1.2)
        self.assertEqual(res_m["stats"]["waist_delta_cm"], -1.5)

        # Сводка в Темпе
        st_rev, rev = self._req("/api/review-summary")
        self.assertEqual(st_rev, 200)
        self.assertIn("78.8 кг", rev["summary_text"])

        # Очистка
        self.assertEqual(self._req(f"/api/workouts/{res_w['workout']['id']}", "DELETE")[0], 200)
        self.assertEqual(self._req(f"/api/workouts/{res_k['workout']['id']}", "DELETE")[0], 200)
        self.assertEqual(
            self._req(f"/api/measurements/{res_m['measurement']['id']}", "DELETE")[0], 200
        )

    def test_edge_cases_nan_and_dates_and_calendar_regression(self) -> None:
        today = health_store.today_msk_str()
        # Блокировка NaN / Inf и нестрогих дат
        self.assertEqual(
            self._req(
                "/api/food-logs", "POST", {"date": today, "food_id": "f-eggs", "grams": "nan"}
            )[0],
            400,
        )
        self.assertEqual(
            self._req("/api/measurements", "POST", {"date": today, "weight_kg": "inf"})[0],
            400,
        )
        self.assertEqual(
            self._req("/api/food-logs", "POST", {"date": "20261215", "food_id": "f-eggs"})[0],
            400,
        )
        self.assertEqual(
            self._req("/api/food-logs", "POST", {"date": "2026-W50-1", "food_id": "f-eggs"})[0],
            400,
        )
        self.assertEqual(
            self._req(
                "/api/foods",
                "POST",
                {"name": "Тест", "group": "protein", "kcal_100": 100, "default_grams": 0},
            )[0],
            400,
        )

        # Регрессионный smoke календаря
        st_c, created = self._req(
            "/api/tasks",
            "POST",
            {"date": today, "title": "Тестовое дело", "goal_id": "G06", "category": "sport"},
        )
        self.assertEqual(st_c, 201)
        tid = created["task"]["id"]
        st_p, patched = self._req(
            f"/api/tasks/{tid}",
            "PATCH",
            {"done": True, "close_comment": "Ок"},
        )
        self.assertEqual(st_p, 200)
        self.assertTrue(patched["task"]["done"])
        self.assertEqual(
            self._req("/api/tasks", "POST", {"date": "20261215", "title": "bad"})[0], 400
        )
        self.assertEqual(self._req(f"/api/tasks/{tid}", "DELETE")[0], 200)


if __name__ == "__main__":
    unittest.main()
