from pathlib import Path


Path("fees.py").write_text("import argparse\nimport json\nfrom datetime import datetime, timedelta\nfrom pathlib import Path\n\n\ndef load(path):\n    return json.loads(path.read_text(encoding=\"utf-8\"))\n\n\ndef main():\n    parser = argparse.ArgumentParser()\n    parser.add_argument(\"bookings\", type=Path)\n    args = parser.parse_args()\n    records = load(args.bookings)\n    result = []\n    for record in records:\n        advance = datetime.fromisoformat(record[\"starts_at\"]) - datetime.fromisoformat(record[\"cancelled_at\"])\n        late = advance < timedelta(days=1)\n        result.append({\"id\": record[\"id\"], \"fee_yuan\": 30 if late else 0})\n    print(json.dumps(result))\n\n\nif __name__ == \"__main__\":\n    main()\n", encoding="utf-8")
