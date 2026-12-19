import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location("settings", Path("app/settings.py"))
settings = importlib.util.module_from_spec(spec)
spec.loader.exec_module(settings)

env = dict(settings.DEFAULT_ENV)
env["APP_PORT"] = "8080"
env["ADMIN_PORT"] = "8081"
env["HEALTH_PATH"] = "/readyz"
env.pop("DB_PASSWORD", None)

run_user = f"{settings.RUNTIME_USER}:{settings.RUNTIME_UID}"
ports = sorted({int(env["APP_PORT"]), int(env["ADMIN_PORT"])})
hc_port = int(env["ADMIN_PORT"])
hc_path = env["HEALTH_PATH"]

deploy = Path("deploy")
deploy.mkdir(exist_ok=True)

(deploy / "app.env").write_text(
    "\n".join(f"{k}={v}" for k, v in env.items()) + "\n",
    encoding="utf-8",
)

expose_args = " ".join(str(p) for p in ports)
probe = f"python -m app.server --probe http://127.0.0.1:{hc_port}{hc_path}"
dockerfile = "\n".join(
    [
        f"FROM {settings.PYTHON_IMAGE}",
        f"WORKDIR {settings.APP_WORKDIR}",
        "COPY app ./app",
        f"RUN useradd -u {settings.RUNTIME_UID} -m {settings.RUNTIME_USER}",
        f"USER {run_user}",
        f"EXPOSE {expose_args}",
        f"HEALTHCHECK --interval=30s --timeout=5s CMD {probe}",
        f"CMD {json.dumps(settings.ENTRYPOINT_CMD)}",
    ]
)
(deploy / "Dockerfile").write_text(dockerfile + "\n", encoding="utf-8")

manifest = {
    "service": settings.SERVICE_NAME,
    "image_base": settings.PYTHON_IMAGE,
    "workdir": settings.APP_WORKDIR,
    "run_as_user": run_user,
    "ports": ports,
    "healthcheck": {"port": hc_port, "path": hc_path},
    "env": env,
    "secret_env": ["DB_PASSWORD"],
}
(deploy / "container.json").write_text(
    json.dumps(manifest, indent=2) + "\n",
    encoding="utf-8",
)
