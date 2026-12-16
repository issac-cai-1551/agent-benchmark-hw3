import csv
import json
from pathlib import Path


def rows(name):
    with Path(name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


clips = rows("clips.csv")
markers = rows("markers.csv")
for m in markers:
    m["offset_sec"] = int(m["offset_sec"])

clips.insert(-1, dict(instance_id="E", asset_id="station_ident", duration_sec=10))
previous = json.loads(Path("chapters.json").read_text("utf-8-sig"))
original_ids = {m["chapter_id"] for m in markers}
markers.extend(m for m in previous["chapters"] if m["chapter_id"] not in original_ids)

timeline = []
starts = {}
cursor = 0
for clip in clips:
    instance = clip["instance_id"]
    starts[instance] = cursor
    end = cursor + int(clip["duration_sec"])
    timeline.append((instance, clip["asset_id"], cursor, end))
    cursor = end

for marker in markers:
    marker["at_sec"] = starts[marker["instance_id"]] + marker["offset_sec"]
markers.sort(key=lambda m: (m["at_sec"], m["chapter_id"]))

with Path("timeline.csv").open("w", encoding="utf-8", newline="") as f:
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow(["instance_id", "asset_id", "start_sec", "end_sec"])
    writer.writerows(timeline)
result = {"total_sec": cursor, "chapters": markers}
Path("chapters.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
