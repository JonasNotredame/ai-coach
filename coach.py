import argparse
import json
import os
import re
from datetime import datetime, timedelta
import requests
import textwrap
import yaml
from PIL import Image, ImageDraw, ImageFont
from requests.auth import HTTPBasicAuth
from dotenv import load_dotenv

# Laad de variabelen uit .env
load_dotenv()

RAW_ATHLETE_ID = os.getenv("INTERVALS_ATHLETE_ID")
API_KEY = os.getenv("INTERVALS_API_KEY")

# Alleen omringende spaties strippen: de 'i'-prefix hoort bij het athlete ID
ATHLETE_ID = RAW_ATHLETE_ID.strip() if RAW_ATHLETE_ID else None

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/chat")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:14b")
OLLAMA_OPTIONS = {"temperature": 0.3, "num_ctx": 4096}
OLLAMA_KEEP_ALIVE = "30m"
OLLAMA_TIMEOUT = 300
LLM_MAX_ATTEMPTS = 3
PROFILE_PATH = os.path.join(os.path.dirname(__file__), "profile.yaml")
RULES_PATH = os.path.join(os.path.dirname(__file__), "rules.md")
PLAN_PATH = os.path.join(os.path.dirname(__file__), "plan.json")
PLAN_PNG_PATH = os.path.join(os.path.dirname(__file__), "plan.png")

DUTCH_WEEKDAYS = ["maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag"]
VALID_WORKOUT_TYPES = {"Ride", "VirtualRide", "Run", "WeightTraining", "Swim"}

# Elk slot in het weekschema vertaalt naar een vast Intervals.icu activiteitstype
SLOT_TYPE_MAP = {"interval_fiets": "Ride", "duurrit": "Ride", "lange_duurrit": "Ride", "gym": "WeightTraining"}
SLOT_LABELS = {
    "interval_fiets": "Cycling quality/interval day",
    "duurrit": "Easy endurance ride",
    "lange_duurrit": "Long endurance ride",
    "gym": "Strength training (gym)",
    "rust": "Rest day",
}

# WMO weather codes die duiden op regen, onweer of sneeuw
RAIN_WEATHER_CODES = {51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 71, 73, 75, 80, 81, 82, 95, 96, 97, 99}

def get_weather_forecast(num_days=16):
    """Haalt de weersvoorspelling voor de komende dagen op via Open-Meteo, op basis
    van de stad/land uit het Intervals.icu-profiel. Geeft {datum: indoor_aanbevolen}
    terug, of een lege dict als dit mislukt."""
    if not ATHLETE_ID or not API_KEY:
        return {}

    try:
        athlete = requests.get(
            f"https://intervals.icu/api/v1/athlete/{ATHLETE_ID}",
            auth=HTTPBasicAuth('API_KEY', API_KEY)
        ).json()
        city, country = athlete.get("city"), athlete.get("country")
        if not city:
            return {}

        geo = requests.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": city, "country": country, "count": 1}
        ).json()
        results = geo.get("results")
        if not results:
            return {}
        lat, lon = results[0]["latitude"], results[0]["longitude"]

        forecast = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat, "longitude": lon,
                "daily": "precipitation_probability_max,weather_code",
                "timezone": "auto", "forecast_days": num_days,
            }
        ).json()
        daily = forecast.get("daily", {})

        return {
            date_str: ((precip or 0) >= 60 or code in RAIN_WEATHER_CODES)
            for date_str, precip, code in zip(
                daily.get("time", []),
                daily.get("precipitation_probability_max", []),
                daily.get("weather_code", []),
            )
        }

    except Exception as e:
        print(f"❌ Er ging iets mis bij het ophalen van het weerbericht: {e}")
        return {}

def get_current_fitness():
    if not ATHLETE_ID or not API_KEY:
        print("❌ Fout: INTERVALS_ATHLETE_ID of INTERVALS_API_KEY mist in .env bestand.")
        return None

    # Schone endpoint (enkelvoud 'athlete')
    today = datetime.now().strftime("%Y-%m-%d")
    url = f"https://intervals.icu/api/v1/athlete/{ATHLETE_ID}/wellness/{today}"

    print(f"🔄 Fitnessdata ophalen voor {today} (Gebruikt ID: {ATHLETE_ID})...")

    try:
        response = requests.get(
            url, 
            auth=HTTPBasicAuth('API_KEY', API_KEY)
        )

        if response.status_code == 200:
            data = response.json()
            
            ctl = data.get("ctl", 0.0)
            atl = data.get("atl", 0.0)
            tsb = data.get("ctl_minus_atl", None)
            
            # Als ctl_minus_atl niet bestaat, berekenen we het zelf als fallback
            if tsb is None:
                tsb = ctl - atl

            print("\n🚴 --- JOUW ACTUELE TRAININGSSTATUS --- 🚴")
            print(f"📈 Fitness (CTL): {ctl:.1f}")
            print(f"📉 Vermoeidheid (ATL): {atl:.1f}")
            print(f"⚖️ Vorm (TSB): {tsb:.1f}")
            print("---------------------------------------")
            
            return {"ctl": ctl, "atl": atl, "tsb": tsb}
        else:
            print(f"❌ API Fout (Status {response.status_code}): {response.text}")
            return None

    except Exception as e:
        print(f"❌ Er ging iets mis met het netwerkverzoek: {e}")
        return None


def get_athlete_power_profile():
    """Haalt FTP en vermogenszones (Ride) op uit de sportSettings van het athlete-profiel."""
    if not ATHLETE_ID or not API_KEY:
        return None, None

    url = f"https://intervals.icu/api/v1/athlete/{ATHLETE_ID}"

    try:
        response = requests.get(url, auth=HTTPBasicAuth('API_KEY', API_KEY))
        if response.status_code != 200:
            print(f"❌ Kon FTP niet ophalen (Status {response.status_code}): {response.text}")
            return None, None

        for settings in response.json().get("sportSettings", []):
            if "Ride" in settings.get("types", []):
                return settings.get("ftp"), settings.get("power_zones")
        return None, None

    except Exception as e:
        print(f"❌ Er ging iets mis bij het ophalen van de FTP: {e}")
        return None, None


def power_zones_to_watts(ftp, power_zones):
    """Zet de cumulatieve FTP%-grenzen om in concrete wattbereiken per zone."""
    if not ftp or not power_zones:
        return None

    zone_names = ["Z1", "Z2", "Z3", "Z4", "Z5", "Z6", "Z7"]
    lines = []
    lower_pct = 0
    for name, upper_pct in zip(zone_names, power_zones):
        lower_w = round(ftp * lower_pct / 100)
        upper_w = round(ftp * upper_pct / 100)
        lines.append(f"{name}: {lower_w}-{upper_w}W ({lower_pct}-{upper_pct}% FTP)")
        lower_pct = upper_pct + 1

    return "\n".join(lines)


def determine_season_phase(doeldatum):
    """Bepaalt automatisch de seizoensfase op basis van het aantal weken tot de
    streefdatum, zodat dit nooit handmatig bijgehouden hoeft te worden."""
    if not doeldatum:
        return "Basis"
    if isinstance(doeldatum, str):
        doeldatum = datetime.strptime(doeldatum, "%Y-%m-%d").date()

    weken_resterend = (doeldatum - datetime.now().date()).days // 7

    if weken_resterend <= 3:
        return "Piek"
    if weken_resterend <= 10:
        return "Opbouw"
    return "Basis"


def apply_slot_override(slot, tsb):
    """Verlaagt het Slot als de Form (TSB) te laag is voor het geplande Slot."""
    if slot == "rust":
        return slot
    if tsb < -20:
        return "rust"
    if tsb < -10 and slot == "interval_fiets":
        return "duurrit"
    return slot


def tsb_guidance(tsb):
    if tsb < -10:
        return "Form is low: low intensity only (Z1/Z2), no intervals."
    if tsb < 5:
        return "Form is normal: normal training load is allowed."
    if tsb <= 15:
        return "Form is good: a hard interval session is appropriate."
    return "Form is very high (risk of detraining): increase volume."


def check_weekschema(weekschema):
    """Waarschuwt als het Weekschema de vaste regels uit rules.md schendt."""
    days = [weekschema.get(day, "rust") for day in DUTCH_WEEKDAYS]
    if days.count("gym") > 2:
        print("⚠️ Weekschema heeft meer dan 2x gym (max 2 per week).")
    for i, slot in enumerate(days):
        if slot == "interval_fiets" and days[(i + 1) % 7] == "interval_fiets":
            print(f"⚠️ Weekschema heeft twee opeenvolgende intervaldagen ({DUTCH_WEEKDAYS[i]}).")


ENDURANCE_MINUTES = {
    # slot: (startduur, wekelijkse toename, maximum) in minuten
    "duurrit": (60, 5, 90),
    "lange_duurrit": (150, 10, 210),
}


def build_endurance_workout(slot, ftp, previous, indoor):
    """Bouwt een duurrit-Workout in code: enkel de duur groeit per week (progressive overload)."""
    start, step, cap = ENDURANCE_MINUTES[slot]
    last = previous.get("duration_min") if previous else None
    minutes = min(cap, last + step) if last else start
    main = minutes - 10

    if ftp:
        z2 = f"{round(ftp * 0.56)}-{round(ftp * 0.75)}W (Z2)"
        z1 = f"<{round(ftp * 0.55)}W (Z1)"
    else:
        z2, z1 = "56-75% FTP (Z2)", "<55% FTP (Z1)"

    label = "Lange duurrit" if slot == "lange_duurrit" else "Duurrit"
    title = f"{label} {minutes} min Z2" + (" (binnen)" if indoor else "")
    steps = f"{main}min @ {z2}, constant tempo\n10min uitfietsen @ {z1}"
    return title, steps, minutes


def get_weekly_slot(date):
    """Bepaalt het vaste weekschema-slot voor een datum, met fase-afhankelijke overrides."""
    with open(PROFILE_PATH, "r") as f:
        profile = yaml.safe_load(f) or {}

    weekschema = profile.get("weekschema", {}) or {}
    seizoensfase = determine_season_phase(profile.get("doeldatum"))
    dag = DUTCH_WEEKDAYS[date.weekday()]
    slot = weekschema.get(dag, "rust")

    # In de basisfase is er maar 1 kwaliteitsblok per week (dinsdag); vrijdag wordt een duurrit
    if dag == "vrijdag" and slot == "interval_fiets" and seizoensfase.lower() == "basis":
        slot = "duurrit"

    return slot, seizoensfase


def get_last_activity():
    """Haalt de meest recente activiteit van de laatste 3 dagen op."""
    if not ATHLETE_ID or not API_KEY:
        return None

    url = f"https://intervals.icu/api/v1/athlete/{ATHLETE_ID}/activities"
    oldest = (datetime.now() - timedelta(days=3)).strftime("%Y-%m-%d")
    today = datetime.now().strftime("%Y-%m-%d")

    try:
        response = requests.get(
            url,
            params={"oldest": oldest, "newest": today},
            auth=HTTPBasicAuth('API_KEY', API_KEY)
        )
        if response.status_code != 200:
            print(f"❌ Kon activiteiten niet ophalen (Status {response.status_code}): {response.text}")
            return None

        activities = response.json()
        if not activities:
            return None

        return max(activities, key=lambda a: a["start_date_local"])

    except Exception as e:
        print(f"❌ Er ging iets mis bij het ophalen van activiteiten: {e}")
        return None


def analyze_last_activity(activity):
    """Vat de laatst voltooide activiteit samen met vaste regels (geen LLM), als feedback
    voor de volgende planning."""
    parts = [f"Last activity: {activity.get('name', 'unknown')}"]
    if activity.get("moving_time"):
        parts.append(f"{round(activity['moving_time'] / 60)} min")
    if activity.get("icu_training_load") is not None:
        parts.append(f"load {activity['icu_training_load']}")
    summary = ", ".join(parts) + "."

    rpe, feel = activity.get("icu_rpe"), activity.get("feel")
    if (rpe is not None and rpe >= 8) or (feel is not None and feel >= 4):
        summary += " It felt hard: prefer a conservative next Workout."
    elif (rpe is not None and rpe <= 4) or (feel is not None and feel <= 2):
        summary += " It felt easy: progression can continue as planned."
    else:
        summary += " No effort feedback available: progress as planned."
    return summary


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


def ask_coach_for_workout(fitness, ftp, power_zones_text, slot, season_phase, planning_context_text, last_training_feedback=None, indoor_forced=False, weekday=None):
    """Laat Qwen (via lokale Ollama) de invulling van een vastgelegd Slot bepalen."""
    with open(PROFILE_PATH, "r") as f:
        profile = yaml.safe_load(f) or {}
    profile_text = "\n".join(f"{k}: {profile[k]}" for k in ("sport", "doel", "niveau", "notities") if profile.get(k))

    system_prompt = (
        "You are an experienced cycling and strength coach. The Slot for the day is already "
        "fixed; you only decide the concrete Workout content. Follow the rules strictly. "
        "Reply ONLY with valid JSON: {\"title\": \"...\", \"workout\": \"...\"}. "
        "'workout' is a list of steps separated by \\n. Write both in Dutch. "
        "Do not mention the weekday in the title."
    )
    power_zones_regel = f"POWER ZONES (FTP {ftp}W):\n{power_zones_text}\n\n" if power_zones_text and slot != "gym" else ""
    feedback_regel = f"\nFEEDBACK ON LAST ACTIVITY:\n{last_training_feedback}\n" if last_training_feedback else ""
    weer_regel = (
        "\nWEATHER: bad weather expected, this ride is INDOORS on the trainer. Say so in the title "
        "and do not refer to outdoor riding (climbs, descents, traffic).\n"
        if indoor_forced and slot != "gym" else ""
    )
    user_prompt = (
        f"ATHLETE:\n{profile_text}\n\n"
        f"RULES:\n{load_rules(slot, season_phase)}\n"
        f"SEIZOENSFASE: {season_phase}\n"
        f"{planning_context_text}\n"
        f"DAY: {weekday}\n"
        f"SLOT: {slot} ({SLOT_LABELS.get(slot, slot)})\n"
        f"{weer_regel}\n"
        f"{power_zones_regel}"
        f"FORM: CTL {fitness['ctl']:.1f}, ATL {fitness['atl']:.1f}, TSB {fitness['tsb']:.1f}. "
        f"{tsb_guidance(fitness['tsb'])}\n"
        f"{feedback_regel}\n"
        "Write the Workout for this Slot."
    )

    print(f"🤖 Coach ({OLLAMA_MODEL}) wordt geraadpleegd...")

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    for attempt in range(1, LLM_MAX_ATTEMPTS + 1):
        content = chat_with_ollama(messages, json_mode=True)
        if content is None:
            return None
        problem = None
        try:
            workout = json.loads(content)
            title = str(workout["title"]).strip()
            steps = workout["workout"]
            if isinstance(steps, list):
                steps = "\n".join(str(step) for step in steps)
            steps = str(steps).strip()
            problem = validate_workout(slot, steps, ftp)
            if not problem:
                return title, steps
        except (json.JSONDecodeError, KeyError, TypeError) as e:
            problem = f"The reply was not valid JSON with 'title' and 'workout' ({e})."
        print(f"⚠️ Poging {attempt}/{LLM_MAX_ATTEMPTS} afgekeurd: {problem}")
        messages += [
            {"role": "assistant", "content": content},
            {"role": "user", "content": f"Rejected: {problem} Reply again with corrected JSON only."},
        ]

    print("❌ Coach gaf geen geldige training na meerdere pogingen.")
    return None


def chat_with_ollama(messages, json_mode=False):
    """Eén chat-aanroep naar Ollama. Geeft de tekst terug, of None bij een fout."""
    payload = {
        "model": OLLAMA_MODEL,
        "messages": messages,
        "stream": False,
        "options": OLLAMA_OPTIONS,
        "keep_alive": OLLAMA_KEEP_ALIVE,
    }
    if json_mode:
        payload["format"] = "json"
    try:
        response = requests.post(OLLAMA_URL, json=payload, timeout=OLLAMA_TIMEOUT)
        if response.status_code != 200:
            print(f"❌ Ollama-fout (Status {response.status_code}): {response.text}")
            return None
        return response.json()["message"]["content"]
    except Exception as e:
        print(f"❌ Er ging iets mis bij het raadplegen van Ollama: {e}")
        return None


def validate_workout(slot, steps, ftp):
    """Controleert de Workout in code. Geeft een foutmelding terug, of None als het klopt."""
    if not steps:
        return "The 'workout' field is empty."
    if slot == "gym":
        if not re.search(r"\d+\s*x\s*\d+", steps, re.IGNORECASE):
            return "A gym workout must list exercises with sets x reps (e.g. 4x8 Squat)."
        return None
    watts = [int(w) for w in re.findall(r"(\d{2,4})\s*W\b", steps)]
    if not watts:
        return "A cycling workout must contain concrete power targets in watts (e.g. 225W)."
    if ftp and max(watts) > ftp * 1.6:
        return f"A power target exceeds 160% of FTP ({ftp}W); use realistic watts."
    return None


def build_planning_context(profile, date, slot, previous):
    """Korte context voor de prompt: weken tot de Doeldatum en de vorige vergelijkbare Workout."""
    lines = []
    doeldatum = profile.get("doeldatum")
    if doeldatum:
        if isinstance(doeldatum, str):
            doeldatum = datetime.strptime(doeldatum, "%Y-%m-%d").date()
        weken_resterend = max(0, (doeldatum - date.date()).days // 7)
        lines.append(f"Weeks until the Doeldatum: {weken_resterend}.")

    if previous:
        lines.append(f"Previous {slot} Workout (make this one slightly harder):\n"
                     f"{previous['title']}\n{previous['workout']}")
    else:
        lines.append("No previous Workout for this Slot: start conservatively.")
    return "\n".join(lines)


def load_rules(slot, season_phase):
    """Selecteert uit rules.md enkel de secties die voor dit Slot en deze fase relevant zijn."""
    with open(RULES_PATH, "r") as f:
        sections = re.split(r"^## ", f.read(), flags=re.MULTILINE)[1:]
    wanted = {"General", f"Phase: {season_phase}",
              "Specificity: gym" if slot == "gym" else "Specificity: cycling"}
    return "\n".join("## " + sec.strip() + "\n" for sec in sections if sec.split("\n", 1)[0].strip() in wanted)


def _plan_single_day(fitness, ftp, power_zones_text, profile, date, weather_map, feedback=None, force_indoor=False, force_outdoor=False):
    """Genereert en bewaart de Workout voor één specifieke dag. Geeft True terug als er
    iets gepland werd (False bij een rustdag)."""
    date_str = date.strftime("%Y-%m-%d")
    slot, season_phase = get_weekly_slot(date)
    day_offset = (date.date() - datetime.now().date()).days

    # De huidige TSB zegt enkel iets over morgen, niet over dagen verderop
    if day_offset <= 1:
        overridden = apply_slot_override(slot, fitness["tsb"])
        if overridden != slot:
            print(f"🛑 Slot override ({date_str}): {slot} -> {overridden} (TSB {fitness['tsb']:.1f})")
            slot = overridden
            if slot == "rust":
                remove_workout_from_plan(date_str)
    if slot == "rust":
        return False

    if force_outdoor:
        indoor_forced = False
    else:
        indoor_forced = (day_offset <= 1 and force_indoor) or weather_map.get(date_str, False)
    workout_type = "VirtualRide" if indoor_forced and slot != "gym" else SLOT_TYPE_MAP.get(slot, "Ride")
    previous = previous_workout(date_str, slot)

    if slot in ENDURANCE_MINUTES:
        titel, omschrijving, minutes = build_endurance_workout(slot, ftp, previous, indoor_forced)
    else:
        minutes = None
        planning_context_text = build_planning_context(profile, date, slot, previous)
        advies = ask_coach_for_workout(
            fitness, ftp, power_zones_text, slot, season_phase,
            planning_context_text, feedback, indoor_forced, DUTCH_WEEKDAYS[date.weekday()]
        )
        if not advies:
            return False
        titel, omschrijving = advies

    print(f"\n📋 {date_str} ({SLOT_LABELS.get(slot, slot)}): {titel}")
    save_workout_to_plan(date_str, titel, omschrijving, workout_type, slot, minutes)
    return True


def plan_month_ahead(fitness, last_training_feedback=None, force_indoor_tomorrow=False, horizon_days=28, force_outdoor_tomorrow=False):
    """Houdt een rollend plan van `horizon_days` bij in plaats van alles telkens te
    herplannen: enkel morgen wordt elke run opnieuw bekeken (met de laatste fitness,
    feedback en weer), en eventuele open plekken verderop (normaal gezien enkel de
    nieuwe dag die aan het einde van het venster bijkomt) worden aangevuld. Al
    geplande of handmatig toegevoegde dagen worden met rust gelaten."""
    with open(PROFILE_PATH, "r") as f:
        profile = yaml.safe_load(f) or {}

    check_weekschema(profile.get("weekschema", {}) or {})
    tomorrow = datetime.now() + timedelta(days=1)
    horizon_end = datetime.now() + timedelta(days=horizon_days)
    weather_map = get_weather_forecast(16)
    ftp, power_zones = get_athlete_power_profile()
    power_zones_text = power_zones_to_watts(ftp, power_zones)

    # 1. Morgen altijd verversen met de nieuwste fitness/feedback/weer
    print(f"\n🗓️ Training voor morgen ({tomorrow.strftime('%d/%m')}) wordt herzien...")
    _plan_single_day(fitness, ftp, power_zones_text, profile, tomorrow, weather_map, last_training_feedback,
                     force_indoor_tomorrow, force_outdoor_tomorrow)

    # 2. Eventuele open dagen verderop aanvullen (normaal enkel de nieuwe dag op dag+horizon_days)
    bestaand = load_plan()
    for day_offset in range(2, horizon_days + 1):
        date = datetime.now() + timedelta(days=day_offset)
        if date.strftime("%Y-%m-%d") in bestaand:
            continue
        _plan_single_day(fitness, ftp, power_zones_text, profile, date, weather_map)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AI Coach (leest Intervals.icu, plan wordt lokaal opgeslagen)")
    parser.add_argument(
        "--analyze", action="store_true",
        help="Analyseer de laatst voltooide training voordat de volgende wordt gepland"
    )
    parser.add_argument(
        "--indoor", action="store_true",
        help="Forceer een binnen/hometrainer-training voor morgen, ongeacht de weersvoorspelling"
    )
    parser.add_argument(
        "--outdoor", action="store_true",
        help="Forceer een buitenrit voor morgen (namiddag, 14:00), ongeacht de weersvoorspelling"
    )
    parser.add_argument(
        "--show", action="store_true",
        help="Toon het opgeslagen trainingsplan (zonder iets te plannen)"
    )
    args = parser.parse_args()

    if args.show:
        show_plan()
        raise SystemExit

    # 1. Haal huidige fitness op
    fitness = get_current_fitness()

    if fitness:
        feedback = None
        if args.analyze:
            last_activity = get_last_activity()
            if last_activity:
                feedback = analyze_last_activity(last_activity)
                if feedback:
                    print(f"\n📝 Analyse laatste training:\n{feedback}")
            else:
                print("\nℹ️ Geen recente activiteit gevonden om te analyseren.")

        # 2. Plan/herzie de komende 4 weken, dag per dag, met concrete trainingen
        plan_month_ahead(fitness, feedback, args.indoor, force_outdoor_tomorrow=args.outdoor)
        show_plan()
