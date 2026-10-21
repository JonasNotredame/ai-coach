import json
import re
from datetime import datetime
import requests
import yaml
from config import LLM_MAX_ATTEMPTS, OLLAMA_KEEP_ALIVE, OLLAMA_MODEL, OLLAMA_OPTIONS, OLLAMA_TIMEOUT, OLLAMA_URL, PROFILE_PATH, RULES_PATH, SLOT_LABELS
from schedule import tsb_guidance


def ask_coach_for_workout(fitness, ftp, power_zones_text, slot, season_phase, planning_context_text, indoor_forced=False, weekday=None):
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


REPORT_FIELDS = (
    "name", "type", "start_date_local", "moving_time", "distance", "icu_training_load",
    "icu_intensity", "average_watts", "icu_weighted_avg_watts", "icu_ftp", "average_heartrate",
    "max_heartrate", "icu_rpe", "feel", "perceived_exertion", "source",
)


def report_on_activity(activity, fitness):
    """Laat Qwen een kort rapport schrijven over de laatst voltooide activiteit."""
    data = {k: activity[k] for k in REPORT_FIELDS if activity.get(k) is not None}
    messages = [
        {"role": "system", "content": (
            "You are an experienced cycling and strength coach. Write a short report in Dutch "
            "(max 150 words) with three parts: 1) how the session went, 2) what it means for "
            "the athlete's form, 3) one concrete recommendation for the next sessions. Use only "
            "the data given; if data is missing (e.g. Strava sync), say so instead of guessing."
        )},
        {"role": "user", "content": (
            f"LAST ACTIVITY:\n{json.dumps(data, indent=2)}\n\n"
            f"FORM: CTL {fitness['ctl']:.1f}, ATL {fitness['atl']:.1f}, TSB {fitness['tsb']:.1f}"
        )},
    ]
    print(f"🔍 Laatste training wordt geanalyseerd ({OLLAMA_MODEL})...")
    content = chat_with_ollama(messages)
    return content.strip() if content else None
