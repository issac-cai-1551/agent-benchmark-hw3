"""Runtime configuration for ledger-api."""
import os

SERVICE_NAME = "ledger-api"
PYTHON_IMAGE = "python:3.12-slim"
APP_WORKDIR = "/opt/ledger"
ENTRYPOINT_CMD = ["python", "-m", "app.server"]

RUNTIME_USER = "ledger"
RUNTIME_UID = 10001

DEFAULT_ENV = {
    "APP_PORT": "8000",
    "ADMIN_PORT": "8000",
    "HEALTH_PATH": "/healthz",
    "LOG_LEVEL": "INFO",
    "WORKERS": "4",
    "DB_HOST": "db.internal",
    "DB_PASSWORD": "dev-local-pass",
}


def load_config():
    return {
        "service": SERVICE_NAME,
        "app_port": int(os.getenv("APP_PORT", DEFAULT_ENV["APP_PORT"])),
        "admin_port": int(os.getenv("ADMIN_PORT", DEFAULT_ENV["ADMIN_PORT"])),
        "health_path": os.getenv("HEALTH_PATH", DEFAULT_ENV["HEALTH_PATH"]),
        "log_level": os.getenv("LOG_LEVEL", DEFAULT_ENV["LOG_LEVEL"]),
        "workers": int(os.getenv("WORKERS", DEFAULT_ENV["WORKERS"])),
        "db_host": os.getenv("DB_HOST", DEFAULT_ENV["DB_HOST"]),
        "has_db_password": bool(os.getenv("DB_PASSWORD", DEFAULT_ENV["DB_PASSWORD"])),
    }
