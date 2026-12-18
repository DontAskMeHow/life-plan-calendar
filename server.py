#!/usr/bin/env python3
"""Zero-dependency HTTP server and REST API for the Life Plan Calendar."""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import re
import secrets
import sys
import threading
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import health_store  # noqa: E402  (модуль рядом с server.py)

MSK = timezone(timedelta(hours=3))
STATIC_DIR = BASE_DIR / "static"
DEFAULT_DATA_PATH = Path(os.environ.get("LIFE_PLAN_DATA") or (BASE_DIR / "data" / "calendar.json"))
DEFAULT_HEALTH_PATH = DEFAULT_DATA_PATH.with_name("health.json")
EXAMPLE_DATA_PATH = BASE_DIR / "data" / "calendar.example.json"
DEFAULT_HOST = "0.0.0.0"  # noqa: S104
DATA_LOCK = threading.Lock()


@dataclass
class ServerPaths:
    """Пути к файлам данных календаря и здоровья."""

    data: Path
    health: Path


PATHS = ServerPaths(data=DEFAULT_DATA_PATH, health=DEFAULT_HEALTH_PATH)


def ensure_data_file(data_path: Path) -> None:
    """Создать файлы данных при первом запуске (даты демо-календаря сдвигаются к сегодня)."""
    if not data_path.exists() and EXAMPLE_DATA_PATH.exists():
        with EXAMPLE_DATA_PATH.open("r", encoding="utf-8") as fh:
            data = json.load(fh)

        anchor = data.pop("anchor_date", None)
        if isinstance(anchor, str):
            try:
                delta = date.fromisoformat(today_msk_str()) - date.fromisoformat(anchor)
            except ValueError:
                delta = timedelta(0)
            if delta:

                def shift_date_str(val: object) -> object:
                    if not isinstance(val, str) or len(val) < 10:
                        return val
                    try:
                        shifted = date.fromisoformat(val[:10]) + delta
                        return shifted.isoformat() + val[10:]
                    except ValueError:
                        return val

                for task in data.get("tasks", []):
                    for key in ("date", "original_date", "completed_at", "created_at"):
                        if task.get(key):
                            task[key] = shift_date_str(task[key])

        data["updated_at"] = now_msk_iso()
        data_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = data_path.with_name(f".{data_path.name}.{os.getpid()}.tmp")
        payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        with tmp_path.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(payload)
        tmp_path.replace(data_path)
    health_store.ensure_health_data(data_path.with_name("health.json"))


def now_msk() -> datetime:
    return datetime.now(MSK)


def today_msk_str() -> str:
    return now_msk().date().isoformat()


def now_msk_iso() -> str:
    return now_msk().isoformat(timespec="seconds")


def valid_date_str(val: object) -> str:
    if not isinstance(val, str):
        raise TypeError("date must be a YYYY-MM-DD string")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", val):
        raise ValueError("date must be in YYYY-MM-DD format")
    date.fromisoformat(val)
    return val


def load_data() -> dict[str, Any]:
    with DATA_LOCK, PATHS.data.open("r", encoding="utf-8") as fh:
        raw: dict[str, Any] = json.load(fh)
        return raw


def save_data_unlocked(data: dict[str, Any]) -> None:
    data["updated_at"] = now_msk_iso()
    tmp_path = PATHS.data.with_name(f".{PATHS.data.name}.{os.getpid()}.tmp")
    payload = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    with tmp_path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(payload)
    tmp_path.replace(PATHS.data)


def _count_completed_windows(
    tasks: list[dict[str, Any]],
    last7_start: date,
    last14_start: date,
    today_s: str,
) -> tuple[int, int]:
    completed_last7 = 0
    completed_last14 = 0
    for t in tasks:
        if not t.get("done"):
            continue
        comp = t.get("completed_at")
        comp_d_str = comp[:10] if isinstance(comp, str) and len(comp) >= 10 else t.get("date", "")
        if last7_start.isoformat() <= comp_d_str <= today_s:
            completed_last7 += 1
        if last14_start.isoformat() <= comp_d_str <= today_s:
            completed_last14 += 1
    return completed_last7, completed_last14


def compute_stats(data: dict[str, Any], ref_today: str | None = None) -> dict[str, Any]:
    today_s = ref_today or today_msk_str()
    today_d = date.fromisoformat(today_s)
    week_start = today_d - timedelta(days=today_d.weekday())
    week_end = week_start + timedelta(days=6)
    last7_start = today_d - timedelta(days=6)
    last14_start = today_d - timedelta(days=13)

    tasks: list[dict[str, Any]] = data.get("tasks", [])
    goals: dict[str, Any] = data.get("goals", {})

    today_tasks = [t for t in tasks if t.get("date") == today_s]
    today_done = sum(1 for t in today_tasks if t.get("done"))
    overdue = [t for t in tasks if not t.get("done") and t.get("date", "") < today_s]

    last7_tasks = [t for t in tasks if last7_start.isoformat() <= t.get("date", "") <= today_s]
    last7_done = sum(1 for t in last7_tasks if t.get("done"))
    last7_rate = round(last7_done * 100 / len(last7_tasks)) if last7_tasks else 0

    completed_last7, completed_last14 = _count_completed_windows(
        tasks, last7_start, last14_start, today_s
    )

    last14_tasks = [t for t in tasks if last14_start.isoformat() <= t.get("date", "") <= today_s]
    last14_done = sum(1 for t in last14_tasks if t.get("done"))
    last14_rate = round(last14_done * 100 / len(last14_tasks)) if last14_tasks else 0

    week_tasks = [
        t for t in tasks if week_start.isoformat() <= t.get("date", "") <= week_end.isoformat()
    ]
    week_sport_runs_done = 0
    week_sport_strength_done = 0
    week_bg_count = 0
    for t in week_tasks:
        if t.get("category") == "bg":
            week_bg_count += 1
        if t.get("goal_id") == "G06" and t.get("done"):
            tl = str(t.get("title", "")).lower()
            if any(kw in tl for kw in ("бег", "пробеж", "вело", "кардио", "ходьб")):
                week_sport_runs_done += 1
            if "силов" in tl:
                week_sport_strength_done += 1

    week_bg_share_pct = round(week_bg_count * 100 / len(week_tasks)) if week_tasks else 0

    by_goal = {gid: {"done": 0, "total": 0} for gid in goals}
    for t in tasks:
        gid = str(t.get("goal_id", ""))
        bucket = by_goal.setdefault(gid, {"done": 0, "total": 0})
        bucket["total"] += 1
        if t.get("done"):
            bucket["done"] += 1

    total_moved = sum(int(t.get("moved_count", 0) or 0) for t in tasks)
    moved_raw: list[dict[str, Any]] = [
        {
            "id": t.get("id"),
            "title": t.get("title"),
            "date": t.get("date"),
            "original_date": t.get("original_date"),
            "moved_count": int(t.get("moved_count", 0) or 0),
            "done": bool(t.get("done")),
            "goal_id": t.get("goal_id"),
        }
        for t in tasks
        if int(t.get("moved_count", 0) or 0) > 0
    ]
    top_moved = sorted(
        moved_raw,
        key=lambda x: (-int(x["moved_count"] or 0), str(x["date"] or "")),
    )[:10]

    return {
        "today_done": today_done,
        "today_total": len(today_tasks),
        "overdue_count": len(overdue),
        "overdue_ids": [t.get("id") for t in overdue],
        "last7_done": last7_done,
        "last7_planned": len(last7_tasks),
        "last7_rate": last7_rate,
        "last14_done": last14_done,
        "last14_planned": len(last14_tasks),
        "last14_rate": last14_rate,
        "velocity_per_day": round(completed_last7 / 7, 2),
        "completed_last7": completed_last7,
        "completed_last14": completed_last14,
        "week_start": week_start.isoformat(),
        "week_end": week_end.isoformat(),
        "week_sport_runs_done": week_sport_runs_done,
        "week_sport_strength_done": week_sport_strength_done,
        "week_bg_share_pct": week_bg_share_pct,
        "by_goal": by_goal,
        "total_moved": total_moved,
        "top_moved": top_moved,
    }


def _collect_recent_closed_notes(
    tasks: list[dict[str, Any]],
    last14_start: date,
    today_s: str,
) -> list[dict[str, Any]]:
    notes: list[dict[str, Any]] = []
    for t in tasks:
        if not t.get("done"):
            continue
        comment = str(t.get("close_comment") or "").strip()
        if not comment:
            continue
        comp = t.get("completed_at")
        comp_d_str = comp[:10] if isinstance(comp, str) and len(comp) >= 10 else t.get("date", "")
        if last14_start.isoformat() <= comp_d_str <= today_s:
            notes.append(
                {
                    "id": t["id"],
                    "date": t["date"],
                    "completed_at": comp,
                    "title": t["title"],
                    "goal_id": t.get("goal_id"),
                    "close_comment": comment,
                }
            )
    notes.sort(
        key=lambda x: (str(x.get("completed_at") or x.get("date") or ""), str(x.get("id") or "")),
        reverse=True,
    )
    return notes[:15]


def _append_health_summary_lines(
    lines: list[str],
    health_stats: health_store.HealthStatsDict | None,
) -> None:
    if health_stats is None:
        return
    if health_stats["last7_logged_days"] > 0:
        lines.append(
            f"- Питание (среднее за {health_stats['last7_logged_days']} дн. из 7): "
            f"{health_stats['last7_avg_kcal']} ккал, "
            f"белок {health_stats['last7_avg_protein']} г, "
            f"жиры {health_stats['last7_avg_fat']} г, "
            f"угл. {health_stats['last7_avg_carbs']} г."
        )
    latest_m = health_stats["latest_measurement"]
    if latest_m is not None:
        waist_part = f", талия {latest_m['waist_cm']} см" if latest_m["waist_cm"] else ""
        w_delta = health_stats["weight_delta_kg"]
        delta_part = f" (Δ {w_delta:+.1f} кг)" if w_delta is not None else ""
        lines.append(
            f"- Последний замер ({latest_m['date']}): "
            f"{latest_m['weight_kg']} кг{waist_part}{delta_part}."
        )


def build_review_summary(
    data: dict[str, Any],
    health_stats: health_store.HealthStatsDict | None = None,
) -> dict[str, Any]:
    today_s = today_msk_str()
    last14_start = date.fromisoformat(today_s) - timedelta(days=13)
    stats = compute_stats(data, today_s)
    tasks: list[dict[str, Any]] = data.get("tasks", [])
    overdue = [
        {"id": t["id"], "date": t["date"], "title": t["title"], "goal_id": t.get("goal_id")}
        for t in tasks
        if not t.get("done") and t.get("date", "") < today_s
    ]
    recent_closed_notes = _collect_recent_closed_notes(tasks, last14_start, today_s)

    strength_done = max(
        stats["week_sport_strength_done"],
        health_stats["week_strength_done"] if health_stats else 0,
    )
    cardio_done = max(
        stats["week_sport_runs_done"],
        health_stats["week_cardio_done"] if health_stats else 0,
    )

    lines = [
        f"Сводка по календарю на {today_s} (МСК):",
        (
            f"- Сегодня: {stats['today_done']}/{stats['today_total']} выполнено; "
            f"просроченных: {stats['overdue_count']}."
        ),
        (
            f"- За 7 дней: {stats['last7_done']}/{stats['last7_planned']} "
            f"({stats['last7_rate']}%), темп {stats['velocity_per_day']} дел/день."
        ),
        (
            f"- За 14 дней: {stats['last14_done']}/{stats['last14_planned']} "
            f"({stats['last14_rate']}%)."
        ),
        (
            f"- Спорт на текущей неделе ({stats['week_start']}..{stats['week_end']}): "
            f"силовых {strength_done}/2, кардио {cardio_done}/2."
        ),
        f"- Доля фоновых дел на неделе: {stats['week_bg_share_pct']}% (лимит ≤20%).",
        f"- Всего переносов задач: {stats['total_moved']}.",
    ]
    _append_health_summary_lines(lines, health_stats)
    if stats["top_moved"]:
        lines.append("Чаще всего переносились:")
        for item in stats["top_moved"][:5]:
            st = "выполнено" if item["done"] else f"на {item['date']}"
            lines.append(f"  * {item['title']} (перенос ×{item['moved_count']}, {st})")
    if overdue:
        lines.append("Просроченные невыполненные:")
        for item in overdue[:8]:
            lines.append(f"  * [{item['date']}] {item['title']}")
    if recent_closed_notes:
        lines.append("Итоги закрытых дел (14 дн.):")
        for item in recent_closed_notes:
            comp_str = item.get("completed_at")
            d_lbl = (
                comp_str[:10] if isinstance(comp_str, str) and len(comp_str) >= 10 else item["date"]
            )
            one_line = "; ".join(
                part.strip() for part in item["close_comment"].splitlines() if part.strip()
            )
            lines.append(f"  * [{d_lbl}] {item['title']} — {one_line}")

    return {
        "today": today_s,
        "stats": stats,
        "health_stats": health_stats,
        "overdue_tasks": overdue,
        "top_moved": stats["top_moved"],
        "recent_closed_notes": recent_closed_notes,
        "summary_text": "\n".join(lines),
    }


class LifePlanHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: object) -> None:
        # Keep stdout concise for systemd journal.
        super().log_message(format, *args)

    def _send_bytes(self, status: int, content_type: str, body: bytes) -> None:
        try:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(body)
        except BrokenPipeError:
            pass

    def _send_json(self, status: int, payload: object) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(status, "application/json; charset=utf-8", body)

    def _read_json_body(self) -> dict:
        raw_len = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_len)
        except ValueError as exc:
            raise ValueError("invalid Content-Length") from exc
        if length <= 0 or length > 1_048_576:
            raise ValueError("request body empty or too large")
        raw = self.rfile.read(length)
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise TypeError("JSON body must be an object")
        return data

    def _serve_static(self, rel_path: str) -> None:
        static_root = STATIC_DIR.resolve()
        candidate = (static_root / rel_path).resolve()
        if not candidate.is_relative_to(static_root) or not candidate.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return
        ctype, _ = mimetypes.guess_type(candidate.name)
        if candidate.suffix == ".js":
            ctype = "application/javascript"
        elif candidate.suffix == ".css":
            ctype = "text/css"
        elif candidate.suffix == ".html":
            ctype = "text/html"
        elif not ctype:
            ctype = "application/octet-stream"
        if ctype.startswith("text/") or ctype == "application/javascript":
            ctype = f"{ctype}; charset=utf-8"
        self._send_bytes(HTTPStatus.OK, ctype, candidate.read_bytes())

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/":
            self._serve_static("index.html")
            return
        if path.startswith("/static/"):
            rel = path[len("/static/") :]
            if (not rel or "/" in rel) and ".." in rel:
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "forbidden"})
                return
            self._serve_static(rel)
            return
        if self._handle_calendar_get(path) or self._handle_health_get(path):
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})

    def _handle_calendar_get(self, path: str) -> bool:
        if path == "/api/health":
            data = load_data()
            self._send_json(
                HTTPStatus.OK,
                {
                    "status": "ok",
                    "today": today_msk_str(),
                    "tasks_count": len(data.get("tasks", [])),
                },
            )
            return True
        if path == "/api/data":
            data = load_data()
            today_s = today_msk_str()
            hdata = health_store.ensure_health_data(PATHS.health)
            self._send_json(
                HTTPStatus.OK,
                {
                    "version": data.get("version", 1),
                    "timezone": data.get("timezone", "Europe/Moscow"),
                    "updated_at": data.get("updated_at"),
                    "goals": data.get("goals", {}),
                    "reference": data.get("reference", {}),
                    "tasks": data.get("tasks", []),
                    "today": today_s,
                    "stats": compute_stats(data, today_s),
                    "health_stats": health_store.compute_health_stats(hdata, today_s),
                },
            )
            return True
        if path == "/api/review-summary":
            data = load_data()
            today_s = today_msk_str()
            hdata = health_store.ensure_health_data(PATHS.health)
            hstats = health_store.compute_health_stats(hdata, today_s)
            self._send_json(HTTPStatus.OK, build_review_summary(data, hstats))
            return True
        return False

    def _handle_health_get(self, path: str) -> bool:
        if path == "/api/health-data":
            today_s = today_msk_str()
            hdata = health_store.ensure_health_data(PATHS.health)
            self._send_json(
                HTTPStatus.OK,
                {
                    "health": hdata,
                    "stats": health_store.compute_health_stats(hdata, today_s),
                    "today": today_s,
                },
            )
            return True
        return False

    def _handle_health_post(self, path: str) -> bool:
        handlers: dict[str, tuple[str, Any]] = {
            "/api/food-logs": ("logs", health_store.add_food_log),
            "/api/foods": ("food", health_store.upsert_food_item),
            "/api/workouts": ("workout", health_store.add_workout),
            "/api/measurements": ("measurement", health_store.add_measurement),
        }
        entry = handlers.get(path)
        if entry is None:
            return False
        key, fn = entry
        try:
            body = self._read_json_body()
            result = fn(PATHS.health, body)
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return True
        today_s = today_msk_str()
        hdata = health_store.ensure_health_data(PATHS.health)
        self._send_json(
            HTTPStatus.CREATED,
            {
                key: result,
                "stats": health_store.compute_health_stats(hdata, today_s),
            },
        )
        return True

    def _handle_health_delete(self, path: str) -> bool:
        prefixes = [
            ("/api/food-logs/", health_store.delete_food_log),
            ("/api/foods/", health_store.delete_food_item),
            ("/api/workouts/", health_store.delete_workout),
            ("/api/measurements/", health_store.delete_measurement),
        ]
        for prefix, fn in prefixes:
            if not path.startswith(prefix):
                continue
            item_id = path[len(prefix) :].strip("/")
            if not item_id:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "missing id"})
                return True
            if not fn(PATHS.health, item_id):
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
                return True
            today_s = today_msk_str()
            hdata = health_store.ensure_health_data(PATHS.health)
            self._send_json(
                HTTPStatus.OK,
                {
                    "deleted": item_id,
                    "stats": health_store.compute_health_stats(hdata, today_s),
                },
            )
            return True
        return False

    def _build_new_task(self, body: dict[str, Any]) -> dict[str, Any]:
        task_date = valid_date_str(body.get("date"))
        title = str(body.get("title", "")).strip()
        if not title:
            raise ValueError("title is required")
        goal_id = str(body.get("goal_id", "G01")).strip() or "G01"
        category = str(body.get("category", "critical")).strip()
        if category not in {"critical", "sport", "bg"}:
            category = "critical"
        energy = str(body.get("energy", "normal")).strip()
        if energy not in {"high", "normal", "low"}:
            energy = "normal"
        new_task: dict[str, Any] = {
            "id": f"t-{task_date.replace('-', '')}-{secrets.token_hex(2)}",
            "date": task_date,
            "original_date": task_date,
            "title": title,
            "goal_id": goal_id,
            "step_id": str(body.get("step_id", "")).strip(),
            "category": category,
            "energy": energy,
            "urgent": bool(body.get("urgent", False)),
            "duration_min": max(0, int(body.get("duration_min", 30) or 0)),
            "note": str(body.get("note", "")).strip(),
            "close_comment": str(body.get("close_comment") or "").strip()[:2000],
            "done": False,
            "completed_at": None,
            "moved_count": 0,
            "created_at": now_msk_iso(),
        }
        parent_id = str(body.get("parent_id") or "").strip()[:64]
        if parent_id:
            new_task["parent_id"] = parent_id
        return new_task

    def _handle_create_task(self) -> None:
        try:
            body = self._read_json_body()
            new_task = self._build_new_task(body)
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return
        with DATA_LOCK:
            with PATHS.data.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
            data.setdefault("tasks", []).append(new_task)
            save_data_unlocked(data)
        self._send_json(HTTPStatus.CREATED, {"task": new_task})

    def _handle_carry_overdue(self) -> None:
        target_date = today_msk_str()
        raw_len = self.headers.get("Content-Length", "0")
        if raw_len.isdigit() and int(raw_len) > 0:
            try:
                body = self._read_json_body()
                if "target_date" in body:
                    target_date = valid_date_str(body["target_date"])
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return

        moved = 0
        with DATA_LOCK:
            with PATHS.data.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
            for t in data.get("tasks", []):
                if not t.get("done") and t.get("date", "") < target_date:
                    t["date"] = target_date
                    t["moved_count"] = int(t.get("moved_count", 0) or 0) + 1
                    moved += 1
            if moved:
                save_data_unlocked(data)
        self._send_json(HTTPStatus.OK, {"moved": moved, "target_date": target_date})

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/tasks":
            self._handle_create_task()
            return
        if path == "/api/tasks/carry-overdue":
            self._handle_carry_overdue()
            return
        if self._handle_health_post(path):
            return
        self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})

    @staticmethod
    def _apply_task_patch_meta(target: dict[str, Any], body: dict[str, Any]) -> None:
        if "goal_id" in body:
            target["goal_id"] = str(body["goal_id"]).strip() or target.get("goal_id", "G01")
        if "category" in body:
            cat = str(body["category"]).strip()
            if cat not in {"critical", "sport", "bg"}:
                raise ValueError("invalid category")
            target["category"] = cat
        if "energy" in body:
            eng = str(body["energy"]).strip()
            if eng not in {"high", "normal", "low"}:
                raise ValueError("invalid energy")
            target["energy"] = eng
        if "urgent" in body:
            target["urgent"] = bool(body["urgent"])
        if "duration_min" in body:
            target["duration_min"] = max(0, int(body["duration_min"] or 0))
        if "parent_id" in body:
            pid = str(body["parent_id"] or "").strip()[:64]
            if pid:
                target["parent_id"] = pid
            else:
                target.pop("parent_id", None)

    @classmethod
    def _apply_task_patch(cls, target: dict[str, Any], body: dict[str, Any]) -> None:
        if "date" in body:
            new_date = valid_date_str(body["date"])
            if new_date != target.get("date"):
                target["date"] = new_date
                target["moved_count"] = int(target.get("moved_count", 0) or 0) + 1
        if "done" in body:
            done_val = bool(body["done"])
            target["done"] = done_val
            target["completed_at"] = now_msk_iso() if done_val else None
        if "title" in body:
            new_title = str(body["title"]).strip()
            if not new_title:
                raise ValueError("title cannot be empty")
            target["title"] = new_title
        for field in ("note", "step_id"):
            if field in body:
                target[field] = str(body[field]).strip()
        if "close_comment" in body:
            target["close_comment"] = str(body["close_comment"] or "").strip()[:2000]
        cls._apply_task_patch_meta(target, body)

    def do_PATCH(self) -> None:
        path = urlparse(self.path).path
        if not path.startswith("/api/tasks/"):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return
        task_id = path[len("/api/tasks/") :].strip("/")
        if not task_id:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "missing task id"})
            return

        try:
            body = self._read_json_body()
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return

        with DATA_LOCK:
            with PATHS.data.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
            tasks = data.get("tasks", [])
            target = next((t for t in tasks if t.get("id") == task_id), None)
            if target is None:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "task not found"})
                return
            try:
                self._apply_task_patch(target, body)
            except (ValueError, TypeError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            save_data_unlocked(data)
            updated = dict(target)

        self._send_json(HTTPStatus.OK, {"task": updated})

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if self._handle_health_delete(path):
            return
        if not path.startswith("/api/tasks/"):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return
        task_id = path[len("/api/tasks/") :].strip("/")
        if not task_id:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "missing task id"})
            return

        with DATA_LOCK:
            with PATHS.data.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
            tasks = data.get("tasks", [])
            remaining = [t for t in tasks if t.get("id") != task_id]
            if len(remaining) == len(tasks):
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "task not found"})
                return
            data["tasks"] = remaining
            save_data_unlocked(data)

        self._send_json(HTTPStatus.OK, {"deleted": task_id})


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def main() -> None:
    parser = argparse.ArgumentParser(description="Life Plan Calendar Web Server")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=8902)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA_PATH)
    parser.add_argument("--health-data", type=Path, default=None)
    args = parser.parse_args()

    PATHS.data = args.data.resolve()
    PATHS.health = (
        args.health_data.resolve()
        if args.health_data is not None
        else PATHS.data.with_name("health.json")
    )
    ensure_data_file(PATHS.data)
    if not PATHS.data.exists():
        raise FileNotFoundError(f"Data file not found: {PATHS.data}")
    health_store.ensure_health_data(PATHS.health)

    server = ReusableThreadingHTTPServer((args.host, args.port), LifePlanHandler)
    print(
        f"Life Plan Calendar listening on http://{args.host}:{args.port} (data: {PATHS.data})",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
