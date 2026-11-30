"""Mock frost-alert API: a proof-of-concept stand-in for a real weather service.

Run:   python3 mock_frost_api.py          (serves on http://localhost:8000)
Try:   http://localhost:8000/frost-alerts?farm_id=farm-001
       http://localhost:8000/frost-alerts?farm_id=farm-001&scenario=clear

All data is invented. Nothing here talks to a real weather provider.
"""
import json
import sys
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

# The "farms" this mock knows about.
FARMS = {
    "farm-001": {"name": "Hill Farm", "lat": 51.75, "lon": -1.26},
    "farm-002": {"name": "Valley Orchard", "lat": 52.20, "lon": 0.12},
}

# Fixed overnight minimum temperatures (deg C) for the seven days of next week.
SCENARIOS = {
    "frost": [4, 2, -1, -3, -2, 1, 3],
    "clear": [7, 6, 8, 5, 6, 7, 6],
}
WIND_KPH = [12, 9, 6, 4, 5, 10, 14]


def frost_risk(min_temp):
    """Turn a minimum temperature into a plain-language risk label."""
    if min_temp > 2:
        return "none"
    if min_temp > 0:
        return "possible"
    if min_temp > -2:
        return "light"
    return "hard"


def next_monday(today):
    days_ahead = (7 - today.weekday()) % 7 or 7
    return today + timedelta(days=days_ahead)


def build_alert(farm_id, scenario):
    farm = FARMS[farm_id]
    start = next_monday(date.today())
    days = []
    for i, temp in enumerate(SCENARIOS[scenario]):
        day = start + timedelta(days=i)
        risk = frost_risk(temp)
        days.append(
            {
                "date": day.isoformat(),
                "weekday": day.strftime("%A"),
                "min_temp_c": temp,
                "wind_kph": WIND_KPH[i],
                "frost_risk": risk,
            }
        )

    hard = [d for d in days if d["frost_risk"] == "hard"]
    light = [d for d in days if d["frost_risk"] == "light"]
    if hard:
        level = "warning"
        names = " and ".join(d["weekday"] for d in hard)
        summary = f"Hard frost likely on {names} night."
        action = "Cover frost-sensitive crops and protect irrigation pipes before dusk."
    elif light:
        level = "watch"
        summary = f"Light frost possible on {light[0]['weekday']} night."
        action = "Check forecasts again two days ahead."
    else:
        level = "none"
        summary = "No frost expected next week."
        action = "No action needed."

    return {
        "is_mock": True,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "farm": {
            "id": farm_id,
            "name": farm["name"],
            "location": {"lat": farm["lat"], "lon": farm["lon"]},
        },
        "period": {"from": days[0]["date"], "to": days[-1]["date"]},
        "alert": {"level": level, "summary": summary, "recommended_action": action},
        "days": days,
    }


class Handler(BaseHTTPRequestHandler):
    def _send(self, status, body):
        data = json.dumps(body, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urlparse(self.path)
        query = parse_qs(url.query)

        if url.path != "/frost-alerts":
            return self._send(404, {"error": "not_found", "message": "Try /frost-alerts?farm_id=farm-001"})

        farm_id = query.get("farm_id", [None])[0]
        scenario = query.get("scenario", ["frost"])[0]

        if not farm_id:
            return self._send(400, {"error": "missing_farm_id", "message": "Add ?farm_id=farm-001 to the request."})
        if farm_id not in FARMS:
            return self._send(404, {"error": "unknown_farm", "message": f"No farm with id '{farm_id}'."})
        if scenario not in SCENARIOS:
            return self._send(400, {"error": "unknown_scenario", "message": "Use scenario=frost or scenario=clear."})

        return self._send(200, build_alert(farm_id, scenario))

    def log_message(self, fmt, *args):
        print(f"{self.command} {self.path} -> {args[1]}")


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    print(f"Mock frost API running on http://localhost:{port}/frost-alerts?farm_id=farm-001")
    HTTPServer(("0.0.0.0", port), Handler).serve_forever()
