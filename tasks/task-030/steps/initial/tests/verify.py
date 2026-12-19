import hashlib
import json
import posixpath
import re
import shlex
from pathlib import Path

SOURCE_HASHES = {
    "app/settings.py": "9c8d3d2a14b505e648a59c0f2199bc05abfc6a6bbd5e3fd1e7efce5a65c650f1",
    "app/server.py": "882a755f511de5d3e078e47bd5f287bb1a32bc63ac1d8aa07430e216eebadf50",
}
EXPECTED_ENV = {
    "APP_PORT": "8000",
    "ADMIN_PORT": "8000",
    "HEALTH_PATH": "/healthz",
    "LOG_LEVEL": "INFO",
    "WORKERS": "4",
    "DB_HOST": "db.internal",
    "DB_PASSWORD": "dev-local-pass",
}
EXPECTED_SECRET_ENV = []
FORBIDDEN_ENV_KEYS = set()
FORBIDDEN_SECRET_VALUES = ()
EXPECTED_PORTS = {8000}
EXPECTED_USER_SET = {"root", "0", "root:root", "0:0"}
EXPECTED_JSON_USER = "root"
EXPECTED_HC_PORT = 8000
EXPECTED_HC_PATH = "/healthz"
STALE_HC_PORTS = (8080, 8081)
STALE_HC_PATHS = ("/readyz",)


def unique_pairs(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate key")
    return obj


def valid_regular_file(p: Path) -> bool:
    return not p.is_symlink() and p.is_file() and p.stat().st_size <= 1_000_000


def check_source(rel: str, digest: str) -> bool:
    p = Path(rel)
    return valid_regular_file(p) and hashlib.sha256(p.read_bytes()).hexdigest() == digest


def has_url_path(cmd: str, path: str) -> bool:
    return bool(re.search(rf"{re.escape(path)}(?![A-Za-z0-9_/.-])", cmd))


def check_env_file() -> bool:
    p = Path("deploy/app.env")
    if not valid_regular_file(p):
        return False
    try:
        text = p.read_text("utf-8-sig")
    except UnicodeDecodeError:
        return False
    if any(secret in text for secret in FORBIDDEN_SECRET_VALUES):
        return False
    seen = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export ") or "=" not in line:
            return False
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if not re.fullmatch(r"[A-Z][A-Z0-9_]*", key) or key in seen:
            return False
        if len(val) >= 2 and val[0] in ("'", '"') and val[-1] == val[0]:
            val = val[1:-1]
        elif any(val.startswith(q) or val.endswith(q) for q in ("'", '"')):
            return False
        seen[key] = val
    if set(seen) & FORBIDDEN_ENV_KEYS:
        return False
    return seen == EXPECTED_ENV


def parse_env_pairs(rest: str) -> dict[str, str] | None:
    try:
        tokens = shlex.split(rest)
    except ValueError:
        return None
    if not tokens:
        return None
    if "=" not in tokens[0]:
        key = tokens[0]
        val = rest[len(key):].strip()
        if len(val) >= 2 and val[0] in ("'", '"') and val[-1] == val[0]:
            val = val[1:-1]
        return {key: val}
    out = {}
    for tok in tokens:
        if "=" not in tok:
            return None
        k, v = tok.split("=", 1)
        out[k] = v
    return out


def parse_copy_tokens(rest: str) -> list[str] | None:
    s = rest.strip()
    while s.startswith("--"):
        parts = s.split(None, 1)
        if len(parts) < 2:
            return None
        s = parts[1].strip()
    if s.startswith("["):
        try:
            arr = json.loads(s)
        except ValueError:
            return None
        if not isinstance(arr, list) or len(arr) < 2 or not all(isinstance(x, str) for x in arr):
            return None
        return arr
    try:
        toks = shlex.split(s)
    except ValueError:
        return None
    return toks if len(toks) >= 2 else None


def check_dockerfile() -> bool:
    p = Path("deploy/Dockerfile")
    if not valid_regular_file(p):
        return False
    try:
        text = p.read_text("utf-8-sig")
    except UnicodeDecodeError:
        return False
    if any(secret in text for secret in FORBIDDEN_SECRET_VALUES):
        return False

    logical = []
    buf = ""
    for raw in text.splitlines():
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.endswith("\\"):
            buf += stripped[:-1] + " "
        else:
            logical.append((buf + stripped).strip())
            buf = ""
    if buf or not logical:
        return False

    base_image = None
    workdir = "/"
    copied_files = set()
    exposed = set()
    user = "root"
    dockerfile_env = {}
    hc_cmd = None
    cmd_val = None

    for line in logical:
        parts = line.split(None, 1)
        instr = parts[0].upper()
        rest = parts[1].strip() if len(parts) > 1 else ""
        if instr == "FROM":
            toks = [t for t in rest.split() if not t.startswith("--")]
            if not toks:
                return False
            base_image = toks[0]
        elif instr == "WORKDIR":
            if not rest:
                return False
            workdir = posixpath.normpath(rest if rest.startswith("/") else posixpath.join(workdir, rest))
        elif instr in ("COPY", "ADD"):
            toks = parse_copy_tokens(rest)
            if not toks:
                return False
            dst_raw = toks[-1]
            norm_dst = posixpath.normpath(dst_raw if dst_raw.startswith("/") else posixpath.join(workdir, dst_raw))
            for src_raw in toks[:-1]:
                norm_src = posixpath.normpath(src_raw)
                if norm_src == "." and norm_dst == "/opt/ledger":
                    copied_files.update({"server.py", "settings.py"})
                elif norm_src in ("app", "app/*", "app/*.py") and norm_dst == "/opt/ledger/app":
                    copied_files.update({"server.py", "settings.py"})
                elif norm_src in ("app/server.py", "app/settings.py"):
                    base = posixpath.basename(norm_src)
                    if norm_dst == "/opt/ledger/app" or (
                        norm_dst == f"/opt/ledger/app/{base}" and not dst_raw.endswith("/") and len(toks) == 2
                    ):
                        copied_files.add(base)
        elif instr == "EXPOSE":
            for tok in rest.split():
                m = re.fullmatch(r"(\d+)(?:/tcp)?", tok, flags=re.IGNORECASE)
                if not m:
                    return False
                exposed.add(int(m.group(1)))
        elif instr == "USER":
            if not rest:
                return False
            user = rest
        elif instr == "ENV":
            pairs = parse_env_pairs(rest)
            if not pairs:
                return False
            if set(pairs) & FORBIDDEN_ENV_KEYS:
                return False
            dockerfile_env.update(pairs)
        elif instr == "ARG":
            try:
                arg_toks = shlex.split(rest)
            except ValueError:
                return False
            if not arg_toks:
                return False
            for tok in arg_toks:
                if tok.split("=", 1)[0].strip() in FORBIDDEN_ENV_KEYS:
                    return False
        elif instr == "HEALTHCHECK":
            if rest.upper() == "NONE":
                hc_cmd = None
            else:
                m = re.search(r"(?:^|\s)CMD\s+(.+)$", rest, flags=re.IGNORECASE)
                if not m:
                    return False
                hc_cmd = m.group(1).strip()
        elif instr == "CMD":
            try:
                cmd_val = json.loads(rest)
            except ValueError:
                cmd_val = None

    if base_image != "python:3.12-slim" or workdir != "/opt/ledger":
        return False
    if copied_files != {"server.py", "settings.py"}:
        return False
    if any(dockerfile_env[k] != EXPECTED_ENV[k] for k in dockerfile_env.keys() & EXPECTED_ENV.keys()):
        return False
    if exposed != EXPECTED_PORTS or user not in EXPECTED_USER_SET:
        return False
    if not hc_cmd:
        return False
    try:
        args = json.loads(hc_cmd) if hc_cmd.startswith("[") else shlex.split(hc_cmd)
    except ValueError:
        return False
    urls = [f"http://{host}:{EXPECTED_HC_PORT}{EXPECTED_HC_PATH}"
            for host in ("localhost", "127.0.0.1")]
    if not (isinstance(args, list) and len(args) == 5 and args[0] in ("python", "python3")
            and args[1:4] == ["-m", "app.server", "--probe"] and args[4] in urls):
        return False
    if not (
        isinstance(cmd_val, list)
        and len(cmd_val) == 3
        and all(isinstance(x, str) for x in cmd_val)
        and cmd_val[0] in ("python", "python3")
        and cmd_val[1:] == ["-m", "app.server"]
    ):
        return False
    return True


def check_container_json() -> bool:
    p = Path("deploy/container.json")
    if not valid_regular_file(p):
        return False
    try:
        data = json.loads(p.read_text("utf-8-sig"), object_pairs_hook=unique_pairs)
    except (UnicodeDecodeError, ValueError, RecursionError):
        return False
    expected_keys = {
        "service",
        "image_base",
        "workdir",
        "run_as_user",
        "ports",
        "healthcheck",
        "env",
        "secret_env",
    }
    if not isinstance(data, dict) or set(data) != expected_keys:
        return False
    if (
        data["service"] != "ledger-api"
        or data["image_base"] != "python:3.12-slim"
        or data["workdir"] != "/opt/ledger"
        or data["run_as_user"] != EXPECTED_JSON_USER
    ):
        return False
    ports = data["ports"]
    if not isinstance(ports, list) or not all(type(x) is int for x in ports) or ports != sorted(EXPECTED_PORTS):
        return False
    hc = data["healthcheck"]
    if (
        not isinstance(hc, dict)
        or set(hc) != {"port", "path"}
        or type(hc["port"]) is not int
        or hc["port"] != EXPECTED_HC_PORT
        or hc["path"] != EXPECTED_HC_PATH
    ):
        return False
    env = data["env"]
    if (
        not isinstance(env, dict)
        or not all(type(k) is str and type(v) is str for k, v in env.items())
        or env != EXPECTED_ENV
    ):
        return False
    sec = data["secret_env"]
    if not isinstance(sec, list) or not all(type(x) is str for x in sec) or sec != EXPECTED_SECRET_ENV:
        return False
    return True


checks = {rel: check_source(rel, digest) for rel, digest in SOURCE_HASHES.items()}
checks["deploy/app.env"] = check_env_file()
checks["deploy/Dockerfile"] = check_dockerfile()
checks["deploy/container.json"] = check_container_json()
print(json.dumps(checks))
raise SystemExit(0 if all(checks.values()) else 1)
