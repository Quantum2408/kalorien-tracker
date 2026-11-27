import json
import os
from pathlib import Path

DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
PHOTO_DIR = DATA_DIR / "photos"
DB_PATH = DATA_DIR / "kalorien.db"

# Lokaler Testmodus (ohne Home Assistant): KALORIEN_DEV=1
DEV = os.environ.get("KALORIEN_DEV") == "1"

# Home-Assistant-Ingress leitet Anfragen immer von dieser Adresse weiter
INGRESS_IP = "172.30.32.2"

SUPERVISOR_TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
HA_API = "http://supervisor/core/api"


def load_options() -> dict:
    opts = {"gemini_api_key": "", "gemini_model": "gemini-flash-latest", "sensors": True}
    f = DATA_DIR / "options.json"
    if f.exists():
        try:
            opts.update(json.loads(f.read_text()))
        except Exception:
            pass
    if os.environ.get("GEMINI_API_KEY"):
        opts["gemini_api_key"] = os.environ["GEMINI_API_KEY"]
    return opts


OPTIONS = load_options()
DATA_DIR.mkdir(parents=True, exist_ok=True)
PHOTO_DIR.mkdir(parents=True, exist_ok=True)
