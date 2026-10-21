import os
from dotenv import load_dotenv

load_dotenv()

RAW_ATHLETE_ID = os.getenv("INTERVALS_ATHLETE_ID")
API_KEY = os.getenv("INTERVALS_API_KEY")

# Alleen omringende spaties strippen: de 'i'-prefix hoort bij het athlete ID
ATHLETE_ID = RAW_ATHLETE_ID.strip() if RAW_ATHLETE_ID else None

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/chat")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5-coder:32b")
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
