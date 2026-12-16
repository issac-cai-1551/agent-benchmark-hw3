import json
from pathlib import Path

defaults = json.loads(Path("defaults.json").read_text("utf-8"))
sites = json.loads(Path("sites.json").read_text("utf-8"))

for site in "ABC":
    sites[site]["slot_minutes"] = 60
for site in "AD":
    sites[site]["reminders"] = False
for site in "BC":
    sites[site]["max_active"] = 5
sites["D"]["max_active"] = 6

sites["A"]["slot_minutes"] = 60
sites["B"]["max_active"] = 2
sites["C"].pop("slot_minutes", None)
sites["D"]["slot_minutes"] = 30
sites["D"].pop("max_active", None)

effective = {name: defaults | local for name, local in sites.items()}
for name, data in [("overrides", sites), ("effective", effective)]:
    Path(name + ".json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
