import json
import os
from datetime import datetime
import textwrap
from PIL import Image, ImageDraw, ImageFont
from config import PLAN_PATH, PLAN_PNG_PATH, VALID_WORKOUT_TYPES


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


def render_plan_png(plan):
    """Tekent het toekomstige plan als afbeelding (plan.png), één kaart per dag."""
    def font(size, bold=False):
        try:
            return ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", size, index=1 if bold else 0)
        except OSError:
            return ImageFont.load_default()

    f_title, f_body = font(20, True), font(16)
    colors = {"WeightTraining": "#8e44ad", "VirtualRide": "#2980b9", "Ride": "#27ae60"}
    width, pad, wrap = 1000, 20, 95
    cards = []
    for date_str, w in plan.items():
        day = datetime.strptime(date_str, "%Y-%m-%d").strftime("%a %d %b")
        lines = [ln for part in w["workout"].split("\n") for ln in (textwrap.wrap(part, wrap) or [""])]
        cards.append((f"{day}  -  {w['title']}", lines, colors.get(w["type"], "#7f8c8d")))

    height = pad + sum(46 + 22 * len(c[1]) + 14 for c in cards) + pad
    img = Image.new("RGB", (width, max(height, 100)), "white")
    draw = ImageDraw.Draw(img)
    y = pad
    for title, lines, color in cards:
        card_h = 46 + 22 * len(lines)
        draw.rounded_rectangle([pad, y, width - pad, y + card_h], 10, fill="#f4f6f8", outline="#d5d9de")
        draw.rectangle([pad, y, pad + 8, y + card_h], fill=color)
        draw.text((pad + 24, y + 10), title, fill="#222", font=f_title)
        for i, ln in enumerate(lines):
            draw.text((pad + 24, y + 42 + 22 * i), ln, fill="#444", font=f_body)
        y += card_h + 14
    img.save(PLAN_PNG_PATH)
    print(f"🖼️ Plan afbeelding opgeslagen: {PLAN_PNG_PATH}")


def show_plan(days=28):
    """Print het opgeslagen plan vanaf vandaag."""
    today = datetime.now().strftime("%Y-%m-%d")
    plan = {d: w for d, w in load_plan().items() if d >= today}
    if not plan:
        print("ℹ️ Nog geen trainingen gepland. Run `python3 coach.py` om een plan te maken.")
        return
    plan = dict(list(plan.items())[:days])
    for date_str, w in plan.items():
        print(f"\n📋 {date_str} [{w['type']}] {w['title']}\n{w['workout']}")
    render_plan_png(plan)
