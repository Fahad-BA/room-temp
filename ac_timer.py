"""Every minute via n8n: turn an AC off when its sleep timer expires.

Timers are set from DayTracker's home remote and stored in
/home/fahad/thermo-guard/timers.json:
{"hall": {"off_at": <epoch>, "minutes": 15}, "room": {...}}
"""
import json
import subprocess
import sys
import time

sys.path.insert(0, "/home/fahad/n8n/scripts")
from alert import notify_fahad

FILE = "/home/fahad/thermo-guard/timers.json"
NAMES = {"hall": "الصالة", "room": "الغرفة"}


def load():
    try:
        return json.load(open(FILE))
    except Exception:
        return {}


def save(data):
    json.dump(data, open(FILE, "w"), ensure_ascii=False)


def ac_power(room):
    out = subprocess.run(
        ["python3", "/home/fahad/thermo-guard/tuya.py", "status", "ac_" + room],
        capture_output=True, text=True, timeout=60,
    ).stdout
    for item in json.loads(out):
        if item["code"] == "power":
            return str(item["value"]) == "1"
    return False


def main():
    timers = load()
    changed = False
    for room, t in list(timers.items()):
        if not t or time.time() < t.get("off_at", 0):
            continue
        del timers[room]
        changed = True
        try:
            if ac_power(room):
                subprocess.run(
                    ["python3", "/home/fahad/thermo-guard/tuya.py", "ac", "ac_" + room, "power", "0"],
                    capture_output=True, text=True, timeout=60,
                )
                notify_fahad(
                    f"⏲️ طفى مكيف {NAMES[room]} — انتهى مؤقت الإطفاء ({t.get('minutes')} د).",
                    source="ac timer",
                )
        except Exception as e:
            print("timer error", room, e)
    if changed:
        save(timers)


if __name__ == "__main__":
    main()
