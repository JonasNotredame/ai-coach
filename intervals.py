from datetime import datetime, timedelta
import requests
from requests.auth import HTTPBasicAuth
from config import API_KEY, ATHLETE_ID, RAIN_WEATHER_CODES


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
