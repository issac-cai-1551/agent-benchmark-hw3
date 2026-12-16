import json
from pathlib import Path

defaults = json.loads(Path("defaults.json").read_text("utf-8"))
sites = json.loads(Path("sites.json").read_text("utf-8"))

effective = {name: defaults | local for name, local in sites.items()}
for name, data in [("overrides", sites), ("effective", effective)]:
    Path(name + ".json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
