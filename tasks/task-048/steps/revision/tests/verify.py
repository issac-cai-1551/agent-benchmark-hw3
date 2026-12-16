"""Use a trusted edit list rather than any previous agent snapshot for scoring."""
import csv
import hashlib
import io
import json
import re
from pathlib import Path


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate JSON key")
    return dict(pairs)


def read(name):
    path = Path(name)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 1_000_000:
        raise ValueError("missing, oversized or nonregular: " + name)
    return path.read_bytes()


def expected_chapters(spec):
    anchors = dict(spec["original"])
    for key, (title, at) in spec.get("new_marks", {}).items():
        (instance, start), = [(i, a) for i, _, a, b in spec["review_cut"] if a <= at < b]
        anchors[key] = [title, instance, at - start]
    starts = {i: a for i, _, a, _ in spec["timeline"]}
    expected = []
    for key, (title, instance, offset) in anchors.items():
        if instance in starts:
            expected.append(dict(chapter_id=key, title=title, instance_id=instance,
                                 offset_sec=offset, at_sec=starts[instance] + offset))
    return sorted(expected, key=lambda m: (m["at_sec"], m["chapter_id"]))


def check(spec, expected):
    for name, digest in spec["inputs"].items():
        if hashlib.sha256(read(name)).hexdigest() != digest:
            raise ValueError("input modified: " + name)
    rows = csv.reader(io.StringIO(read("timeline.csv").decode("utf-8-sig"), newline=""), strict=True)
    if next(rows, None) != ["instance_id", "asset_id", "start_sec", "end_sec"]:
        raise ValueError("timeline header")
    spans = {}
    end = 0
    for row in rows:
        if len(row) != 4 or not all(re.fullmatch(r"[0-9]+", t) for t in row[2:]):
            raise ValueError("invalid timeline row")
        instance, asset, start, stop = row
        start, stop = int(start), int(stop)
        if start != end or stop <= start or instance in spans:
            raise ValueError("gap, overlap or repeated instance")
        index = len(spans)
        if index >= len(spec["timeline"]) or [instance, asset, start, stop] != spec["timeline"][index]:
            raise ValueError(f"wrong timeline row {index + 1}")
        spans[instance] = (start, stop)
        end = stop
    if len(spans) != len(spec["timeline"]):
        raise ValueError("missing clip")

    doc = json.loads(read("chapters.json").decode("utf-8-sig"), object_pairs_hook=unique)
    if type(doc) is not dict or doc.keys() != {"total_sec", "chapters"}:
        raise ValueError("invalid index fields")
    if type(doc["total_sec"]) is not int or doc["total_sec"] != end:
        raise ValueError("total duration")
    marks = doc["chapters"]
    if type(marks) is not list or len(marks) != len(expected):
        raise ValueError("chapter count")
    errors = []
    for actual, target in zip(marks, expected):
        if type(actual) is not dict or actual.keys() != target.keys():
            raise ValueError("chapter fields")
        key = target["chapter_id"]
        if any(type(actual[k]) is not type(v) for k, v in target.items()):
            raise ValueError(key + ": field type")
        if actual["chapter_id"] != key:
            errors.append(key + ": identity or order")
            continue
        for field in ("title", "instance_id", "offset_sec", "at_sec"):
            if actual[field] != target[field]:
                errors.append(key + ": " + field)
        instance = actual["instance_id"]
        if instance not in spans:
            errors.append(key + ": unknown clip")
            continue
        a, b = spans[instance]
        if not (a <= actual["at_sec"] < b and a + actual["offset_sec"] == actual["at_sec"]):
            errors.append(key + ": inconsistent with timeline")
    return errors


if __name__ == "__main__":
    try:
        spec = json.loads(Path(__file__).with_name("rules.json").read_text("utf-8"))
        expected = expected_chapters(spec)
        try:
            errors = check(spec, expected)
        except (ValueError, RecursionError, csv.Error) as exc:
            errors = [str(exc)]
        print(json.dumps(dict(expected_seconds=spec["timeline"][-1][-1],
                              expected_chapters=len(expected), errors=errors)))
        raise SystemExit(int(bool(errors)))
    except Exception as exc:
        print(json.dumps({"verifier_error": type(exc).__name__}))
        raise SystemExit(2)
