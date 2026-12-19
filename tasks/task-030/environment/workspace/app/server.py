"""Minimal entrypoint for ledger-api."""
import importlib.util
import json
import pathlib
import sys

try:
    from app import settings
except ImportError:
    _spec = importlib.util.spec_from_file_location(
        "settings", pathlib.Path(__file__).with_name("settings.py")
    )
    settings = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(settings)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    cfg = settings.load_config()
    if "--dump-config" in args:
        print(json.dumps(cfg, sort_keys=True))
        return 0
    print(f"{cfg['service']} listening on {cfg['app_port']} (admin {cfg['admin_port']}{cfg['health_path']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
