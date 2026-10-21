import json
import os
from datetime import datetime
from config import PLAN_PATH, VALID_WORKOUT_TYPES


def load_plan():
    """Leest het lokaal opgeslagen trainingsplan ({datum: training})."""
    if not os.path.exists(PLAN_PATH):
        return {}
    try:
        with open(PLAN_PATH, "r") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        print(f"❌ Kon {PLAN_PATH} niet lezen: {e}")
        return {}


def _write_plan(plan):
    tmp_path = f"{PLAN_PATH}.tmp"
    with open(tmp_path, "w") as f:
        json.dump(dict(sorted(plan.items())), f, indent=2, ensure_ascii=False)
    os.replace(tmp_path, PLAN_PATH)


def save_workout_to_plan(date_str, workout_title, workout_text, workout_type="Ride", slot=None, duration_min=None):
    """Slaat de Workout lokaal op in plan.json (er wordt niets naar Intervals.icu geschreven)."""
    if workout_type not in VALID_WORKOUT_TYPES:
        workout_type = "Ride"

    plan = load_plan()
    plan[date_str] = {
        "title": workout_title,
        "workout": workout_text,
        "type": workout_type,
        "slot": slot,
        "duration_min": duration_min,
        "planned_at": datetime.now().isoformat(timespec="seconds"),
    }
    _write_plan(plan)
    print(f"💾 Training '{workout_title}' opgeslagen in plan.json voor {date_str}.")


def remove_workout_from_plan(date_str):
    plan = load_plan()
    if plan.pop(date_str, None) is not None:
        _write_plan(plan)
        print(f"🗑️ Eerder geplande training van {date_str} verwijderd (rustdag).")


def previous_workout(date_str, slot):
    """De laatste eerder geplande Workout met hetzelfde Slot, als vertrekpunt voor progressive overload."""
    earlier = [(d, w) for d, w in load_plan().items() if d < date_str and w.get("slot") == slot]
    return max(earlier, key=lambda item: item[0])[1] if earlier else None


def show_plan(start, end):
    """Print de Workouts in plan.json tussen twee datums."""
    for date_str, w in load_plan().items():
        if start.strftime("%Y-%m-%d") <= date_str <= end.strftime("%Y-%m-%d"):
            print(f"\n📋 {date_str} {w['title']}\n{w['workout']}")
