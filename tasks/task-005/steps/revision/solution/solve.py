import csv
import json
from pathlib import Path

import json

def compute(wd):
    data = json.loads((wd / "members.json").read_text(encoding="utf-8"))
    as_of = data["as_of"]
    rows, unverified = [], []
    counts = {"ACTIVE": 0, "EXPIRED": 0, "UNVERIFIED": 0}
    for m in sorted(data["members"], key=lambda x: x["id"]):
        if m["expires"] < as_of:
            state = "EXPIRED"
        elif m["plan"] == "student" and not m["student_verified"]:
            state = "UNVERIFIED"
            unverified.append([m["id"]])
        else:
            state = "ACTIVE"
        counts[state] += 1
        rows.append([m["id"], m["name"], m["plan"], state])
    return {"registry.csv": ("csv", ["id", "name", "plan", "state"], rows),
            "unverified.csv": ("csv", ["id"], unverified),
            "counts.json": ("json", {k: str(v) for k, v in counts.items()})}


def main():
    wd = Path.cwd()
    data = compute(wd)
    for fname, spec in data.items():
        p = wd / fname
        if spec[0] == "csv":
            with p.open("w", encoding="utf-8", newline="") as f:
                w = csv.writer(f, lineterminator="\n")
                w.writerow(spec[1])
                w.writerows(spec[2])
        else:
            p.write_text(json.dumps(spec[1], ensure_ascii=False, sort_keys=True, indent=2) + '\n', encoding="utf-8", newline='\n')


if __name__ == "__main__":
    main()
