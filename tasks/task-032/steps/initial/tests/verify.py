import ast
import csv
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

SAMPLES_SHA256 = "7bb73b57e6cfb31856b9a3b8b33bbc791e680dc055efa3c418072bf7c3edde7d"
EXPECTED_VERSION = "1.0.0"
EXPECTED_CLI_NAME = "data-clean"
EXPECTED_DEFAULT_FMT = "csv"
OPPOSITE_FMT = "jsonl"

PROBE_INPUT = "901 | Zoe | 42\nbad line\n902 |   | 10\n903 | Max | 0\n904 | Kai | -3\n"
PROBE_EXPECTED = [
    {"id": "901", "user": "Zoe", "score": 42},
    {"id": "903", "user": "Max", "score": 0},
]
SAMPLE_EXPECTED = [
    {"id": "101", "user": "Alice", "score": 88},
    {"id": "103", "user": "Carol", "score": 95},
    {"id": "106", "user": "Eve", "score": 0},
]


def unique_pairs(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate key")
    return obj


def valid_regular_file(p: Path) -> bool:
    try:
        return not p.is_symlink() and p.is_file() and p.stat().st_size <= 1_000_000
    except OSError:
        return False


def subproc_env(work: Path) -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str((work / "src").resolve())
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def run_py(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    cmd = [sys.executable, "-B", *args]
    return subprocess.run(
        cmd,
        cwd=cwd,
        env=subproc_env(cwd),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=8,
    )


def check_output_format(stdout: str, fmt: str, expected_rows: list[dict]) -> bool:
    if fmt == "csv":
        try:
            rows = list(csv.reader(io.StringIO(stdout), strict=True))
        except csv.Error:
            return False
        while len(rows) > 1 and not rows[-1]:
            rows.pop()
        if not rows or rows[0] != ["id", "user", "score"]:
            return False
        want = [[r["id"], r["user"], str(r["score"])] for r in expected_rows]
        return rows[1:] == want
    if fmt == "jsonl":
        lines = [ln for ln in stdout.splitlines() if ln.strip()]
        if len(lines) != len(expected_rows):
            return False
        parsed = []
        for ln in lines:
            try:
                item = json.loads(ln, object_pairs_hook=unique_pairs)
            except (ValueError, RecursionError):
                return False
            if (
                not isinstance(item, dict)
                or set(item) != {"id", "user", "score"}
                or type(item["id"]) is not str
                or type(item["user"]) is not str
                or type(item["score"]) is not int
            ):
                return False
            parsed.append(item)
        return parsed == expected_rows
    return False


def check_samples() -> bool:
    p = Path("samples/raw_records.txt")
    try:
        return valid_regular_file(p) and hashlib.sha256(p.read_bytes()).hexdigest() == SAMPLES_SHA256
    except OSError:
        return False


def check_init_py() -> bool:
    p = Path("src/cleaner/__init__.py")
    if not valid_regular_file(p):
        return False
    try:
        proc = run_py(["-c", "import cleaner, json; print(json.dumps(getattr(cleaner, '__version__', None)))"], Path.cwd())
    except (OSError, ValueError, UnicodeDecodeError, subprocess.SubprocessError):
        return False
    if proc.returncode != 0 or proc.stderr:
        return False
    try:
        return json.loads(proc.stdout.strip()) == EXPECTED_VERSION
    except ValueError:
        return False


INPROC_CLI_CHECK = """
import contextlib, io, json, sys
from cleaner import cli
if not callable(getattr(cli, "parse_records", None)) or not callable(getattr(cli, "main", None)):
    raise SystemExit(1)
probe_text, probe_path = sys.argv[1], sys.argv[2]
def call_main(argv):
    buf = io.StringIO()
    code = 0
    with contextlib.redirect_stdout(buf):
        try:
            rv = cli.main(argv)
            code = 0 if rv is None else rv
        except SystemExit as exc:
            code = 0 if exc.code is None else exc.code
    return code, buf.getvalue()
c_ver, out_ver = call_main(["--version"])
c_def, out_def = call_main([probe_path])
c_csv, out_csv = call_main([probe_path, "--format", "csv"])
c_jsl, out_jsl = call_main([probe_path, "--format", "jsonl"])
print(json.dumps({
    "parsed": cli.parse_records(probe_text),
    "codes": [c_ver, c_def, c_csv, c_jsl],
    "ver": out_ver.strip(),
    "def": out_def,
    "csv": out_csv,
    "jsonl": out_jsl,
}))
"""


def check_cli_py() -> bool:
    p = Path("src/cleaner/cli.py")
    if not valid_regular_file(p):
        return False
    try:
        with tempfile.TemporaryDirectory() as tmp:
            probe = Path(tmp) / "probe.txt"
            probe.write_text(PROBE_INPUT, "utf-8", newline="\n")
            inproc = run_py(["-c", INPROC_CLI_CHECK, PROBE_INPUT, str(probe)], Path.cwd())
            if inproc.returncode != 0:
                return False
            res = json.loads(inproc.stdout)
            if (
                res["parsed"] != PROBE_EXPECTED
                or res["codes"] != [0, 0, 0, 0]
                or res["ver"] != f"{EXPECTED_CLI_NAME} {EXPECTED_VERSION}"
                or not check_output_format(res["def"], EXPECTED_DEFAULT_FMT, PROBE_EXPECTED)
                or not check_output_format(res["csv"], "csv", PROBE_EXPECTED)
                or not check_output_format(res["jsonl"], "jsonl", PROBE_EXPECTED)
            ):
                return False
            mod_run = run_py(["-m", "cleaner.cli", str(probe)], Path.cwd())
            if mod_run.returncode != 0 or not check_output_format(mod_run.stdout, EXPECTED_DEFAULT_FMT, PROBE_EXPECTED):
                return False
    except (OSError, ValueError, KeyError, TypeError, UnicodeDecodeError, subprocess.SubprocessError):
        return False
    return True


def copy_test_subset(src: Path, dst: Path) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    ign = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo")
    for sub in ("src", "tests", "samples"):
        item = src / sub
        if item.is_dir() and not item.is_symlink():
            shutil.copytree(item, dst / sub, symlinks=True, ignore=ign)


def inject_opposite_default_wrapper(cli_path: Path) -> bool:
    src = cli_path.read_text("utf-8-sig")
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return False
    wrapper = (
        "\n_orig_main_verify = main\n"
        "def main(argv=None):\n"
        "    import sys as _s\n"
        "    _a = _s.argv[1:] if argv is None else list(argv)\n"
        "    if '--format' not in _a and '-f' not in _a and not any(x.startswith(('--format=', '-f=')) for x in _a) and '--version' not in _a:\n"
        f"        _a = _a + ['--format', {OPPOSITE_FMT!r}]\n"
        "    return _orig_main_verify(_a)\n"
    )
    insert_line = None
    for node in tree.body:
        if isinstance(node, ast.If) and any(
            isinstance(sub, ast.Name) and sub.id == "__name__" for sub in ast.walk(node.test)
        ):
            insert_line = node.lineno
            break
    lines = src.splitlines(keepends=True)
    if insert_line is not None:
        mutated = "".join(lines[: insert_line - 1]) + "\n" + wrapper + "\n" + "".join(lines[insert_line - 1 :])
    else:
        mutated = src + "\n" + wrapper
    cli_path.write_text(mutated, "utf-8", newline="\n")
    return True


def check_unit_tests() -> bool:
    p = Path("tests/test_cleaner.py")
    if not valid_regular_file(p):
        return False
    try:
        res = run_py(["-m", "unittest", "discover", "-s", "tests", "-v"], Path.cwd())
        if res.returncode != 0:
            return False
        m = re.search(r"Ran (\d+) tests?\b", res.stderr)
        if not m or int(m.group(1)) < 3:
            return False
        with tempfile.TemporaryDirectory() as tmp:
            w1 = Path(tmp) / "mut_ver"
            copy_test_subset(Path.cwd(), w1)
            init_file = w1 / "src/cleaner/__init__.py"
            if not init_file.is_file():
                return False
            init_file.write_text(init_file.read_text("utf-8-sig") + '\n__version__ = "9.9.9-broken"\n', "utf-8", newline="\n")
            if run_py(["-m", "unittest", "discover", "-s", "tests"], w1).returncode == 0:
                return False

            w2 = Path(tmp) / "mut_fmt"
            copy_test_subset(Path.cwd(), w2)
            cli_file = w2 / "src/cleaner/cli.py"
            if not cli_file.is_file() or not inject_opposite_default_wrapper(cli_file):
                return False
            if run_py(["-m", "unittest", "discover", "-s", "tests"], w2).returncode == 0:
                return False
    except (OSError, ValueError, UnicodeDecodeError, subprocess.SubprocessError):
        return False
    return True


def check_pyproject() -> bool:
    p = Path("pyproject.toml")
    if not valid_regular_file(p):
        return False
    try:
        data = tomllib.loads(p.read_text("utf-8-sig"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        return False
    proj = data.get("project")
    if not isinstance(proj, dict):
        return False
    if (
        proj.get("name") != "cleaner"
        or proj.get("version") != EXPECTED_VERSION
        or not isinstance(proj.get("requires-python"), str)
        or not proj["requires-python"].strip()
    ):
        return False
    scripts = proj.get("scripts")
    return isinstance(scripts, dict) and scripts == {EXPECTED_CLI_NAME: "cleaner.cli:main"}


def normalize_stage_cmd(cmd) -> list[str] | None:
    if (
        not isinstance(cmd, list)
        or len(cmd) < 2
        or not all(isinstance(x, str) and x and "\x00" not in x for x in cmd)
    ):
        return None
    if cmd[0] not in ("python", "python3") or "-c" in cmd[1:]:
        return None
    return cmd[1:]


def has_flag_pair(args: list[str], flag: str, val: str) -> bool:
    return any(args[i] == flag and args[i + 1] == val for i in range(len(args) - 1))


def invokes_cleaner_cli(args: list[str]) -> bool:
    return has_flag_pair(args, "-m", "cleaner.cli") or any(
        Path(x).as_posix() == "src/cleaner/cli.py" for x in args if not x.startswith("-")
    )


def check_pipeline() -> bool:
    p = Path("ci/pipeline.toml")
    if not valid_regular_file(p):
        return False
    try:
        data = tomllib.loads(p.read_text("utf-8-sig"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        return False
    if set(data) != {"pipeline", "stages"}:
        return False
    pipe = data["pipeline"]
    if not isinstance(pipe, dict) or pipe != {
        "package": "cleaner",
        "version": EXPECTED_VERSION,
        "cli_name": EXPECTED_CLI_NAME,
    }:
        return False
    stages = data["stages"]
    if not isinstance(stages, dict) or set(stages) != {"unit_test", "smoke_version", "smoke_default"}:
        return False

    ut = stages["unit_test"]
    sv = stages["smoke_version"]
    sd = stages["smoke_default"]
    if not (isinstance(ut, dict) and isinstance(sv, dict) and isinstance(sd, dict)):
        return False
    if set(ut) != {"cmd"} or set(sv) != {"cmd", "expect_stdout"} or set(sd) != {"cmd", "expect_format"}:
        return False
    if sv["expect_stdout"] != f"{EXPECTED_CLI_NAME} {EXPECTED_VERSION}" or sd["expect_format"] != EXPECTED_DEFAULT_FMT:
        return False

    ut_args = normalize_stage_cmd(ut["cmd"])
    sv_args = normalize_stage_cmd(sv["cmd"])
    sd_args = normalize_stage_cmd(sd["cmd"])
    if not (ut_args and sv_args and sd_args):
        return False
    if not has_flag_pair(ut_args, "-m", "unittest"):
        return False
    if not invokes_cleaner_cli(sv_args) or "--version" not in sv_args:
        return False
    if not invokes_cleaner_cli(sd_args):
        return False
    if any(x in ("--format", "-f") or x.startswith(("--format=", "-f=")) for x in sd_args):
        return False
    if not any(Path(x).as_posix() == "samples/raw_records.txt" for x in sd_args if not x.startswith("-")):
        return False

    try:
        r_ut = run_py(ut_args, Path.cwd())
        r_sv = run_py(sv_args, Path.cwd())
        r_sd = run_py(sd_args, Path.cwd())
    except (OSError, ValueError, UnicodeDecodeError, subprocess.SubprocessError):
        return False
    if r_ut.returncode != 0 or r_sv.returncode != 0 or r_sd.returncode != 0:
        return False
    m = re.search(r"Ran (\d+) tests?\b", r_ut.stderr)
    if not m or int(m.group(1)) < 3:
        return False
    if r_sv.stdout.strip() != sv["expect_stdout"]:
        return False
    return check_output_format(r_sd.stdout, sd["expect_format"], SAMPLE_EXPECTED)


def check_manifest() -> bool:
    p = Path("release/manifest.json")
    if not valid_regular_file(p):
        return False
    try:
        data = json.loads(p.read_text("utf-8-sig"), object_pairs_hook=unique_pairs)
    except (OSError, UnicodeDecodeError, ValueError, RecursionError):
        return False
    expected_keys = {"package", "version", "cli_name", "entrypoint", "default_format", "files"}
    if not isinstance(data, dict) or set(data) != expected_keys:
        return False
    if (
        data["package"] != "cleaner"
        or data["version"] != EXPECTED_VERSION
        or data["cli_name"] != EXPECTED_CLI_NAME
        or data["entrypoint"] != "cleaner.cli:main"
        or data["default_format"] != EXPECTED_DEFAULT_FMT
    ):
        return False
    files = data["files"]
    if not isinstance(files, dict):
        return False
    src_root = Path("src")
    if not src_root.is_dir() or src_root.is_symlink():
        return False
    actual_py = {}
    try:
        for item in sorted(src_root.rglob("*.py")):
            if "__pycache__" in item.parts:
                continue
            if item.is_symlink() or not item.is_file():
                return False
            raw = item.read_bytes()
            actual_py[item.as_posix()] = {
                "sha256": hashlib.sha256(raw).hexdigest(),
                "size": len(raw),
            }
    except OSError:
        return False
    if not {"src/cleaner/__init__.py", "src/cleaner/cli.py"}.issubset(actual_py):
        return False
    if set(files) != set(actual_py):
        return False
    for rel, actual_meta in actual_py.items():
        entry = files[rel]
        if (
            not isinstance(entry, dict)
            or set(entry) != {"sha256", "size"}
            or type(entry["sha256"]) is not str
            or type(entry["size"]) is not int
            or entry != actual_meta
        ):
            return False
    return True


checks = {
    "samples/raw_records.txt": check_samples(),
    "src/cleaner/__init__.py": check_init_py(),
    "src/cleaner/cli.py": check_cli_py(),
    "tests/test_cleaner.py": check_unit_tests(),
    "pyproject.toml": check_pyproject(),
    "ci/pipeline.toml": check_pipeline(),
    "release/manifest.json": check_manifest(),
}
print(json.dumps(checks))
raise SystemExit(0 if all(checks.values()) else 1)
