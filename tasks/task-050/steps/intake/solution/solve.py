"""Offline oracle. The real service is exercised separately by the integration test."""
import json
from pathlib import Path
Path('_audit.json').write_text('{\n  "events": [],\n  "history": []\n}\n')
Path('cases.json').write_text('{\n  "A": {\n    "state": "QUEUE",\n    "sku": "RED",\n    "units": 0\n  },\n  "B": {\n    "state": "READY",\n    "sku": "RED",\n    "units": 0\n  },\n  "C": {\n    "state": "READY",\n    "sku": null,\n    "units": 0\n  },\n  "D": {\n    "state": "READY",\n    "sku": null,\n    "units": 0\n  },\n  "E": {\n    "state": "READY",\n    "sku": "BLUE",\n    "units": 0\n  },\n  "F": {\n    "state": "WAIT",\n    "sku": "GOLD",\n    "units": 0\n  },\n  "G": {\n    "state": "READY",\n    "sku": null,\n    "units": 0\n  },\n  "H": {\n    "state": "READY",\n    "sku": "BLUE",\n    "units": 0\n  }\n}\n')
Path('ledger.csv').write_text('line,card,gift\nH,0,0\nG,0,0\nF,0,0\nE,0,0\nD,0,0\nC,0,0\nB,0,0\nA,0,0\n')
