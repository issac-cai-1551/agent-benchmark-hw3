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
clips = [c for c in clips if c["instance_id"] != "B"]
markers = [m for m in markers if m["instance_id"] != "B"]

timeline = []
starts = {}
cursor = 0
for clip in clips:
    instance = clip["instance_id"]
    starts[instance] = cursor
    end = cursor + int(clip["duration_sec"])
    timeline.append((instance, clip["asset_id"], cursor, end))
    cursor = end

for key, title, at in [
    ("N01", "老教室的回声", 48), ("N02", "第一次外录", 80),
    ("N03", "校园电台口播", 110), ("N04", "外景手记", 120),
]:
    instance = next(i for i, _, a, b in timeline if a <= at < b)
    markers.append(dict(chapter_id=key, title=title, instance_id=instance, offset_sec=at - starts[instance]))

for marker in markers:
    marker["at_sec"] = starts[marker["instance_id"]] + marker["offset_sec"]
markers.sort(key=lambda m: (m["at_sec"], m["chapter_id"]))

with Path("timeline.csv").open("w", encoding="utf-8", newline="") as f:
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow(["instance_id", "asset_id", "start_sec", "end_sec"])
    writer.writerows(timeline)
result = {"total_sec": cursor, "chapters": markers}
Path("chapters.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
