#!/usr/bin/env python3
"""Zero-dependency HTTP server and REST API for Personal Plan Calendar."""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import secrets
import threading
from datetime import date, datetime, timedelta, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

MSK = timezone(timedelta(hours=3))
BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DEFAULT_DATA_PATH = Path(
    os.environ.get("LIFE_PLAN_DATA") or (BASE_DIR / "data" / "calendar.json")
)
EXAMPLE_DATA_PATH = BASE_DIR / "data" / "calendar.example.json"
DATA_LOCK = threading.Lock()
DATA_PATH = DEFAULT_DATA_PATH


def ensure_data_file(data_path: Path) -> None:
    """Initialize data file from calendar.example.json on first run, shifting demo dates to today."""
    if data_path.exists() or not EXAMPLE_DATA_PATH.exists():
        return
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
    os.replace(tmp_path, data_path)


def now_msk() -> datetime:
    return datetime.now(MSK)


def today_msk_str() -> str:
    return now_msk().date().isoformat()


def now_msk_iso() -> str:
    return now_msk().isoformat(timespec="seconds")


def valid_date_str(val: object) -> str:
    if not isinstance(val, str):
        raise ValueError("date must be a YYYY-MM-DD string")
    date.fromisoformat(val)
    return val


def load_data() -> dict:
    with DATA_LOCK:
        with DATA_PATH.open("r", encoding="utf-8") as fh:
            return json.load(fh)


def save_data_unlocked(data: dict) -> None:
    data["updated_at"] = now_msk_iso()
    tmp_path = DATA_PATH.with_name(f".{DATA_PATH.name}.{os.getpid()}.tmp")
    payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    with tmp_path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(payload)
    os.replace(tmp_path, DATA_PATH)


def compute_stats(data: dict, ref_today: str | None = None) -> dict:
    today_s = ref_today or today_msk_str()
    today_d = date.fromisoformat(today_s)
    week_start = today_d - timedelta(days=today_d.weekday())
    week_end = week_start + timedelta(days=6)
    last7_start = today_d - timedelta(days=6)
    last14_start = today_d - timedelta(days=13)

    tasks: list[dict] = data.get("tasks", [])
    goals: dict = data.get("goals", {})

    today_tasks = [t for t in tasks if t.get("date") == today_s]
    today_done = sum(1 for t in today_tasks if t.get("done"))

    overdue = [
        t for t in tasks if not t.get("done") and t.get("date", "") < today_s
    ]

    last7_tasks = [
        t
        for t in tasks
        if last7_start.isoformat() <= t.get("date", "") <= today_s
    ]
    last7_done = sum(1 for t in last7_tasks if t.get("done"))
    last7_planned = len(last7_tasks)
    last7_rate = round(last7_done * 100 / last7_planned) if last7_planned else 0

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

    last14_tasks = [
        t
        for t in tasks
        if last14_start.isoformat() <= t.get("date", "") <= today_s
    ]
    last14_done = sum(1 for t in last14_tasks if t.get("done"))
    last14_planned = len(last14_tasks)
    last14_rate = round(last14_done * 100 / last14_planned) if last14_planned else 0

    week_tasks = [
        t
        for t in tasks
        if week_start.isoformat() <= t.get("date", "") <= week_end.isoformat()
    ]
    week_sport_runs_done = 0
    week_sport_strength_done = 0
    week_bg_count = 0
    for t in week_tasks:
        if t.get("category") == "bg":
            week_bg_count += 1
        if t.get("category") == "sport" and t.get("done"):
            tl = t.get("title", "").lower()
            if "бег" in tl or "пробеж" in tl:
                week_sport_runs_done += 1
            if "силов" in tl:
                week_sport_strength_done += 1

    week_bg_share_pct = (
        round(week_bg_count * 100 / len(week_tasks)) if week_tasks else 0
    )

    by_goal = {gid: {"done": 0, "total": 0} for gid in goals}
    for t in tasks:
        gid = t.get("goal_id", "")
        if gid not in by_goal:
            by_goal[gid] = {"done": 0, "total": 0}
        by_goal[gid]["total"] += 1
        if t.get("done"):
            by_goal[gid]["done"] += 1

    total_moved = sum(int(t.get("moved_count", 0) or 0) for t in tasks)
    top_moved = sorted(
        [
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
        ],
        key=lambda x: (-x["moved_count"], x["date"]),
    )[:10]

    return {
        "today_done": today_done,
        "today_total": len(today_tasks),
        "overdue_count": len(overdue),
        "overdue_ids": [t.get("id") for t in overdue],
        "last7_done": last7_done,
        "last7_planned": last7_planned,
        "last7_rate": last7_rate,
        "last14_done": last14_done,
        "last14_planned": last14_planned,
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


def build_review_summary(data: dict) -> dict:
    today_s = today_msk_str()
    last14_start = date.fromisoformat(today_s) - timedelta(days=13)
    stats = compute_stats(data, today_s)
    tasks = data.get("tasks", [])
    overdue = [
        {"id": t["id"], "date": t["date"], "title": t["title"], "goal_id": t.get("goal_id")}
        for t in tasks
        if not t.get("done") and t.get("date", "") < today_s
    ]

    recent_closed_notes = []
    for t in tasks:
        if not t.get("done"):
            continue
        comment = str(t.get("close_comment") or "").strip()
        if not comment:
            continue
        comp = t.get("completed_at")
        comp_d_str = comp[:10] if isinstance(comp, str) and len(comp) >= 10 else t.get("date", "")
        if last14_start.isoformat() <= comp_d_str <= today_s:
            recent_closed_notes.append(
                {
                    "id": t["id"],
                    "date": t["date"],
                    "completed_at": comp,
                    "title": t["title"],
                    "goal_id": t.get("goal_id"),
                    "close_comment": comment,
                }
            )
    recent_closed_notes.sort(
        key=lambda x: (str(x.get("completed_at") or x.get("date") or ""), str(x.get("id") or "")),
        reverse=True,
    )
    recent_closed_notes = recent_closed_notes[:15]

    lines = [
        f"Сводка по календарю на {today_s}:",
        f"- Сегодня: {stats['today_done']}/{stats['today_total']} выполнено; просроченных: {stats['overdue_count']}.",
        f"- За 7 дней: {stats['last7_done']}/{stats['last7_planned']} ({stats['last7_rate']}%), темп {stats['velocity_per_day']} дел/день.",
        f"- За 14 дней: {stats['last14_done']}/{stats['last14_planned']} ({stats['last14_rate']}%).",
        f"- Спорт на текущей неделе ({stats['week_start']}..{stats['week_end']}): силовых {stats['week_sport_strength_done']}/2, бег {stats['week_sport_runs_done']}/2.",
        f"- Доля фоновых дел на неделе: {stats['week_bg_share_pct']}% (лимит ≤20%).",
        f"- Всего переносов задач: {stats['total_moved']}.",
    ]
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
            d_lbl = comp_str[:10] if isinstance(comp_str, str) and len(comp_str) >= 10 else item["date"]
            one_line = "; ".join(part.strip() for part in item["close_comment"].splitlines() if part.strip())
            lines.append(f"  * [{d_lbl}] {item['title']} — {one_line}")

    return {
        "today": today_s,
        "stats": stats,
        "overdue_tasks": overdue,
        "top_moved": stats["top_moved"],
        "recent_closed_notes": recent_closed_notes,
        "summary_text": "\n".join(lines),
    }


class LifePlanHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args) -> None:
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
            raise ValueError("JSON body must be an object")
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
            rel = path[len("/static/"):]
            if not rel or "/" in rel:
                # Allow flat files under static/; reject nested traversal.
                if ".." in rel:
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": "forbidden"})
                    return
            self._serve_static(rel)
            return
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
            return
        if path == "/api/data":
            data = load_data()
            today_s = today_msk_str()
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
                },
            )
            return
        if path == "/api/review-summary":
            data = load_data()
            self._send_json(HTTPStatus.OK, build_review_summary(data))
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/tasks":
            try:
                body = self._read_json_body()
                task_date = valid_date_str(body.get("date"))
                title = str(body.get("title", "")).strip()
                if not title:
                    raise ValueError("title is required")
                goal_id = str(body.get("goal_id") or "").strip()
                step_id = str(body.get("step_id", "")).strip()
                category = str(body.get("category", "critical")).strip()
                if category not in {"critical", "sport", "bg"}:
                    category = "critical"
                energy = str(body.get("energy", "normal")).strip()
                if energy not in {"high", "normal", "low"}:
                    energy = "normal"
                urgent = bool(body.get("urgent", False))
                duration_min = int(body.get("duration_min", 30) or 0)
                note = str(body.get("note", "")).strip()
                close_comment = str(body.get("close_comment") or "").strip()[:2000]
                parent_id = str(body.get("parent_id") or "").strip()[:64]
            except (ValueError, json.JSONDecodeError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return

            new_task = {
                "id": f"t-{task_date.replace('-', '')}-{secrets.token_hex(2)}",
                "date": task_date,
                "original_date": task_date,
                "title": title,
                "goal_id": goal_id,
                "step_id": step_id,
                "category": category,
                "energy": energy,
                "urgent": urgent,
                "duration_min": max(0, duration_min),
                "note": note,
                "close_comment": close_comment,
                "done": False,
                "completed_at": None,
                "moved_count": 0,
                "created_at": now_msk_iso(),
            }
            if parent_id:
                new_task["parent_id"] = parent_id
            with DATA_LOCK:
                with DATA_PATH.open("r", encoding="utf-8") as fh:
                    data = json.load(fh)
                if not new_task["goal_id"]:
                    new_task["goal_id"] = next(iter(data.get("goals", {})), "G01")
                data.setdefault("tasks", []).append(new_task)
                save_data_unlocked(data)
            self._send_json(HTTPStatus.CREATED, {"task": new_task})
            return

        if path == "/api/tasks/carry-overdue":
            today_s = today_msk_str()
            target_date = today_s
            raw_len = self.headers.get("Content-Length", "0")
            if raw_len.isdigit() and int(raw_len) > 0:
                try:
                    body = self._read_json_body()
                    if "target_date" in body:
                        target_date = valid_date_str(body["target_date"])
                except (ValueError, json.JSONDecodeError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return

            moved = 0
            with DATA_LOCK:
                with DATA_PATH.open("r", encoding="utf-8") as fh:
                    data = json.load(fh)
                for t in data.get("tasks", []):
                    if not t.get("done") and t.get("date", "") < target_date:
                        t["date"] = target_date
                        t["moved_count"] = int(t.get("moved_count", 0) or 0) + 1
                        moved += 1
                if moved:
                    save_data_unlocked(data)
            self._send_json(
                HTTPStatus.OK, {"moved": moved, "target_date": target_date}
            )
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})

    def do_PATCH(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if not path.startswith("/api/tasks/"):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return
        task_id = path[len("/api/tasks/"):].strip("/")
        if not task_id:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "missing task id"})
            return

        try:
            body = self._read_json_body()
        except (ValueError, json.JSONDecodeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return

        with DATA_LOCK:
            with DATA_PATH.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
            tasks = data.get("tasks", [])
            target = next((t for t in tasks if t.get("id") == task_id), None)
            if target is None:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "task not found"})
                return

            try:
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
                if "note" in body:
                    target["note"] = str(body["note"]).strip()
                if "close_comment" in body:
                    target["close_comment"] = str(body["close_comment"] or "").strip()[:2000]
                if "goal_id" in body:
                    default_gid = next(iter(data.get("goals", {})), "G01")
                    target["goal_id"] = str(body["goal_id"]).strip() or target.get("goal_id") or default_gid
                if "step_id" in body:
                    target["step_id"] = str(body["step_id"]).strip()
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
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return

            save_data_unlocked(data)
            updated = dict(target)

        self._send_json(HTTPStatus.OK, {"task": updated})

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if not path.startswith("/api/tasks/"):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return
        task_id = path[len("/api/tasks/"):].strip("/")
        if not task_id:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "missing task id"})
            return

        with DATA_LOCK:
            with DATA_PATH.open("r", encoding="utf-8") as fh:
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
    global DATA_PATH
    parser = argparse.ArgumentParser(description="Life Plan Calendar Web Server")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8902)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA_PATH)
    args = parser.parse_args()

    DATA_PATH = args.data.resolve()
    ensure_data_file(DATA_PATH)
    if not DATA_PATH.exists():
        raise FileNotFoundError(f"Data file not found: {DATA_PATH}")

    server = ReusableThreadingHTTPServer((args.host, args.port), LifePlanHandler)
    print(f"Life Plan Calendar listening on http://{args.host}:{args.port} (data: {DATA_PATH})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
