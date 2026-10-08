import argparse
import json
import os
from datetime import datetime, timedelta
import requests
import yaml
from requests.auth import HTTPBasicAuth
from dotenv import load_dotenv

# Laad de variabelen uit .env
load_dotenv()

RAW_ATHLETE_ID = os.getenv("INTERVALS_ATHLETE_ID")
API_KEY = os.getenv("INTERVALS_API_KEY")

# Alleen omringende spaties strippen: de 'i'-prefix hoort bij het athlete ID
ATHLETE_ID = RAW_ATHLETE_ID.strip() if RAW_ATHLETE_ID else None

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/chat")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5-coder:32b")
PROFILE_PATH = os.path.join(os.path.dirname(__file__), "profile.yaml")
RULES_PATH = os.path.join(os.path.dirname(__file__), "rules.md")

DUTCH_WEEKDAYS = ["maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag"]
VALID_WORKOUT_TYPES = {"Ride", "VirtualRide", "Run", "WeightTraining", "Swim"}

# Elk slot in het weekschema vertaalt naar een vast Intervals.icu activiteitstype
SLOT_TYPE_MAP = {"interval_fiets": "Ride", "duurrit": "Ride", "lange_duurrit": "Ride", "gym": "WeightTraining"}
SLOT_LABELS = {
    "interval_fiets": "Kwaliteits-/intervaldag op de fiets",
    "duurrit": "Rustige duurrit op de fiets",
    "lange_duurrit": "Lange duurrit (hoofdtraining van de week)",
    "gym": "Krachttraining (gym)",
    "rust": "Rustdag",
}

# WMO weather codes die duiden op regen, onweer of sneeuw
RAIN_WEATHER_CODES = {51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 71, 73, 75, 80, 81, 82, 95, 96, 97, 99}

# Marker in de omschrijving om door de AI coach geplande workouts te herkennen,
# zodat enkel die veilig verwijderd/herpland kunnen worden bij elke run
AI_COACH_MARKER = "[AI Coach - automatisch gepland]"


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


def get_workout_events(oldest_date, newest_date):
    """Haalt alle WORKOUT-events op in een datumbereik."""
    if not ATHLETE_ID or not API_KEY:
        return []

    url = f"https://intervals.icu/api/v1/athlete/{ATHLETE_ID}/events"

    try:
        response = requests.get(
            url,
            params={"oldest": oldest_date.strftime("%Y-%m-%d"), "newest": newest_date.strftime("%Y-%m-%d")},
            auth=HTTPBasicAuth('API_KEY', API_KEY)
        )
        if response.status_code != 200:
            print(f"❌ Kon bestaande events niet ophalen (Status {response.status_code}): {response.text}")
            return []

        return [e for e in response.json() if e.get("category") == "WORKOUT"]

    except Exception as e:
        print(f"❌ Er ging iets mis bij het controleren op bestaande events: {e}")
        return []


def clear_ai_coach_workouts(oldest_date, newest_date):
    """Verwijdert enkel de workouts die eerder door de AI coach zelf zijn gepland,
    zodat het plan dagelijks herzien kan worden zonder handmatig toegevoegde
    trainingen te raken. Geeft de datums terug die nog een handmatige training hebben."""
    url = f"https://intervals.icu/api/v1/athlete/{ATHLETE_ID}/events"
    manual_dates = set()

    for event in get_workout_events(oldest_date, newest_date):
        if AI_COACH_MARKER in (event.get("description") or ""):
            requests.delete(f"{url}/{event['id']}", auth=HTTPBasicAuth('API_KEY', API_KEY))
        else:
            manual_dates.add(event["start_date_local"][:10])

    return manual_dates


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
    """Laat Qwen de laatst voltooide training kort beoordelen, als feedback voor de volgende planning."""
    # Strava-activiteiten geven via de API enkel basisvelden terug (geen power/HR/RPE)
    relevant_fields = {
        k: v for k, v in activity.items()
        if k in ("name", "type", "start_date_local", "icu_training_load",
                  "moving_time", "icu_rpe", "feel", "perceived_exertion",
                  "average_watts", "hr_load", "power_load", "source")
        and v is not None
    }

    system_prompt = (
        "Je bent een wielren- en krachttrainingscoach. Beoordeel in maximaal 2 zinnen "
        "hoe de laatste training waarschijnlijk is verlopen, op basis van de beschikbare "
        "data (die soms beperkt is door Strava-synchronisatie). Antwoord in platte tekst, "
        "geen JSON."
    )
    user_prompt = f"Laatste activiteit:\n{json.dumps(relevant_fields, indent=2)}"

    print(f"🔍 Laatste training wordt geanalyseerd ({OLLAMA_MODEL})...")

    try:
        response = requests.post(
            OLLAMA_URL,
            json={
                "model": OLLAMA_MODEL,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "stream": False,
            },
        )
        if response.status_code != 200:
            print(f"❌ Analyse-fout (Status {response.status_code}): {response.text}")
            return None

        return response.json()["message"]["content"].strip()

    except Exception as e:
        print(f"❌ Er ging iets mis bij het analyseren van de training: {e}")
        return None


def push_workout_to_calendar(date_str, workout_title, workout_text, workout_type="Ride"):
    if not ATHLETE_ID or not API_KEY:
        print("❌ Fout: API-gegevens ontbreken.")
        return

    if workout_type not in VALID_WORKOUT_TYPES:
        workout_type = "Ride"

    # De exact gecorrigeerde POST endpoint naar /events
    url = f"https://intervals.icu/api/v1/athlete/{ATHLETE_ID}/events"
    
    payload = {
        "category": "WORKOUT",
        "type": workout_type,
        "start_date_local": date_str,  # Formaat: YYYY-MM-DDTHH:MM:SS
        "name": workout_title,
        "description": workout_text
    }

    print(f"📅 Training '{workout_title}' pushen naar kalender voor {date_str}...")

    try:
        response = requests.post(
            url,
            auth=HTTPBasicAuth('API_KEY', API_KEY),
            json=payload
        )

        # Intervals.icu antwoordt met 200 (niet 201) bij succesvol aanmaken
        if response.status_code in (200, 201):
            print("✅ Succes! De training staat op je Intervals.icu kalender.")
        else:
            print(f"❌ Fout bij pushen (Status {response.status_code}): {response.text}")

    except Exception as e:
        print(f"❌ Netwerkfout tijdens het pushen van de workout: {e}")


def ask_coach_for_workout(fitness, ftp, power_zones_text, slot, season_phase, planning_context_text, last_training_feedback=None, indoor_forced=False):
    """Laat Qwen (via lokale Ollama) de invulling van een vastgelegd trainingsslot bepalen."""
    with open(PROFILE_PATH, "r") as f:
        profile_text = f.read()
    with open(RULES_PATH, "r") as f:
        rules_text = f.read()

    system_prompt = (
        "Je bent een ervaren coach voor zowel wielrennen als krachttraining. Het type "
        "training voor morgen ligt al vast (zie slot hieronder) - jij bepaalt enkel de "
        "concrete inhoud. Baseer je advies strikt op de trainingsregels, het "
        "atletenprofiel en de seizoensfase. Voor fietstrainingen MOET je concrete "
        "vermogens in watt gebruiken (zie vermogenszones hieronder), nooit enkel een "
        "zone-naam. Voor krachttraining MOET je concrete oefeningen, sets en reps "
        "gebruiken. Antwoord ALLEEN met geldige JSON in dit formaat: "
        "{\"title\": \"...\", \"workout\": \"...\"}. Het veld 'workout' is een "
        "stappenlijst gescheiden door \\n."
    )
    power_zones_regel = f"VERMOGENSZONES (FTP {ftp}W):\n{power_zones_text}\n\n" if power_zones_text else ""
    feedback_regel = f"\nFEEDBACK OP LAATSTE TRAINING:\n{last_training_feedback}\n" if last_training_feedback else ""
    weer_regel = (
        "\nWEER: morgen wordt slecht weer verwacht (regen/onweer), deze training moet "
        "BINNEN op de hometrainer gebeuren. Vermeld dit expliciet in de titel of omschrijving "
        "en vermijd verwijzingen naar buiten rijden (bv. klimmen, afdalingen, verkeer).\n"
        if indoor_forced else ""
    )
    user_prompt = (
        f"PROFIEL & DOELEN:\n{profile_text}\n\n"
        f"TRAININGSREGELS:\n{rules_text}\n\n"
        f"SEIZOENSFASE: {season_phase}\n"
        f"{planning_context_text}\n"
        f"VAST SLOT VOOR DEZE DAG: {slot} ({SLOT_LABELS.get(slot, slot)})\n"
        f"{weer_regel}\n"
        f"{power_zones_regel}"
        f"HUIDIGE TRAININGSSTATUS:\nCTL (Fitness): {fitness['ctl']:.1f}\n"
        f"ATL (Vermoeidheid): {fitness['atl']:.1f}\nTSB (Vorm): {fitness['tsb']:.1f}\n"
        f"{feedback_regel}\n"
        "Stel de concrete invulling van dit slot voor deze dag voor."
    )

    print(f"🤖 Coach ({OLLAMA_MODEL}) wordt geraadpleegd...")

    try:
        response = requests.post(
            OLLAMA_URL,
            json={
                "model": OLLAMA_MODEL,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "stream": False,
                "format": "json",
            },
        )

        if response.status_code != 200:
            print(f"❌ Coach-fout (Status {response.status_code}): {response.text}")
            return None

        content = response.json()["message"]["content"]
        workout = json.loads(content)
        return workout["title"], workout["workout"]

    except Exception as e:
        print(f"❌ Er ging iets mis bij het raadplegen van de coach: {e}")
        return None


def build_planning_context(profile, week_number, slot):
    """Bouwt de doel- en progressie-context voor de prompt: hoeveel weken nog tot de
    streefdatum, en een concreet, wekelijks opbouwend richtpunt voor dit slottype.
    Geen vaste uren-targets - het volume/intensiteit wordt afgeleid van de doeldatum
    en seizoensfase, zoals in rules.md beschreven (progressive overload)."""
    lines = []

    doeldatum = profile.get("doeldatum")
    if doeldatum:
        if isinstance(doeldatum, str):
            doeldatum = datetime.strptime(doeldatum, "%Y-%m-%d").date()
        weken_resterend = max(0, (doeldatum - datetime.now().date()).days // 7)
        lines.append(f"Nog ongeveer {weken_resterend} weken tot de streefdatum ({doeldatum}).")

    lines.append(f"Dit is week {week_number} van het huidige 4-wekenplan - bouw voort op vorige week (progressive overload).")

    if slot == "interval_fiets":
        baseline = profile.get("recente_intervalopbouw", "")
        suggestie = round(30 * (1.12 ** week_number))
        lines.append(
            f"Interval-opbouw tot nu toe: {baseline}. Richt deze week op ongeveer "
            f"{suggestie} minuten totale kwaliteitstijd (verdeeld over de herhalingen), "
            "een lichte toename t.o.v. vorige week."
        )
    elif slot == "lange_duurrit":
        lines.append("Bouw de duur van deze lange duurrit licht op t.o.v. vorige week.")
    elif slot == "gym":
        lines.append("Verhoog waar mogelijk herhalingen, sets of RPE t.o.v. de vorige gelijkaardige sessie.")

    return "\n".join(lines)


def _plan_single_day(fitness, ftp, power_zones_text, profile, date, weather_map, feedback=None, force_indoor=False):
    """Genereert en pusht de training voor één specifieke dag. Geeft True terug als er
    iets gepland werd (False bij een rustdag)."""
    date_str = date.strftime("%Y-%m-%d")
    slot, season_phase = get_weekly_slot(date)
    if slot == "rust":
        return False

    day_offset = (date.date() - datetime.now().date()).days
    indoor_forced = (day_offset <= 1 and force_indoor) or weather_map.get(date_str, False)
    week_number = max(1, day_offset // 7 + 1)
    planning_context_text = build_planning_context(profile, week_number, slot)

    advies = ask_coach_for_workout(
        fitness, ftp, power_zones_text, slot, season_phase,
        planning_context_text, feedback, indoor_forced
    )
    if not advies:
        return False

    titel, omschrijving = advies
    workout_type = "VirtualRide" if indoor_forced and slot != "gym" else SLOT_TYPE_MAP.get(slot, "Ride")
    omschrijving_met_marker = f"{omschrijving}\n\n{AI_COACH_MARKER}"
    print(f"\n📋 {date_str} ({SLOT_LABELS.get(slot, slot)}): {titel}")
    push_workout_to_calendar(f"{date_str}T09:00:00", titel, omschrijving_met_marker, workout_type)
    return True


def plan_month_ahead(fitness, last_training_feedback=None, force_indoor_tomorrow=False, horizon_days=28):
    """Houdt een rollend plan van `horizon_days` bij in plaats van alles telkens te
    herplannen: enkel morgen wordt elke run opnieuw bekeken (met de laatste fitness,
    feedback en weer), en eventuele open plekken verderop (normaal gezien enkel de
    nieuwe dag die aan het einde van het venster bijkomt) worden aangevuld. Al
    geplande of handmatig toegevoegde dagen worden met rust gelaten."""
    with open(PROFILE_PATH, "r") as f:
        profile = yaml.safe_load(f) or {}

    tomorrow = datetime.now() + timedelta(days=1)
    horizon_end = datetime.now() + timedelta(days=horizon_days)
    weather_map = get_weather_forecast(16)
    ftp, power_zones = get_athlete_power_profile()
    power_zones_text = power_zones_to_watts(ftp, power_zones)

    # 1. Morgen altijd verversen met de nieuwste fitness/feedback/weer
    print(f"\n🗓️ Training voor morgen ({tomorrow.strftime('%d/%m')}) wordt herzien...")
    manual_dates = clear_ai_coach_workouts(tomorrow, tomorrow)
    if tomorrow.strftime("%Y-%m-%d") in manual_dates:
        print("\n📌 Morgen staat al een handmatige training gepland, overgeslagen.")
    else:
        _plan_single_day(fitness, ftp, power_zones_text, profile, tomorrow, weather_map, last_training_feedback, force_indoor_tomorrow)

    # 2. Eventuele open dagen verderop aanvullen (normaal enkel de nieuwe dag op dag+horizon_days)
    bestaande = get_workout_events(tomorrow + timedelta(days=1), horizon_end)
    bezette_dates = {e["start_date_local"][:10] for e in bestaande}

    for day_offset in range(2, horizon_days + 1):
        date = datetime.now() + timedelta(days=day_offset)
        if date.strftime("%Y-%m-%d") in bezette_dates:
            continue
        _plan_single_day(fitness, ftp, power_zones_text, profile, date, weather_map)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AI Coach voor Intervals.icu")
    parser.add_argument(
        "--analyze", action="store_true",
        help="Analyseer de laatst voltooide training voordat de volgende wordt gepland"
    )
    parser.add_argument(
        "--indoor", action="store_true",
        help="Forceer een binnen/hometrainer-training voor morgen, ongeacht de weersvoorspelling"
    )
    args = parser.parse_args()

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
        plan_month_ahead(fitness, feedback, args.indoor)
