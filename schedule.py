from datetime import datetime
import yaml
from config import DUTCH_WEEKDAYS, PROFILE_PATH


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
