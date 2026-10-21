import argparse
from datetime import datetime, timedelta
import yaml
from config import DUTCH_WEEKDAYS, PROFILE_PATH, SLOT_LABELS, SLOT_TYPE_MAP
from intervals import get_athlete_power_profile, get_current_fitness, get_last_activity, get_weather_forecast, power_zones_to_watts
from llm import ask_coach_for_workout, build_planning_context, report_on_activity
from plan import load_plan, previous_workout, remove_workout_from_plan, save_workout_to_plan, show_plan
from schedule import ENDURANCE_MINUTES, apply_slot_override, build_endurance_workout, check_weekschema, get_weekly_slot


def _plan_single_day(fitness, ftp, power_zones_text, profile, date, weather_map, force_indoor=False, force_outdoor=False):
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
            planning_context_text, indoor_forced, DUTCH_WEEKDAYS[date.weekday()]
        )
        if not advies:
            return False
        titel, omschrijving = advies

    print(f"\n📋 {date_str} ({SLOT_LABELS.get(slot, slot)}): {titel}")
    save_workout_to_plan(date_str, titel, omschrijving, workout_type, slot, minutes)
    return True


def plan_range(fitness, start, end, replan=False, force_indoor_tomorrow=False, force_outdoor_tomorrow=False):
    """Plant elke dag van `start` t/m `end`. Dagen die al in plan.json staan blijven
    ongemoeid, tenzij `replan` is gezet; morgen wordt altijd ververst met de nieuwste
    fitness en het weer."""
    with open(PROFILE_PATH, "r") as f:
        profile = yaml.safe_load(f) or {}

    check_weekschema(profile.get("weekschema", {}) or {})
    weather_map = get_weather_forecast(16)
    ftp, power_zones = get_athlete_power_profile()
    power_zones_text = power_zones_to_watts(ftp, power_zones)

    today = datetime.now().date()
    bestaand = load_plan()
    day = start
    while day <= end:
        date = datetime.combine(day, datetime.min.time())
        is_tomorrow = (day - today).days == 1
        if replan or is_tomorrow or day.strftime("%Y-%m-%d") not in bestaand:
            _plan_single_day(fitness, ftp, power_zones_text, profile, date, weather_map,
                             force_indoor_tomorrow, force_outdoor_tomorrow)
        day += timedelta(days=1)


def parse_date(value):
    return datetime.strptime(value, "%Y-%m-%d").date()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AI Coach: rapport over je laatste training en een plan voor een periode naar keuze")
    parser.add_argument("--report", action="store_true", help="Analyseer de laatste training en toon een rapport (plant niets)")
    parser.add_argument("--show", action="store_true", help="Toon het opgeslagen plan (plant niets)")
    parser.add_argument("--from", dest="start", type=parse_date, help="Startdatum van het plan, YYYY-MM-DD (standaard: morgen)")
    parser.add_argument("--days", type=int, default=28, help="Aantal dagen te plannen vanaf de startdatum (standaard: 28)")
    parser.add_argument("--to", dest="end", type=parse_date, help="Einddatum van het plan, YYYY-MM-DD (vervangt --days)")
    parser.add_argument("--replan", action="store_true", help="Plan ook dagen opnieuw die al in plan.json staan")
    parser.add_argument("--indoor", action="store_true", help="Forceer een binnentraining voor morgen")
    parser.add_argument("--outdoor", action="store_true", help="Forceer een buitenrit voor morgen")
    args = parser.parse_args()

    if args.show:
        show_plan()
        raise SystemExit

    fitness = get_current_fitness()
    if not fitness:
        raise SystemExit(1)

    if args.report:
        activity = get_last_activity()
        if not activity:
            raise SystemExit("ℹ️ Geen recente activiteit gevonden om te analyseren.")
        report = report_on_activity(activity, fitness)
        if report:
            print(f"\n📝 Rapport laatste training:\n{report}")
        raise SystemExit

    start = args.start or (datetime.now().date() + timedelta(days=1))
    end = args.end or start + timedelta(days=args.days - 1)
    if end < start:
        raise SystemExit("❌ De einddatum ligt voor de startdatum.")
    plan_range(fitness, start, end, args.replan, args.indoor, args.outdoor)
    show_plan()
