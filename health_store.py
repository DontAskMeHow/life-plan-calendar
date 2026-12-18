#!/usr/bin/env python3
"""Хранилище и бизнес-логика вкладок «Еда» и «Спорт» для Life Plan Calendar."""

from __future__ import annotations

import json
import math
import os
import re
import secrets
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import TypedDict

MSK = timezone(timedelta(hours=3))
HEALTH_LOCK = threading.Lock()

VALID_GROUPS = {"protein", "carbs", "veg", "extras"}
VALID_CARDIO_SUBTYPES = {"run", "bike", "walk", "other"}
CARDIO_KCAL_PER_MIN: dict[str, float] = {
    "run": 10.0,
    "bike": 6.5,
    "walk": 4.5,
    "other": 6.0,
}


class TargetsDict(TypedDict):
    """Целевые ориентиры дня и недели."""

    kcal_min: int
    kcal_max: int
    protein_min: int
    protein_max: int
    fat_min: int
    fat_max: int
    carbs_target: int
    weekly_strength: int
    weekly_cardio: int


class FoodItemDict(TypedDict):
    """Позиция справочника продуктов."""

    id: str
    name: str
    group: str
    kcal_100: float
    protein_100: float
    fat_100: float
    carbs_100: float
    default_grams: float
    unit_label: str
    custom: bool


class ComboEntryDict(TypedDict):
    """Позиция внутри комбо-приёма."""

    food_id: str
    grams: float


class ComboDict(TypedDict):
    """Готовый набор продуктов в 1 тап."""

    id: str
    name: str
    items: list[ComboEntryDict]


class FoodLogDict(TypedDict):
    """Запись приёма пищи за день."""

    id: str
    date: str
    food_id: str
    name: str
    grams: float
    kcal: int
    protein: float
    fat: float
    carbs: float
    created_at: str


class TemplateExerciseDict(TypedDict):
    """Упражнение в шаблоне силовой."""

    name: str
    target: str


class WorkoutTemplateDict(TypedDict):
    """Шаблон силовой тренировки."""

    id: str
    name: str
    duration_min: int
    exercises: list[TemplateExerciseDict]


class ExerciseResultDict(TypedDict):
    """Фактический результат упражнения в журнале."""

    name: str
    target: str
    actual: str


class WorkoutDict(TypedDict):
    """Запись тренировки (силовая или кардио)."""

    id: str
    date: str
    kind: str
    subtype: str
    template_id: str
    title: str
    duration_min: int
    distance_km: float | None
    kcal_burned: int
    exercises: list[ExerciseResultDict]
    note: str
    created_at: str


class MeasurementDict(TypedDict):
    """Замер веса и талии."""

    id: str
    date: str
    weight_kg: float
    waist_cm: float | None
    note: str
    created_at: str


class HealthDataDict(TypedDict):
    """Корневая структура health.json."""

    version: int
    updated_at: str
    targets: TargetsDict
    foods: list[FoodItemDict]
    combos: list[ComboDict]
    workout_templates: list[WorkoutTemplateDict]
    food_logs: list[FoodLogDict]
    workouts: list[WorkoutDict]
    measurements: list[MeasurementDict]


class DayTotalsDict(TypedDict):
    """Сводка дня по КБЖУ и кардио."""

    kcal: int
    protein: float
    fat: float
    carbs: float
    cardio_kcal: int


class HealthStatsDict(TypedDict):
    """Агрегированная статистика питания, спорта и замеров."""

    week_start: str
    week_end: str
    week_strength_done: int
    week_cardio_done: int
    week_cardio_kcal: int
    last7_logged_days: int
    last7_avg_kcal: int
    last7_avg_protein: float
    last7_avg_fat: float
    last7_avg_carbs: float
    today_totals: DayTotalsDict
    latest_measurement: MeasurementDict | None
    baseline_measurement: MeasurementDict | None
    weight_delta_kg: float | None
    waist_delta_cm: float | None
    last_exercise_results: dict[str, str]


def now_msk() -> datetime:
    """Текущее время в часовом поясе МСК."""
    return datetime.now(MSK)


def now_msk_iso() -> str:
    """Текущий штамп времени МСК в ISO-формате."""
    return now_msk().isoformat(timespec="seconds")


def today_msk_str() -> str:
    """Текущая дата МСК в формате YYYY-MM-DD."""
    return now_msk().date().isoformat()


def _valid_date(val: object) -> str:
    if not isinstance(val, str):
        raise TypeError("Дата должна быть строкой YYYY-MM-DD")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", val):
        raise ValueError("Дата должна быть в строгом формате YYYY-MM-DD")
    date.fromisoformat(val)
    return val


def _to_float(val: object, field: str, min_val: float = 0.0, max_val: float = 10000.0) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float, str)):
        raise TypeError(f"Поле {field} должно быть числом")
    try:
        num = float(val)
    except ValueError as exc:
        raise ValueError(f"Поле {field} должно быть числом") from exc
    if not math.isfinite(num):
        raise ValueError(f"Поле {field} должно быть конечным числом")
    if num < min_val or num > max_val:
        raise ValueError(f"Поле {field} должно быть в диапазоне {min_val}..{max_val}")
    return round(num, 2)


def _to_int(val: object, field: str, min_val: int = 0, max_val: int = 10000) -> int:
    if isinstance(val, bool) or not isinstance(val, (int, float, str)):
        raise TypeError(f"Поле {field} должно быть целым числом")
    try:
        fval = float(val)
    except ValueError as exc:
        raise ValueError(f"Поле {field} должно быть целым числом") from exc
    if not math.isfinite(fval):
        raise ValueError(f"Поле {field} должно быть конечным числом")
    num = round(fval)
    if num < min_val or num > max_val:
        raise ValueError(f"Поле {field} должно быть в диапазоне {min_val}..{max_val}")
    return num


def _food(
    fid: str,
    name: str,
    group: str,
    macros: tuple[float, float, float, float],
    default_grams: float,
    unit_label: str = "г",
) -> FoodItemDict:
    kcal_100, protein_100, fat_100, carbs_100 = macros
    return {
        "id": fid,
        "name": name,
        "group": group,
        "kcal_100": kcal_100,
        "protein_100": protein_100,
        "fat_100": fat_100,
        "carbs_100": carbs_100,
        "default_grams": default_grams,
        "unit_label": unit_label,
        "custom": False,
    }


def _seed_foods() -> list[FoodItemDict]:
    """Демонстрационный справочник продуктов."""
    return [
        _food("f-chicken-cooked", "Куриная грудка (готовая)", "protein", (165, 31, 3.6, 0), 150),
        _food("f-eggs", "Яйца куриные", "protein", (155, 12.7, 11.5, 0.7), 110, "2 шт (~110 г)"),
        _food(
            "f-tuna",
            "Тунец в собственном соку",
            "protein",
            (96, 22, 0.8, 0),
            130,
            "1 банка (130 г)",
        ),
        _food("f-buckwheat-dry", "Гречка сухая", "carbs", (335, 12.6, 3.3, 62), 70),
        _food("f-rice-dry", "Рис сухой", "carbs", (344, 6.7, 0.7, 78), 70),
        _food("f-pasta-cooked", "Макароны варёные", "carbs", (135, 4.5, 0.6, 27.5), 200),
        _food("f-potato", "Картофель варёный", "carbs", (82, 2, 0.4, 17), 250),
        _food("f-crispbread", "Хлебцы", "carbs", (310, 10, 2.5, 60), 20, "2 шт (~20 г)"),
        _food("f-salad", "Салат (помидоры/огурцы/перец)", "veg", (21, 0.9, 0.2, 4), 250),
        _food("f-tomato", "Помидоры", "veg", (20, 0.9, 0.2, 3.9), 150),
        _food("f-cucumber", "Огурцы", "veg", (15, 0.7, 0.1, 2.8), 150),
        _food("f-apple", "Яблоко", "veg", (52, 0.3, 0.2, 14), 180, "1 шт"),
        _food("f-banana", "Банан", "veg", (89, 1.1, 0.3, 23), 120, "1 шт"),
        _food("f-butter", "Масло сливочное", "extras", (748, 0.5, 82.5, 0.8), 5, "1 ч. л. (5 г)"),
        _food("f-oil", "Масло растительное", "extras", (899, 0, 99.9, 0), 5, "1 ч. л. (5 г)"),
        _food("f-cheese", "Сыр", "extras", (350, 25, 26, 0), 25),
        _food("f-sugar", "Сахар", "extras", (400, 0, 0, 100), 5, "1 ч. л. (5 г)"),
    ]


def _seed_combos() -> list[ComboDict]:
    """Демонстрационные комбо-приёмы."""
    return [
        {
            "id": "c-chicken-buckwheat",
            "name": "Курица + гречка + салат + масло",
            "items": [
                {"food_id": "f-chicken-cooked", "grams": 180},
                {"food_id": "f-buckwheat-dry", "grams": 70},
                {"food_id": "f-salad", "grams": 250},
                {"food_id": "f-butter", "grams": 5},
            ],
        },
        {
            "id": "c-eggs-salad",
            "name": "Яичница 3 яйца + салат + хлебцы",
            "items": [
                {"food_id": "f-eggs", "grams": 165},
                {"food_id": "f-salad", "grams": 200},
                {"food_id": "f-crispbread", "grams": 20},
                {"food_id": "f-oil", "grams": 5},
            ],
        },
        {
            "id": "c-tuna-pasta",
            "name": "Тунец + макароны + салат",
            "items": [
                {"food_id": "f-tuna", "grams": 130},
                {"food_id": "f-pasta-cooked", "grams": 200},
                {"food_id": "f-salad", "grams": 200},
            ],
        },
    ]


def _seed_templates() -> list[WorkoutTemplateDict]:
    """Демонстрационные шаблоны тренировок."""
    return [
        {
            "id": "wt-a",
            "name": "Силовая A (верх + присед + пресс)",
            "duration_min": 40,
            "exercises": [
                {"name": "Подтягивания", "target": "2–3 × до 12"},
                {"name": "Отжимания / брусья", "target": "3 × 12–20"},
                {"name": "Приседания", "target": "3 × 10–15"},
                {"name": "Планка", "target": "3 × 60 с"},
            ],
        },
        {
            "id": "wt-b",
            "name": "Силовая B (тяги + гантели + кор)",
            "duration_min": 40,
            "exercises": [
                {"name": "Жим гантели одной рукой", "target": "2–3 × 10/10"},
                {"name": "Тяга гантели в наклоне", "target": "3 × 10–12"},
                {"name": "Румынская тяга с гантелями", "target": "3 × 10–12"},
                {"name": "Кор (ножницы + планка)", "target": "3×20 + 2×60 с"},
            ],
        },
        {
            "id": "wt-min",
            "name": "Минимум 15 мин",
            "duration_min": 15,
            "exercises": [
                {"name": "Подтягивания", "target": "2 подхода"},
                {"name": "Отжимания", "target": "2 подхода"},
                {"name": "Приседания", "target": "1 × 40"},
                {"name": "Планка", "target": "1 × 60 с"},
            ],
        },
    ]


def build_default_health_data(now_iso: str | None = None) -> HealthDataDict:
    """Сформировать демонстрационную структуру health.json."""
    stamp = now_iso or now_msk_iso()
    return {
        "version": 1,
        "updated_at": stamp,
        "targets": {
            "kcal_min": 2000,
            "kcal_max": 2200,
            "protein_min": 100,
            "protein_max": 130,
            "fat_min": 60,
            "fat_max": 80,
            "carbs_target": 220,
            "weekly_strength": 2,
            "weekly_cardio": 2,
        },
        "foods": _seed_foods(),
        "combos": _seed_combos(),
        "workout_templates": _seed_templates(),
        "food_logs": [],
        "workouts": [],
        "measurements": [],
    }


def save_health_unlocked(path: Path, data: HealthDataDict) -> None:
    """Атомарно сохранить health.json (вызывается под HEALTH_LOCK)."""
    data["updated_at"] = now_msk_iso()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    payload = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    with tmp_path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(payload)
    tmp_path.replace(path)


def _load_unlocked(path: Path) -> HealthDataDict:
    if not path.exists():
        seed = build_default_health_data()
        save_health_unlocked(path, seed)
        return seed
    with path.open("r", encoding="utf-8") as fh:
        raw: HealthDataDict = json.load(fh)
    return raw


def ensure_health_data(path: Path) -> HealthDataDict:
    """Прочитать health.json или создать его с начальными данными."""
    with HEALTH_LOCK:
        return _load_unlocked(path)


def _calc_food_log(food: FoodItemDict, grams: float, log_date: str) -> FoodLogDict:
    factor = grams / 100.0
    return {
        "id": f"fl-{log_date.replace('-', '')}-{secrets.token_hex(3)}",
        "date": log_date,
        "food_id": food["id"],
        "name": food["name"],
        "grams": round(grams, 1),
        "kcal": round(food["kcal_100"] * factor),
        "protein": round(food["protein_100"] * factor, 1),
        "fat": round(food["fat_100"] * factor, 1),
        "carbs": round(food["carbs_100"] * factor, 1),
        "created_at": now_msk_iso(),
    }


def add_food_log(path: Path, payload: dict[str, object]) -> list[FoodLogDict]:
    """Добавить запись еды (из справочника с весом, по комбо или вручную)."""
    log_date = _valid_date(payload.get("date") or today_msk_str())
    combo_id = str(payload.get("combo_id") or "").strip()
    food_id = str(payload.get("food_id") or "").strip()

    with HEALTH_LOCK:
        data = _load_unlocked(path)
        foods_by_id = {item["id"]: item for item in data["foods"]}
        created: list[FoodLogDict] = []

        if combo_id:
            combo = next((c for c in data["combos"] if c["id"] == combo_id), None)
            if combo is None:
                raise ValueError("Комбо не найдено")
            for entry in combo["items"]:
                item = foods_by_id.get(entry["food_id"])
                if item is not None:
                    created.append(_calc_food_log(item, entry["grams"], log_date))
            if not created:
                raise ValueError("В комбо нет доступных продуктов")
        elif food_id:
            item = foods_by_id.get(food_id)
            if item is None:
                raise ValueError("Продукт не найден в справочнике")
            raw_grams = payload.get("grams")
            grams = (
                item["default_grams"]
                if raw_grams is None or raw_grams == ""
                else _to_float(raw_grams, "grams", 1.0, 5000.0)
            )
            created.append(_calc_food_log(item, grams, log_date))
        else:
            name = str(payload.get("name") or "").strip()[:120]
            if not name:
                raise ValueError("Укажите название блюда")
            kcal = _to_int(payload.get("kcal"), "kcal", 0, 10000)
            protein = _to_float(payload.get("protein", 0) or 0, "protein", 0.0, 1000.0)
            fat = _to_float(payload.get("fat", 0) or 0, "fat", 0.0, 1000.0)
            carbs = _to_float(payload.get("carbs", 0) or 0, "carbs", 0.0, 2000.0)
            raw_g = payload.get("grams")
            grams = (
                100.0 if raw_g is None or raw_g == "" else _to_float(raw_g, "grams", 1.0, 5000.0)
            )
            created.append(
                {
                    "id": f"fl-{log_date.replace('-', '')}-{secrets.token_hex(3)}",
                    "date": log_date,
                    "food_id": "",
                    "name": name,
                    "grams": round(grams, 1),
                    "kcal": kcal,
                    "protein": round(protein, 1),
                    "fat": round(fat, 1),
                    "carbs": round(carbs, 1),
                    "created_at": now_msk_iso(),
                }
            )

        data["food_logs"].extend(created)
        save_health_unlocked(path, data)
        return created


def delete_food_log(path: Path, log_id: str) -> bool:
    """Удалить запись приёма пищи по ID."""
    with HEALTH_LOCK:
        data = _load_unlocked(path)
        before = len(data["food_logs"])
        data["food_logs"] = [item for item in data["food_logs"] if item["id"] != log_id]
        if len(data["food_logs"]) == before:
            return False
        save_health_unlocked(path, data)
        return True


def upsert_food_item(path: Path, payload: dict[str, object]) -> FoodItemDict:
    """Добавить или обновить продукт в справочнике."""
    name = str(payload.get("name") or "").strip()[:120]
    if not name:
        raise ValueError("Название продукта обязательно")
    group = str(payload.get("group") or "extras").strip()
    if group not in VALID_GROUPS:
        raise ValueError("Недопустимая категория продукта")
    kcal_100 = _to_float(payload.get("kcal_100"), "kcal_100", 0.0, 1000.0)
    protein_100 = _to_float(payload.get("protein_100", 0) or 0, "protein_100", 0.0, 100.0)
    fat_100 = _to_float(payload.get("fat_100", 0) or 0, "fat_100", 0.0, 100.0)
    carbs_100 = _to_float(payload.get("carbs_100", 0) or 0, "carbs_100", 0.0, 100.0)
    raw_dg = payload.get("default_grams")
    default_grams = (
        100.0 if raw_dg is None or raw_dg == "" else _to_float(raw_dg, "default_grams", 1.0, 2000.0)
    )
    unit_label = str(payload.get("unit_label") or "г").strip()[:40] or "г"
    req_id = str(payload.get("id") or "").strip()[:64]

    with HEALTH_LOCK:
        data = _load_unlocked(path)
        existing = next((f for f in data["foods"] if req_id and f["id"] == req_id), None)
        if existing is not None:
            existing.update(
                {
                    "name": name,
                    "group": group,
                    "kcal_100": kcal_100,
                    "protein_100": protein_100,
                    "fat_100": fat_100,
                    "carbs_100": carbs_100,
                    "default_grams": default_grams,
                    "unit_label": unit_label,
                }
            )
            save_health_unlocked(path, data)
            return existing.copy()

        item: FoodItemDict = {
            "id": f"f-custom-{secrets.token_hex(3)}",
            "name": name,
            "group": group,
            "kcal_100": kcal_100,
            "protein_100": protein_100,
            "fat_100": fat_100,
            "carbs_100": carbs_100,
            "default_grams": default_grams,
            "unit_label": unit_label,
            "custom": True,
        }
        data["foods"].append(item)
        save_health_unlocked(path, data)
        return item


def delete_food_item(path: Path, food_id: str) -> bool:
    """Удалить продукт из справочника."""
    with HEALTH_LOCK:
        data = _load_unlocked(path)
        before = len(data["foods"])
        data["foods"] = [f for f in data["foods"] if f["id"] != food_id]
        if len(data["foods"]) == before:
            return False
        save_health_unlocked(path, data)
        return True


def _parse_exercises(raw_items: object) -> list[ExerciseResultDict]:
    if not isinstance(raw_items, list):
        return []
    result: list[ExerciseResultDict] = []
    for entry in raw_items[:25]:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or "").strip()[:120]
        actual = str(entry.get("actual") or "").strip()[:120]
        target = str(entry.get("target") or "").strip()[:120]
        if name and actual:
            result.append({"name": name, "target": target, "actual": actual})
    return result


def add_workout(path: Path, payload: dict[str, object]) -> WorkoutDict:
    """Записать силовую или кардио-тренировку."""
    w_date = _valid_date(payload.get("date") or today_msk_str())
    kind = str(payload.get("kind") or "").strip()
    if kind not in {"strength", "cardio"}:
        raise ValueError("Поле kind должно быть strength или cardio")
    title = str(payload.get("title") or "").strip()[:140]
    if not title:
        raise ValueError("Название тренировки обязательно")
    duration_min = _to_int(payload.get("duration_min", 30), "duration_min", 1, 720)
    note = str(payload.get("note") or "").strip()[:500]
    template_id = str(payload.get("template_id") or "").strip()[:64]

    subtype = ""
    distance_km: float | None = None
    if kind == "cardio":
        subtype = str(payload.get("subtype") or "other").strip()
        if subtype not in VALID_CARDIO_SUBTYPES:
            raise ValueError("Недопустимый тип кардио")
        raw_dist = payload.get("distance_km")
        if raw_dist is not None and raw_dist != "":
            distance_km = _to_float(raw_dist, "distance_km", 0.1, 300.0)
        raw_kcal = payload.get("kcal_burned")
        if raw_kcal is None or raw_kcal == "":
            kcal_burned = round(duration_min * CARDIO_KCAL_PER_MIN.get(subtype, 6.0))
        else:
            kcal_burned = _to_int(raw_kcal, "kcal_burned", 0, 5000)
        exercises: list[ExerciseResultDict] = []
    else:
        raw_kcal = payload.get("kcal_burned")
        kcal_burned = (
            round(duration_min * 5.0)
            if raw_kcal is None or raw_kcal == ""
            else _to_int(raw_kcal, "kcal_burned", 0, 3000)
        )
        exercises = _parse_exercises(payload.get("exercises"))

    workout: WorkoutDict = {
        "id": f"w-{w_date.replace('-', '')}-{secrets.token_hex(2)}",
        "date": w_date,
        "kind": kind,
        "subtype": subtype,
        "template_id": template_id,
        "title": title,
        "duration_min": duration_min,
        "distance_km": distance_km,
        "kcal_burned": kcal_burned,
        "exercises": exercises,
        "note": note,
        "created_at": now_msk_iso(),
    }

    with HEALTH_LOCK:
        data = _load_unlocked(path)
        data["workouts"].append(workout)
        data["workouts"].sort(key=lambda w: (w["date"], w["created_at"]), reverse=True)
        save_health_unlocked(path, data)
        return workout


def delete_workout(path: Path, workout_id: str) -> bool:
    """Удалить тренировку по ID."""
    with HEALTH_LOCK:
        data = _load_unlocked(path)
        before = len(data["workouts"])
        data["workouts"] = [w for w in data["workouts"] if w["id"] != workout_id]
        if len(data["workouts"]) == before:
            return False
        save_health_unlocked(path, data)
        return True


def add_measurement(path: Path, payload: dict[str, object]) -> MeasurementDict:
    """Добавить замер веса и талии."""
    m_date = _valid_date(payload.get("date") or today_msk_str())
    weight_kg = _to_float(payload.get("weight_kg"), "weight_kg", 30.0, 250.0)
    raw_waist = payload.get("waist_cm")
    waist_cm = (
        None
        if raw_waist is None or raw_waist == ""
        else _to_float(raw_waist, "waist_cm", 40.0, 200.0)
    )
    note = str(payload.get("note") or "").strip()[:300]

    item: MeasurementDict = {
        "id": f"m-{m_date.replace('-', '')}-{secrets.token_hex(2)}",
        "date": m_date,
        "weight_kg": round(weight_kg, 1),
        "waist_cm": round(waist_cm, 1) if waist_cm is not None else None,
        "note": note,
        "created_at": now_msk_iso(),
    }

    with HEALTH_LOCK:
        data = _load_unlocked(path)
        data["measurements"].append(item)
        data["measurements"].sort(key=lambda m: (m["date"], m["created_at"]), reverse=True)
        save_health_unlocked(path, data)
        return item


def delete_measurement(path: Path, meas_id: str) -> bool:
    """Удалить замер по ID."""
    with HEALTH_LOCK:
        data = _load_unlocked(path)
        before = len(data["measurements"])
        data["measurements"] = [m for m in data["measurements"] if m["id"] != meas_id]
        if len(data["measurements"]) == before:
            return False
        save_health_unlocked(path, data)
        return True


def compute_health_stats(data: HealthDataDict, ref_today: str | None = None) -> HealthStatsDict:
    """Посчитать статистику по питанию, тренировкам и замерам."""
    today_s = ref_today or today_msk_str()
    today_d = date.fromisoformat(today_s)
    week_start = (today_d - timedelta(days=today_d.weekday())).isoformat()
    week_end = (today_d - timedelta(days=today_d.weekday()) + timedelta(days=6)).isoformat()
    last7_start = (today_d - timedelta(days=6)).isoformat()

    workouts = data["workouts"]
    week_strength = sum(
        1 for w in workouts if week_start <= w["date"] <= week_end and w["kind"] == "strength"
    )
    week_cardio = sum(
        1 for w in workouts if week_start <= w["date"] <= week_end and w["kind"] == "cardio"
    )
    week_cardio_kcal = sum(
        w["kcal_burned"]
        for w in workouts
        if week_start <= w["date"] <= week_end and w["kind"] == "cardio"
    )

    today_logs = [item for item in data["food_logs"] if item["date"] == today_s]
    today_cardio_kcal = sum(
        w["kcal_burned"] for w in workouts if w["date"] == today_s and w["kind"] == "cardio"
    )
    today_totals: DayTotalsDict = {
        "kcal": sum(item["kcal"] for item in today_logs),
        "protein": round(sum(item["protein"] for item in today_logs), 1),
        "fat": round(sum(item["fat"] for item in today_logs), 1),
        "carbs": round(sum(item["carbs"] for item in today_logs), 1),
        "cardio_kcal": today_cardio_kcal,
    }

    by_day: dict[str, DayTotalsDict] = {}
    for item in data["food_logs"]:
        if not (last7_start <= item["date"] <= today_s):
            continue
        bucket = by_day.setdefault(
            item["date"],
            {"kcal": 0, "protein": 0.0, "fat": 0.0, "carbs": 0.0, "cardio_kcal": 0},
        )
        bucket["kcal"] += item["kcal"]
        bucket["protein"] += item["protein"]
        bucket["fat"] += item["fat"]
        bucket["carbs"] += item["carbs"]

    days_n = len(by_day)
    avg_kcal = round(sum(b["kcal"] for b in by_day.values()) / days_n) if days_n else 0
    avg_prot = round(sum(b["protein"] for b in by_day.values()) / days_n, 1) if days_n else 0.0
    avg_fat = round(sum(b["fat"] for b in by_day.values()) / days_n, 1) if days_n else 0.0
    avg_carb = round(sum(b["carbs"] for b in by_day.values()) / days_n, 1) if days_n else 0.0

    ordered_meas = sorted(
        data["measurements"],
        key=lambda m: (m["date"], m["created_at"]),
    )
    baseline = ordered_meas[0] if ordered_meas else None
    latest = ordered_meas[-1] if ordered_meas else None
    weight_delta = (
        round(latest["weight_kg"] - baseline["weight_kg"], 1)
        if latest is not None and baseline is not None
        else None
    )
    waist_delta = (
        round(latest["waist_cm"] - baseline["waist_cm"], 1)
        if latest is not None
        and baseline is not None
        and latest["waist_cm"] is not None
        and baseline["waist_cm"] is not None
        else None
    )

    last_exercises: dict[str, str] = {}
    for w in sorted(workouts, key=lambda x: (x["date"], x["created_at"])):
        for ex in w["exercises"]:
            if ex["actual"]:
                last_exercises[ex["name"]] = ex["actual"]

    return {
        "week_start": week_start,
        "week_end": week_end,
        "week_strength_done": week_strength,
        "week_cardio_done": week_cardio,
        "week_cardio_kcal": week_cardio_kcal,
        "last7_logged_days": days_n,
        "last7_avg_kcal": avg_kcal,
        "last7_avg_protein": avg_prot,
        "last7_avg_fat": avg_fat,
        "last7_avg_carbs": avg_carb,
        "today_totals": today_totals,
        "latest_measurement": latest,
        "baseline_measurement": baseline,
        "weight_delta_kg": weight_delta,
        "waist_delta_cm": waist_delta,
        "last_exercise_results": last_exercises,
    }
