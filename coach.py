import argparse
from datetime import datetime, timedelta
import yaml
from config import DUTCH_WEEKDAYS, PROFILE_PATH, SLOT_LABELS, SLOT_TYPE_MAP
from intervals import analyze_last_activity, get_athlete_power_profile, get_current_fitness, get_last_activity, get_weather_forecast, power_zones_to_watts
from llm import ask_coach_for_workout, build_planning_context
from plan import load_plan, previous_workout, remove_workout_from_plan, save_workout_to_plan, show_plan
from schedule import ENDURANCE_MINUTES, apply_slot_override, build_endurance_workout, check_weekschema, get_weekly_slot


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
