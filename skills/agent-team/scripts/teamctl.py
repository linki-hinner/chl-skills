#!/usr/bin/env python3
"""Host-neutral dispatcher for agent-team workers.

The host agent only runs shell commands. This script starts a worker in a
detached process, writes a file-based contract, and reports status as JSON.
It also exposes the ticket graph (frontier), per-ticket git worktrees, and
integration merges so the host can run independent tickets in parallel.

Worker contract (in the prompt footer):
  <feature>/rounds/<name>-progress.md   heartbeat + checklist
  <feature>/prompts/<name>.DONE         final action
  <feature>/prompts/<name>.BLOCKED      blocked, with a question
  <feature>/prompts/<name>.exit.txt     process exit code
  <feature>/rounds/<name>-meta.json     dispatcher metadata

Commands:
  dispatch/status/wait/collect/kill/list  worker lifecycle
  frontier                                ready tickets from issues/*.md
  prototype                               optional prototype.md record (only when the user asked to keep one) + print budget
  worktree create/list/remove             one worktree per ticket
  merge                                   merge worker branch into integration
  smoke/doctor                            channel and environment checks
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

VERSION = 1
DEFAULT_CONFIG = Path(__file__).with_name("backends.json")
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
FOOTER_MARKER = "## Worker Protocol (auto-added by teamctl)"
TERMINAL_STATES = {"done", "blocked", "failed", "killed", "stalled", "stale"}
EXIT_OK = 0
EXIT_ERROR = 1
EXIT_BLOCKED = 2
EXIT_FAILED = 3
EXIT_TIMEOUT = 4


class TeamctlError(RuntimeError):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def eprint(*args: Any) -> None:
    print(*args, file=sys.stderr)


def read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise TeamctlError(f"file not found: {path}")
    except json.JSONDecodeError as exc:
        raise TeamctlError(f"invalid JSON in {path}: {exc}")
    if not isinstance(data, dict):
        raise TeamctlError(f"expected JSON object in {path}")
    return data


def write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def update_meta(path: Path, **updates: Any) -> dict[str, Any]:
    meta = read_json(path)
    meta.update(updates)
    write_json_atomic(path, meta)
    return meta


def read_optional_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except FileNotFoundError:
        return None


def read_optional_int(path: Path) -> int | None:
    text = read_optional_text(path)
    if text is None:
        return None
    text = text.strip()
    if not text:
        return None
    try:
        return int(text.splitlines()[0].strip())
    except ValueError:
        return None


def file_age_seconds(path: Path) -> float | None:
    try:
        return max(0.0, time.time() - path.stat().st_mtime)
    except FileNotFoundError:
        return None


def validate_name(name: str) -> str:
    if not NAME_RE.match(name):
        raise TeamctlError(
            f"invalid name {name!r}; use letters, digits, dot, underscore, hyphen"
        )
    return name


def load_config(path: str | None) -> tuple[Path, dict[str, Any]]:
    config_path = Path(path).expanduser().resolve() if path else DEFAULT_CONFIG
    if not config_path.exists():
        raise TeamctlError(f"backend config not found: {config_path}")
    data = read_json(config_path)
    if not isinstance(data.get("backends"), dict):
        raise TeamctlError(f"config has no backends object: {config_path}")
    return config_path, data


def get_backend(config: dict[str, Any], name: str) -> dict[str, Any]:
    backends = config.get("backends", {})
    backend = backends.get(name)
    if not isinstance(backend, dict):
        available = ", ".join(sorted(backends)) or "(none)"
        raise TeamctlError(f"unknown backend {name!r}; available: {available}")
    if backend.get("enabled", True) is False:
        raise TeamctlError(f"backend {name!r} is disabled in the config")
    return backend


def enabled_backends(config: dict[str, Any]) -> list[str]:
    return [
        name
        for name, backend in config.get("backends", {}).items()
        if isinstance(backend, dict) and backend.get("enabled", True)
    ]


class RunPaths:
    def __init__(self, feature_dir: Path | str, name: str):
        self.feature_dir = Path(feature_dir).expanduser().resolve()
        self.name = validate_name(name)
        self.prompts = self.feature_dir / "prompts"
        self.rounds = self.feature_dir / "rounds"
        self.prompt = self.prompts / f"{self.name}-prompt.md"
        self.done = self.prompts / f"{self.name}.DONE"
        self.blocked = self.prompts / f"{self.name}.BLOCKED"
        self.log = self.prompts / f"{self.name}.exec.log"
        self.exit = self.prompts / f"{self.name}.exit.txt"
        self.progress = self.rounds / f"{self.name}-progress.md"
        self.meta = self.rounds / f"{self.name}-meta.json"
        self.session = self.rounds / f"{self.name}-session.txt"
        self.worker_pid = self.rounds / f"{self.name}-worker.pid"
        self.backend_pid = self.rounds / f"{self.name}-backend.pid"
        suffix = ".cmd" if os.name == "nt" else ".sh"
        self.worker_script = self.rounds / f"{self.name}-worker{suffix}"

    def ensure(self) -> None:
        self.prompts.mkdir(parents=True, exist_ok=True)
        self.rounds.mkdir(parents=True, exist_ok=True)

    def as_dict(self) -> dict[str, str]:
        return {
            "feature_dir": str(self.feature_dir),
            "prompt": str(self.prompt),
            "done": str(self.done),
            "blocked": str(self.blocked),
            "log": str(self.log),
            "exit": str(self.exit),
            "progress": str(self.progress),
            "meta": str(self.meta),
            "session": str(self.session),
            "worker_pid": str(self.worker_pid),
            "backend_pid": str(self.backend_pid),
            "worker_script": str(self.worker_script),
        }


def strip_footer(text: str) -> str:
    index = text.find(FOOTER_MARKER)
    if index >= 0:
        return text[:index].rstrip() + "\n"
    return text


def ensure_footer(prompt_path: Path, paths: RunPaths, workdir: Path) -> None:
    text = prompt_path.read_text(encoding="utf-8-sig", errors="replace")
    if FOOTER_MARKER in text:
        return
    footer = f"""

---

{FOOTER_MARKER}
- Workdir: `{workdir}`
- Progress file: `{paths.progress}`. Create it as the first step; update it after each major step. Its mtime is the heartbeat.
- Final action: write `{paths.done}` with one line: conclusion + artifact paths. Do not stop before writing it.
- If blocked: write `{paths.blocked}` with the question, options, what you tried, and files touched; then exit non-zero.
- Do not ask interactive questions and do not wait for user input.
- Stay inside the workdir; do not modify files outside it.
"""
    prompt_path.write_text(text.rstrip() + footer, encoding="utf-8")


def build_context(paths: RunPaths, workdir: Path, session: str = "") -> dict[str, str]:
    return {
        "workdir": str(workdir),
        "feature_dir": str(paths.feature_dir),
        "prompt": str(paths.prompt),
        "bootstrap": "",
        "name": paths.name,
        "session": session,
        "done": str(paths.done),
        "blocked": str(paths.blocked),
        "progress": str(paths.progress),
        "log": str(paths.log),
        "exit": str(paths.exit),
        "rounds": str(paths.rounds),
        "prompts": str(paths.prompts),
    }


def render_template(template: str, context: dict[str, str]) -> str:
    result = template
    for key, value in context.items():
        result = result.replace("{" + key + "}", str(value))
    remaining = re.search(r"\{[A-Za-z_][A-Za-z0-9_]*\}", result)
    if remaining:
        raise TeamctlError(f"unresolved placeholder in template: {remaining.group(0)}")
    return result


def render_command(template: list[Any], context: dict[str, str]) -> list[str]:
    if not template:
        raise TeamctlError("backend command is empty")
    return [render_template(str(item), context) for item in template]


def build_bootstrap(config: dict[str, Any], context: dict[str, str], extra: str = "") -> str:
    template = config.get(
        "bootstrap_template",
        "You are a worker agent. Read the full task instructions at {prompt} "
        "and execute them. Work in {workdir}. Do not ask questions.",
    )
    text = render_template(str(template), context)
    if extra:
        text = text.rstrip() + "\n\n" + extra
    return text


def prepare_command(command: list[str]) -> list[str] | str:
    if not command:
        raise TeamctlError("empty command")
    cmd = list(command)
    resolved = shutil.which(cmd[0]) or cmd[0]
    if os.name == "nt" and Path(resolved).suffix.lower() in {".cmd", ".bat"}:
        inner = subprocess.list2cmdline([resolved] + cmd[1:])
        # cmd.exe strips the outer pair of quotes; this form preserves quoted
        # arguments that contain spaces (e.g. a workdir with spaces).
        return f'"{os.environ.get("COMSPEC", "cmd.exe")}" /c "{inner}"'
    cmd[0] = resolved
    return cmd


def archive_existing(paths: RunPaths) -> Path | None:
    if not paths.meta.exists():
        return None
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = paths.rounds / "archive" / f"{paths.name}-{stamp}"
    dest.mkdir(parents=True, exist_ok=True)
    for path in [
        paths.meta,
        paths.log,
        paths.exit,
        paths.progress,
        paths.done,
        paths.blocked,
        paths.session,
        paths.worker_pid,
        paths.backend_pid,
        paths.worker_script,
    ]:
        if path.exists():
            shutil.move(str(path), str(dest / path.name))
    return dest


def pid_alive(pid: int | None) -> bool:
    if not pid:
        return False
    if os.name == "nt":
        process_query_limited_information = 0x1000
        still_active = 259
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = ctypes.c_void_p
        kernel32.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
        kernel32.GetExitCodeProcess.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_ulong),
        ]
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = kernel32.OpenProcess(
            process_query_limited_information, False, int(pid)
        )
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == still_active
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(int(pid), 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def kill_tree(pid: int | None) -> None:
    if not pid:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            capture_output=True,
            text=True,
        )
        return
    try:
        os.killpg(int(pid), signal.SIGTERM)
    except ProcessLookupError:
        return
    except PermissionError:
        return
    time.sleep(0.5)
    try:
        os.killpg(int(pid), signal.SIGKILL)
    except ProcessLookupError:
        pass


def read_worker_pid(paths: RunPaths, meta: dict[str, Any]) -> int | None:
    pid = meta.get("pid")
    if isinstance(pid, int):
        return pid
    return read_optional_int(paths.worker_pid)


def find_session(line: str, meta: dict[str, Any]) -> str | None:
    pattern = meta.get("session_regex")
    if pattern:
        match = re.search(str(pattern), line)
        if match:
            return match.group(1)
    field = meta.get("session_json_field")
    if field:
        match = re.search(
            r'"' + re.escape(str(field)) + r'"\s*:\s*"([^"]+)"', line
        )
        if match:
            return match.group(1)
        try:
            obj = json.loads(line)
        except Exception:
            obj = None
        if isinstance(obj, dict) and isinstance(obj.get(str(field)), str):
            return obj[str(field)]
    return None


def dispatch_run(
    config: dict[str, Any],
    backend_name: str,
    feature_dir: Path | str,
    name: str,
    workdir: Path | str,
    prompt_source: Path | str,
    *,
    force: bool = False,
    dry_run: bool = False,
    extra_note: str = "",
    resume_session: str = "",
    exit_grace: float = 5.0,
) -> tuple[RunPaths, dict[str, Any], list[str]]:
    backend = get_backend(config, backend_name)
    paths = RunPaths(feature_dir, name)
    workdir_path = Path(workdir).expanduser().resolve()
    if not workdir_path.is_dir():
        raise TeamctlError(f"workdir is not a directory: {workdir_path}")
    prompt_source_path = Path(prompt_source).expanduser()
    if not prompt_source_path.is_absolute():
        prompt_source_path = (Path.cwd() / prompt_source_path).resolve()
    if not prompt_source_path.is_file():
        raise TeamctlError(f"prompt file not found: {prompt_source_path}")
    text = prompt_source_path.read_text(encoding="utf-8-sig", errors="replace")
    if not text.strip():
        raise TeamctlError(f"prompt file is empty: {prompt_source_path}")

    paths.ensure()
    if paths.meta.exists():
        try:
            old_status = compute_status(paths)
        except TeamctlError:
            old_status = {"state": "unknown"}
        if old_status.get("state") in {"running", "starting", "stalled"}:
            raise TeamctlError(
                f"run {paths.name!r} is still active; kill it before re-dispatching"
            )
        if not force:
            raise TeamctlError(
                f"run already exists: {paths.meta}; use a new --name or --force"
            )
    archived = archive_existing(paths) if paths.meta.exists() else None

    # The footer contains run-specific paths. Strip any old footer before
    # writing the canonical prompt for this run.
    text = strip_footer(text)
    paths.prompt.write_text(text, encoding="utf-8")
    ensure_footer(paths.prompt, paths, workdir_path)

    session = resume_session
    context = build_context(paths, workdir_path, session=session)
    bootstrap = build_bootstrap(config, context, extra=extra_note)
    context["bootstrap"] = bootstrap

    command_template = backend.get("resume") if session else backend.get("command")
    if not command_template:
        raise TeamctlError(f"backend {backend_name!r} has no usable command")
    command = render_command(command_template, context)

    meta: dict[str, Any] = {
        "version": VERSION,
        "name": paths.name,
        "backend": backend_name,
        "feature_dir": str(paths.feature_dir),
        "workdir": str(workdir_path),
        "prompt": str(paths.prompt),
        "bootstrap": bootstrap,
        "command": command,
        "prompt_mode": backend.get("prompt_mode", "stdin"),
        "session_regex": backend.get("session_regex"),
        "session_json_field": backend.get("session_json_field"),
        "started_at": utc_now(),
        "state": "dry-run" if dry_run else "starting",
        "exit_grace": exit_grace,
        "pid": None,
        "session": session or None,
        "exit_code": None,
        "resume_of": None,
        "archived": str(archived) if archived else None,
        "paths": paths.as_dict(),
    }
    write_json_atomic(paths.meta, meta)

    if not dry_run:
        launch_worker(paths)
    return paths, meta, command


def launch_worker(paths: RunPaths) -> None:
    script = Path(__file__).resolve()
    python = sys.executable or shutil.which("python") or "python"
    if os.name == "nt":
        command = [
            "cmd.exe",
            "/c",
            "start",
            "",
            "/min",
            python,
            str(script),
            "_worker",
            "--meta",
            str(paths.meta),
        ]
        subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
        )
    else:
        subprocess.Popen(
            [python, str(script), "_worker", "--meta", str(paths.meta)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            start_new_session=True,
        )


def compute_status(paths: RunPaths, heartbeat_timeout: float = 900.0) -> dict[str, Any]:
    meta = read_json(paths.meta)
    done = paths.done.exists()
    blocked = paths.blocked.exists()
    exit_exists = paths.exit.exists()
    exit_code = read_optional_int(paths.exit) if exit_exists else None
    pid = read_worker_pid(paths, meta)
    alive = pid_alive(pid)
    session = read_optional_text(paths.session)
    if session:
        session = session.strip() or None
    session = session or meta.get("session")

    ages = [
        age
        for age in (
            file_age_seconds(paths.progress),
            file_age_seconds(paths.log),
            file_age_seconds(paths.worker_pid),
            file_age_seconds(paths.meta),
        )
        if age is not None
    ]
    last_activity_age = min(ages) if ages else None

    meta_state = str(meta.get("state") or "")
    if meta_state in {"killed", "dry-run"}:
        state = meta_state
    elif done:
        state = "done"
    elif blocked:
        state = "blocked"
    elif exit_exists:
        state = "failed"
    elif alive:
        if last_activity_age is not None and last_activity_age >= heartbeat_timeout:
            state = "stalled"
        else:
            state = "running"
    else:
        if last_activity_age is not None and last_activity_age >= heartbeat_timeout:
            state = "stale"
        elif not pid and (last_activity_age is None or last_activity_age < 10):
            state = "starting"
        else:
            state = "stale"

    return {
        "name": paths.name,
        "backend": meta.get("backend"),
        "state": state,
        "pid": pid,
        "pid_alive": alive,
        "session": session,
        "exit_code": exit_code,
        "started_at": meta.get("started_at"),
        "ended_at": meta.get("ended_at"),
        "last_activity_age_seconds": round(last_activity_age, 1)
        if last_activity_age is not None
        else None,
        "done": done,
        "blocked": blocked,
        "exit": exit_exists,
        "paths": paths.as_dict(),
    }


def human_status(status: dict[str, Any]) -> str:
    lines = [
        f"name: {status['name']}",
        f"backend: {status['backend']}",
        f"state: {status['state']}",
        f"pid: {status['pid']} ({'alive' if status['pid_alive'] else 'not alive'})",
        f"session: {status.get('session') or '-'}",
        f"exit_code: {status.get('exit_code') if status.get('exit_code') is not None else '-'}",
        f"last_activity_age: {status.get('last_activity_age_seconds')}s",
    ]
    paths = status.get("paths", {})
    for key in ("prompt", "progress", "log", "done", "blocked", "exit"):
        lines.append(f"{key}: {paths.get(key)}")
    return "\n".join(lines)


def print_payload(payload: dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(human_status(payload))


def cmd_dispatch(args: argparse.Namespace) -> int:
    config_path, config = load_config(args.config)
    paths, meta, command = dispatch_run(
        config,
        args.backend,
        args.feature_dir,
        args.name,
        args.workdir or Path.cwd(),
        args.prompt,
        force=args.force,
        dry_run=args.dry_run,
        exit_grace=args.exit_grace,
    )
    payload = {
        "state": meta["state"],
        "name": paths.name,
        "backend": args.backend,
        "config": str(config_path),
        "command": command,
        "paths": paths.as_dict(),
        "archived": meta.get("archived"),
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"dispatched {paths.name} via {args.backend}")
        print(f"state: {meta['state']}")
        print(f"meta: {paths.meta}")
        print(f"log: {paths.log}")
        if meta.get("archived"):
            print(f"archived previous run: {meta['archived']}")
    return EXIT_OK


def cmd_worker(args: argparse.Namespace) -> int:
    meta_path = Path(args.meta).expanduser().resolve()
    meta = read_json(meta_path)
    paths = RunPaths(meta["feature_dir"], meta["name"])
    paths.ensure()
    worker_pid = os.getpid()
    paths.worker_pid.write_text(str(worker_pid), encoding="utf-8")
    update_meta(
        meta_path,
        state="running",
        pid=worker_pid,
        worker_started_at=utc_now(),
    )

    command = prepare_command([str(x) for x in meta.get("command", [])])
    prompt_mode = meta.get("prompt_mode", "stdin")
    prompt_path = Path(meta["prompt"])
    workdir = Path(meta["workdir"])
    exit_grace = float(meta.get("exit_grace", 5.0))
    stdin_file = None
    exit_code = EXIT_ERROR
    session_holder = {"value": meta.get("session") or ""}

    try:
        if prompt_mode == "stdin":
            stdin_file = prompt_path.open("r", encoding="utf-8-sig", errors="replace")
            stdin_arg: Any = stdin_file
        else:
            stdin_arg = subprocess.DEVNULL

        with paths.log.open("w", encoding="utf-8", errors="replace") as log:
            log.write(f"[teamctl] worker pid={worker_pid}\n")
            log.write(f"[teamctl] backend={meta.get('backend')} cwd={workdir}\n")
            log.write(f"[teamctl] command={command!r}\n")
            log.flush()
            try:
                popen_kwargs: dict[str, Any] = {}
                if os.name != "nt":
                    popen_kwargs["start_new_session"] = True
                process = subprocess.Popen(
                    command,
                    cwd=str(workdir),
                    stdin=stdin_arg,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    bufsize=1,
                    **popen_kwargs,
                )
            except Exception:
                log.write(traceback.format_exc())
                log.flush()
                paths.exit.write_text(str(EXIT_ERROR), encoding="utf-8")
                update_meta(
                    meta_path,
                    state="failed",
                    exit_code=EXIT_ERROR,
                    ended_at=utc_now(),
                )
                return EXIT_ERROR

            paths.backend_pid.write_text(str(process.pid), encoding="utf-8")

            def reader() -> None:
                assert process.stdout is not None
                for line in process.stdout:
                    log.write(line)
                    log.flush()
                    if not session_holder["value"]:
                        found = find_session(line, meta)
                        if found:
                            session_holder["value"] = found
                            paths.session.write_text(found + "\n", encoding="utf-8")

            reader_thread = threading.Thread(target=reader, daemon=True)
            reader_thread.start()

            completion_at: float | None = None
            while True:
                if completion_at is None and (
                    paths.done.exists() or paths.blocked.exists()
                ):
                    completion_at = time.monotonic()
                rc = process.poll()
                if rc is not None:
                    if not paths.done.exists() and not paths.blocked.exists():
                        # File-system race: the worker may write DONE just after
                        # the process exits. Give it a short grace period.
                        grace_end = time.monotonic() + 2.0
                        while time.monotonic() < grace_end:
                            if paths.done.exists() or paths.blocked.exists():
                                break
                            time.sleep(0.1)
                    exit_code = rc
                    break
                if (
                    completion_at is not None
                    and time.monotonic() - completion_at >= exit_grace
                ):
                    kill_tree(process.pid)
                    exit_code = 0 if paths.done.exists() else EXIT_BLOCKED
                    log.write(
                        f"\n[teamctl] completion file seen; "
                        f"worker still alive after {exit_grace}s, terminated\n"
                    )
                    log.flush()
                    break
                time.sleep(0.5)

            reader_thread.join(timeout=5.0)
            log.write(f"\n[teamctl] exit_code={exit_code}\n")
            log.flush()

    except Exception:
        with paths.log.open("a", encoding="utf-8", errors="replace") as log:
            log.write(traceback.format_exc())
        exit_code = EXIT_ERROR
    finally:
        if stdin_file is not None:
            stdin_file.close()

    session = session_holder["value"]
    paths.exit.write_text(str(exit_code), encoding="utf-8")
    if paths.done.exists():
        state = "done"
    elif paths.blocked.exists():
        state = "blocked"
    else:
        state = "failed"
    update_meta(
        meta_path,
        state=state,
        exit_code=exit_code,
        session=session or None,
        ended_at=utc_now(),
    )
    return 0 if state in {"done", "blocked"} else EXIT_FAILED


def cmd_status(args: argparse.Namespace) -> int:
    paths = RunPaths(args.feature_dir, args.name)
    status = compute_status(paths, args.heartbeat_timeout)
    print_payload(status, args.json)
    return EXIT_OK


def cmd_wait(args: argparse.Namespace) -> int:
    paths = RunPaths(args.feature_dir, args.name)
    deadline = time.monotonic() + max(1.0, args.timeout)
    last: dict[str, Any] | None = None
    while True:
        last = compute_status(paths, args.heartbeat_timeout)
        if last["state"] in TERMINAL_STATES:
            break
        if time.monotonic() >= deadline:
            last["state"] = "timeout"
            break
        time.sleep(max(0.5, args.interval))

    assert last is not None
    if (
        last["state"] in {"done", "blocked"}
        and last.get("exit_code") is None
        and args.exit_grace > 0
    ):
        grace_end = time.monotonic() + args.exit_grace
        while time.monotonic() < grace_end and last.get("exit_code") is None:
            time.sleep(0.5)
            last = compute_status(paths, args.heartbeat_timeout)

    print_payload(last, args.json)
    state = last["state"]
    if state == "done":
        return EXIT_OK
    if state == "blocked":
        return EXIT_BLOCKED
    if state == "timeout":
        return EXIT_TIMEOUT
    return EXIT_FAILED


def tail_text(path: Path, lines: int) -> str:
    text = read_optional_text(path)
    if not text:
        return ""
    return "\n".join(text.splitlines()[-max(1, lines) :])


def cmd_collect(args: argparse.Namespace) -> int:
    paths = RunPaths(args.feature_dir, args.name)
    status = compute_status(paths, args.heartbeat_timeout)
    payload: dict[str, Any] = dict(status)
    done_text = read_optional_text(paths.done)
    blocked_text = read_optional_text(paths.blocked)
    payload["done_text"] = done_text
    payload["blocked_text"] = blocked_text
    if args.tail > 0:
        payload["log_tail"] = tail_text(paths.log, args.tail)

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(human_status(status))
        if done_text:
            print("\nDONE:")
            print(done_text.rstrip())
        if blocked_text:
            print("\nBLOCKED:")
            print(blocked_text.rstrip())
        if args.tail > 0 and payload.get("log_tail"):
            print(f"\nLOG (last {args.tail} lines):")
            print(payload["log_tail"])

    if status["state"] == "done":
        return EXIT_OK
    if status["state"] == "blocked":
        return EXIT_BLOCKED
    return EXIT_FAILED


def cmd_kill(args: argparse.Namespace) -> int:
    paths = RunPaths(args.feature_dir, args.name)
    meta = read_json(paths.meta)
    pid = read_worker_pid(paths, meta)
    backend_pid = read_optional_int(paths.backend_pid)
    if not pid and not backend_pid:
        raise TeamctlError(f"no worker pid recorded for {paths.name}")
    was_alive = bool(
        (pid and pid_alive(pid)) or (backend_pid and pid_alive(backend_pid))
    )
    if not was_alive:
        print(f"worker {pid or '-'} is not running")
        return EXIT_OK
    if backend_pid and pid_alive(backend_pid):
        kill_tree(backend_pid)
    if pid and pid_alive(pid):
        kill_tree(pid)
    update_meta(paths.meta, state="killed", ended_at=utc_now())
    print(f"killed worker {pid} for {paths.name}")
    return EXIT_OK


def cmd_list(args: argparse.Namespace) -> int:
    feature_dir = Path(args.feature_dir).expanduser().resolve()
    rounds = feature_dir / "rounds"
    if not rounds.is_dir():
        raise TeamctlError(f"rounds directory not found: {rounds}")
    rows: list[dict[str, Any]] = []
    for meta_path in sorted(rounds.glob("*-meta.json")):
        try:
            meta = read_json(meta_path)
            name = str(meta.get("name") or meta_path.name)
            paths = RunPaths(feature_dir, name)
            status = compute_status(paths, args.heartbeat_timeout)
            rows.append(status)
        except Exception as exc:
            rows.append(
                {
                    "name": meta_path.stem,
                    "backend": "?",
                    "state": f"unreadable: {exc}",
                    "started_at": "",
                }
            )
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        print(f"{'NAME':<28} {'BACKEND':<10} {'STATE':<10} STARTED")
        for row in rows:
            print(
                f"{str(row.get('name','')):<28} "
                f"{str(row.get('backend') or ''):<10} "
                f"{str(row.get('state') or ''):<10} "
                f"{row.get('started_at') or ''}"
            )
    return EXIT_OK


# ---------------------------------------------------------------------------
# Ticket graph: frontier
# ---------------------------------------------------------------------------


def ticket_field(text: str, label: str) -> str:
    for pattern in (
        rf"^\*\*{re.escape(label)}:?\*\*:?\s*(.*)$",
        rf"^{re.escape(label)}:\s*(.*)$",
    ):
        match = re.search(pattern, text, re.M)
        if match:
            return match.group(1).strip()
    return ""


def split_blockers(raw: str) -> list[str]:
    if not raw or re.search(r"^(none|无|n/a|immediately)", raw.strip(), re.I):
        return []
    parts = re.split(r"[,，、;；]", raw)
    return [part.strip().strip("`*# ") for part in parts if part.strip().strip("`*# ")]


def parse_ticket(path: Path) -> dict[str, Any]:
    text = read_optional_text(path) or ""
    title_match = re.search(r"^#\s+(.*)$", text, re.M)
    number_match = re.match(r"(\d+)", path.stem)
    blocked_raw = ticket_field(text, "Blocked by")
    return {
        "number": number_match.group(1) if number_match else "",
        "title": title_match.group(1).strip() if title_match else path.stem,
        "status": ticket_field(text, "Status") or "unknown",
        "blocked_raw": blocked_raw,
        "blocked_tokens": split_blockers(blocked_raw),
        "blocked_by": [],
        "unresolved": [],
        "file": path.name,
        "path": str(path),
    }


def resolve_blocker(token: str, tickets: list[dict[str, Any]]) -> dict[str, Any] | None:
    cleaned = token.lstrip("#").strip()
    number = re.match(r"(\d+)", cleaned)
    if number:
        for ticket in tickets:
            if ticket["number"] == number.group(1):
                return ticket
    lowered = cleaned.lower()
    for ticket in tickets:
        if lowered and (
            lowered in ticket["title"].lower() or lowered in ticket["file"].lower()
        ):
            return ticket
    return None


def compute_frontier(
    feature_dir: Path, ready_status: str, satisfied: set[str]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    issues = feature_dir / "issues"
    if not issues.is_dir():
        raise TeamctlError(f"issues directory not found: {issues}")
    tickets = [parse_ticket(path) for path in sorted(issues.glob("*.md"))]
    warnings: list[dict[str, Any]] = []
    for ticket in tickets:
        for token in ticket["blocked_tokens"]:
            blocker = resolve_blocker(token, tickets)
            if blocker is None:
                ticket["unresolved"].append(token)
                warnings.append({"ticket": ticket["file"], "unresolved": token})
            else:
                ticket["blocked_by"].append(
                    {
                        "number": blocker["number"],
                        "status": blocker["status"],
                        "file": blocker["file"],
                    }
                )
    ready = []
    for ticket in tickets:
        if ticket["status"] != ready_status or ticket["unresolved"]:
            continue
        if all(blocker["status"] in satisfied for blocker in ticket["blocked_by"]):
            ready.append(ticket)
    return ready, warnings


def cmd_frontier(args: argparse.Namespace) -> int:
    feature_dir = Path(args.feature_dir).expanduser().resolve()
    satisfied = {item.strip() for item in args.satisfied.split(",") if item.strip()}
    ready, warnings = compute_frontier(feature_dir, args.ready_status, satisfied)

    if args.pick:
        if not ready:
            return EXIT_BLOCKED
        print(ready[0]["path"])
        return EXIT_OK

    payload = {
        "feature_dir": str(feature_dir),
        "ready_status": args.ready_status,
        "satisfied": sorted(satisfied),
        "count": len(ready),
        "frontier": ready,
        "warnings": warnings,
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"frontier: {len(ready)} ready ticket(s)")
        for ticket in ready:
            blockers = (
                ", ".join(
                    blocker["number"] or blocker["file"]
                    for blocker in ticket["blocked_by"]
                )
                or "-"
            )
            print(
                f"  {ticket['number'] or '??':>3}  {ticket['file']:<32} "
                f"blocked_by: {blockers}"
            )
        for warning in warnings:
            print(
                f"  warning: {warning['ticket']} has unresolved blocker "
                f"{warning['unresolved']!r}"
            )
    if args.fail_if_empty and not ready:
        return EXIT_BLOCKED
    return EXIT_OK


# ---------------------------------------------------------------------------
# Prototype mode scaffold
# ---------------------------------------------------------------------------

PROTOTYPE_BUDGET: list[tuple[str, str]] = [
    ("时间", "1 个会话 / 1–2 小时（项目可调）"),
    ("范围", "1 条纵向切片，最多 2 个入口"),
    ("测试", "2–3 条基础 TDD 测试（主路径 1 + 关键失败 1）"),
    ("构建", "compile + 单测试类；不跑完整 verify"),
    ("文档", "默认 0 份；用户明确要求留档时才写 prototype.md；不写 ADR/spec/tickets/HANDOVER/验收包"),
    ("评审", "主 agent 自检；不派测试 agent、不做双轴审查"),
    ("提交", "默认不 commit；用户明确要求才提交原型分支"),
]

PROTOTYPE_NEXT_STEPS = [
    "默认不落文档：只保留代码 + 2–3 条测试",
    "跑通一条链路并准备演示",
    "让用户在对话里确认 confirmed / rejected / exploring",
    "confirmed 后进入交付模式；rejected 停止或改方向",
    "仅当用户明确要求留档时，填写并保留 prototype.md",
]


def prototype_template(name: str, timebox: str) -> str:
    return f"""# Prototype: {name}

- 状态：exploring
- 日期：{datetime.now().strftime('%Y-%m-%d')}
- 时间盒：{timebox}

## 目标与非目标
- 验证：
- 不验证：

## 关键假设
- 业务：
- 技术：

## 最小切片
- 入口：
- 链路：
- 结果：

## 怎么跑
```bash
# TODO: 启动命令 / 接口 / 账号
```

## 已验证
-

## 未验证 / 已知问题
-

## 原型约束
- 默认不落文档；本文件仅在用户明确要求留档时使用
- 只做 1 条纵向切片
- 只保留 2–3 条基础 TDD 测试
- 不写 ADR/spec/tickets/HANDOVER/验收包
- 不跑完整 verify、不派测试 agent、不做双轴审查

## 结论
- [ ] confirmed
- [ ] rejected
- [ ] exploring
- 用户确认：
"""


def cmd_prototype(args: argparse.Namespace) -> int:
    feature_dir = Path(args.feature_dir).expanduser().resolve()
    feature_dir.mkdir(parents=True, exist_ok=True)
    path = feature_dir / "prototype.md"
    if path.exists() and not args.force:
        raise TeamctlError(
            f"prototype.md already exists: {path} (use --force to overwrite)"
        )

    name = args.name or feature_dir.name
    path.write_text(prototype_template(name, args.timebox), encoding="utf-8")

    payload = {
        "ok": True,
        "path": str(path),
        "name": name,
        "timebox": args.timebox,
        "budget": {label: value for label, value in PROTOTYPE_BUDGET},
        "next_steps": PROTOTYPE_NEXT_STEPS,
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return EXIT_OK

    print(f"prototype: {path}")
    print("注意：原型默认不落文档；本次生成仅供用户要求的留档。")
    print("原型预算：")
    for label, value in PROTOTYPE_BUDGET:
        print(f"  - {label}：{value}")
    print("下一步：")
    for index, step in enumerate(PROTOTYPE_NEXT_STEPS, start=1):
        print(f"  {index}. {step}")
    return EXIT_OK


# ---------------------------------------------------------------------------
# Git worktrees and integration merges
# ---------------------------------------------------------------------------


def git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    process = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if check and process.returncode != 0:
        detail = (process.stderr or process.stdout or "").strip()
        raise TeamctlError(
            f"git {' '.join(args)} failed ({process.returncode}): {detail}"
        )
    return process


def resolve_repo(repo: str | Path) -> Path:
    path = Path(repo).expanduser().resolve()
    if not path.is_dir():
        raise TeamctlError(f"repo is not a directory: {path}")
    result = git(path, "rev-parse", "--show-toplevel")
    return Path(result.stdout.strip()).resolve()


def current_branch(repo: Path) -> str:
    result = git(repo, "rev-parse", "--abbrev-ref", "HEAD", check=False)
    return result.stdout.strip() or "HEAD"


def git_common_dir(repo: Path) -> Path:
    result = git(
        repo, "rev-parse", "--path-format=absolute", "--git-common-dir", check=False
    )
    if result.returncode == 0 and result.stdout.strip():
        return Path(result.stdout.strip()).resolve()
    result = git(repo, "rev-parse", "--git-common-dir")
    raw = result.stdout.strip()
    path = Path(raw)
    return path.resolve() if path.is_absolute() else (repo / path).resolve()


def worktree_meta_path(feature_dir: Path, name: str) -> Path:
    return RunPaths(feature_dir, name).rounds / f"{name}-worktree.json"


def cmd_worktree_create(args: argparse.Namespace) -> int:
    repo = resolve_repo(args.repo)
    feature_dir = Path(args.feature_dir).expanduser().resolve()
    name = validate_name(args.name)
    base = args.base or current_branch(repo)
    branch = args.branch or f"teamctl/{name}"
    path = (
        Path(args.path).expanduser().resolve()
        if args.path
        else git_common_dir(repo) / "teamctl-worktrees" / name
    )
    if path.exists():
        raise TeamctlError(f"worktree path already exists: {path}")

    branch_exists = (
        git(
            repo,
            "show-ref",
            "--verify",
            "--quiet",
            f"refs/heads/{branch}",
            check=False,
        ).returncode
        == 0
    )
    add_args = ["worktree", "add"]
    if args.force:
        add_args.append("--force")
    if branch_exists:
        add_args += [str(path), branch]
    else:
        add_args += ["-b", branch, str(path), base]
    git(repo, *add_args)

    meta = {
        "name": name,
        "repo": str(repo),
        "path": str(path),
        "branch": branch,
        "base": base,
        "reused_branch": branch_exists,
        "created_at": utc_now(),
    }
    meta_path = worktree_meta_path(feature_dir, name)
    write_json_atomic(meta_path, meta)

    payload = {"created": True, "meta": str(meta_path), **meta}
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"worktree: {path}")
        print(f"branch:   {branch} (base: {base})")
        print(f"meta:     {meta_path}")
    return EXIT_OK


def cmd_worktree_list(args: argparse.Namespace) -> int:
    repo = resolve_repo(args.repo)
    result = git(repo, "worktree", "list", "--porcelain")
    entries: list[dict[str, Any]] = []
    current: dict[str, Any] = {}
    for line in result.stdout.splitlines():
        if not line.strip():
            if current:
                entries.append(current)
                current = {}
            continue
        key, _, value = line.partition(" ")
        if key == "worktree":
            current["path"] = value
        elif key == "HEAD":
            current["head"] = value
        elif key == "branch":
            current["branch"] = value.removeprefix("refs/heads/")
        elif key in {"detached", "bare"}:
            current[key] = True
    if current:
        entries.append(current)

    if args.json:
        print(json.dumps(entries, ensure_ascii=False, indent=2))
    else:
        print(f"{'BRANCH':<32} PATH")
        for entry in entries:
            print(f"{entry.get('branch') or '-':<32} {entry.get('path')}")
    return EXIT_OK


def cmd_worktree_remove(args: argparse.Namespace) -> int:
    repo = resolve_repo(args.repo)
    feature_dir = Path(args.feature_dir).expanduser().resolve()
    name = validate_name(args.name)
    meta_path = worktree_meta_path(feature_dir, name)
    meta = read_json(meta_path) if meta_path.exists() else {}
    path = Path(args.path).expanduser().resolve() if args.path else meta.get("path")
    branch = args.branch or meta.get("branch")
    if not path:
        raise TeamctlError(
            f"no worktree path for {name!r}; pass --path or create it first"
        )

    remove_args = ["worktree", "remove"]
    if args.force:
        remove_args.append("--force")
    remove_args.append(str(path))
    git(repo, *remove_args)
    if args.delete_branch and branch:
        git(repo, "branch", "-D", str(branch))
    if meta_path.exists():
        meta_path.unlink()
    print(f"removed worktree: {path}")
    if args.delete_branch and branch:
        print(f"deleted branch: {branch}")
    return EXIT_OK


def cmd_merge(args: argparse.Namespace) -> int:
    repo = resolve_repo(args.repo)
    feature_dir = Path(args.feature_dir).expanduser().resolve()
    name = validate_name(args.name)
    meta_path = worktree_meta_path(feature_dir, name)
    meta = read_json(meta_path) if meta_path.exists() else {}
    branch = args.branch or meta.get("branch")
    if not branch:
        raise TeamctlError(
            f"no branch for {name!r}; pass --branch or create the worktree first"
        )

    into = args.into or current_branch(repo)
    if current_branch(repo) != into:
        if not args.switch:
            raise TeamctlError(
                f"repo is on {current_branch(repo)!r}, not {into!r}; "
                "pass --switch or check out the integration branch first"
            )
        git(repo, "switch", into)

    if not args.allow_dirty:
        # Ignore untracked files: feature docs live under .scratch/ and are
        # usually untracked. Tracked modifications are the real merge hazard.
        dirty = git(repo, "status", "--porcelain", "--untracked-files=no").stdout.strip()
        if dirty:
            raise TeamctlError(
                "working tree has tracked changes; commit/stash first or pass --allow-dirty"
            )

    before = git(repo, "rev-parse", "HEAD").stdout.strip()
    if args.dry_run:
        payload = {
            "dry_run": True,
            "repo": str(repo),
            "branch": branch,
            "into": into,
            "head": before,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2) if args.json else payload)
        return EXIT_OK

    message = args.message or f"Merge {branch} into {into}"
    merge_args = ["merge"]
    merge_args.append("--ff-only" if args.ff_only else "--no-ff")
    merge_args += ["-m", message, str(branch)]
    result = git(repo, *merge_args, check=False)

    conflicts: list[str] = []
    if result.returncode != 0:
        conflicts = [
            line
            for line in git(
                repo, "diff", "--name-only", "--diff-filter=U", check=False
            ).stdout.splitlines()
            if line.strip()
        ]
        if args.abort_on_conflict:
            git(repo, "merge", "--abort", check=False)
        payload = {
            "ok": False,
            "repo": str(repo),
            "branch": branch,
            "into": into,
            "conflicts": conflicts,
            "aborted": bool(args.abort_on_conflict),
            "output": (result.stdout or "") + (result.stderr or ""),
        }
        merge_meta = feature_dir / "rounds" / f"{name}-merge.json"
        write_json_atomic(merge_meta, payload)
        print(json.dumps(payload, ensure_ascii=False, indent=2) if args.json else payload)
        return EXIT_FAILED

    after = git(repo, "rev-parse", "HEAD").stdout.strip()
    check_ok: bool | None = None
    check_output = ""
    if args.check:
        process = subprocess.run(
            args.check,
            cwd=str(repo),
            shell=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        check_ok = process.returncode == 0
        check_output = (process.stdout or "") + (process.stderr or "")
        if not check_ok and args.abort_on_fail:
            git(repo, "reset", "--hard", before)

    payload = {
        "ok": check_ok is not False,
        "repo": str(repo),
        "branch": branch,
        "into": into,
        "before": before,
        "after": after,
        "message": message,
        "check": args.check,
        "check_ok": check_ok,
        "check_output_tail": "\n".join(check_output.splitlines()[-40:]),
        "reverted": bool(check_ok is False and args.abort_on_fail),
    }
    merge_meta = feature_dir / "rounds" / f"{name}-merge.json"
    write_json_atomic(merge_meta, payload)
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"merged: {branch} -> {into}")
        print(f"before: {before}")
        print(f"after:  {after}")
        if check_ok is not None:
            print(f"check:  {'PASS' if check_ok else 'FAIL'}")
        print(f"meta:   {merge_meta}")
    return EXIT_OK if payload["ok"] else EXIT_FAILED


def run_version(command: list[str], timeout: float = 10.0) -> str:
    try:
        process = subprocess.run(
            prepare_command(command),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        text = (process.stdout or "").strip()
        first = text.splitlines()[0] if text else ""
        return first or f"exit {process.returncode}"
    except Exception as exc:
        return f"ERROR: {exc}"


def cmd_doctor(args: argparse.Namespace) -> int:
    config_path, config = load_config(args.config)
    checks: list[dict[str, Any]] = []
    ok = True

    python_ok = sys.version_info >= (3, 10)
    checks.append(
        {
            "name": "python",
            "ok": python_ok,
            "detail": f"{sys.version.split()[0]} ({sys.executable})",
        }
    )
    ok = ok and python_ok

    checks.append({"name": "config", "ok": True, "detail": str(config_path)})
    checks.append({"name": "script", "ok": True, "detail": str(Path(__file__).resolve())})

    try:
        with tempfile.NamedTemporaryFile(prefix="teamctl-write-", delete=True) as handle:
            handle.write(b"ok")
            handle.flush()
        checks.append(
            {
                "name": "temp-write",
                "ok": True,
                "detail": tempfile.gettempdir(),
            }
        )
    except Exception as exc:
        checks.append({"name": "temp-write", "ok": False, "detail": str(exc)})
        ok = False

    for backend_name in enabled_backends(config):
        backend = config["backends"][backend_name]
        executable = str((backend.get("command") or ["?"])[0])
        resolved = shutil.which(executable)
        version_command = backend.get("version_command")
        version = run_version(version_command) if version_command else "-"
        backend_ok = bool(resolved)
        checks.append(
            {
                "name": f"backend:{backend_name}",
                "ok": backend_ok,
                "detail": f"{resolved or 'not found'}; {version}",
            }
        )
        ok = ok and backend_ok

    if args.json:
        print(
            json.dumps(
                {"ok": ok, "config": str(config_path), "checks": checks},
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        for check in checks:
            mark = "OK" if check["ok"] else "FAIL"
            print(f"[{mark}] {check['name']}: {check['detail']}")
        print(f"\nconfig: {config_path}")
        print(f"backends: {', '.join(enabled_backends(config))}")
    return EXIT_OK if ok else EXIT_ERROR


def cmd_smoke(args: argparse.Namespace) -> int:
    config_path, config = load_config(args.config)
    get_backend(config, args.backend)
    token = f"teamctl-smoke-{int(time.time())}"
    root = Path(tempfile.mkdtemp(prefix="teamctl-smoke-"))
    workdir = root / "work"
    feature = workdir / ".scratch" / "smoke"
    workdir.mkdir(parents=True, exist_ok=True)
    prompt = root / "smoke-prompt.md"
    prompt.write_text(
        "\n".join(
            [
                "# Worker Smoke Test",
                "",
                f"Create a file named `smoke-ok.txt` in the current directory containing exactly `{token}`.",
                "Then write the DONE file as instructed by the Worker Protocol.",
                "Do not do anything else.",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    name = "smoke"
    paths, meta, command = dispatch_run(
        config,
        args.backend,
        feature,
        name,
        workdir,
        prompt,
        force=True,
    )
    deadline = time.monotonic() + max(10.0, args.timeout)
    status: dict[str, Any] = {}
    while True:
        status = compute_status(paths, heartbeat_timeout=max(120.0, args.timeout))
        if status["state"] in TERMINAL_STATES:
            break
        if time.monotonic() >= deadline:
            status["state"] = "timeout"
            break
        time.sleep(2.0)

    if status.get("state") == "done" and status.get("exit_code") is None:
        grace_end = time.monotonic() + 15.0
        while time.monotonic() < grace_end and status.get("exit_code") is None:
            time.sleep(0.5)
            status = compute_status(
                paths, heartbeat_timeout=max(120.0, args.timeout)
            )

    result_path = workdir / "smoke-ok.txt"
    result = read_optional_text(result_path)
    passed = (
        status.get("state") == "done"
        and status.get("exit_code") == 0
        and result is not None
        and result.strip() == token
    )
    payload = {
        "ok": passed,
        "backend": args.backend,
        "state": status.get("state"),
        "exit_code": status.get("exit_code"),
        "result": result.strip() if result else None,
        "expected": token,
        "root": str(root),
        "paths": paths.as_dict(),
        "command": command,
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"[{'PASS' if passed else 'FAIL'}] backend={args.backend} state={status.get('state')}")
        print(f"root: {root}")
        if not passed:
            print(f"log tail:\n{tail_text(paths.log, 40)}")
    if passed and not args.keep:
        shutil.rmtree(root, ignore_errors=True)
    return EXIT_OK if passed else EXIT_ERROR


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="teamctl.py",
        description="Host-neutral agent-team worker dispatcher",
    )
    parser.add_argument("--config", help="path to backends.json")
    parser.add_argument("--version", action="version", version=f"teamctl {VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_run_args(p: argparse.ArgumentParser) -> None:
        p.add_argument("--feature-dir", required=True)
        p.add_argument("--name", required=True)
        p.add_argument("--heartbeat-timeout", type=float, default=900.0)

    dispatch = sub.add_parser("dispatch", help="start a worker")
    dispatch.add_argument("--backend", required=True)
    dispatch.add_argument("--feature-dir", required=True)
    dispatch.add_argument("--name", required=True)
    dispatch.add_argument("--workdir", default=None)
    dispatch.add_argument("--prompt", required=True)
    dispatch.add_argument("--force", action="store_true")
    dispatch.add_argument("--dry-run", action="store_true")
    dispatch.add_argument("--exit-grace", type=float, default=5.0)
    dispatch.add_argument("--json", action="store_true")

    status = sub.add_parser("status", help="show worker status")
    add_run_args(status)
    status.add_argument("--json", action="store_true")

    wait = sub.add_parser("wait", help="wait for a worker")
    add_run_args(wait)
    wait.add_argument("--timeout", type=float, default=120.0)
    wait.add_argument("--interval", type=float, default=5.0)
    wait.add_argument("--exit-grace", type=float, default=10.0)
    wait.add_argument("--json", action="store_true")

    collect = sub.add_parser("collect", help="collect worker result")
    add_run_args(collect)
    collect.add_argument("--tail", type=int, default=20)
    collect.add_argument("--json", action="store_true")

    kill = sub.add_parser("kill", help="kill a worker and its children")
    add_run_args(kill)

    list_cmd = sub.add_parser("list", help="list runs in a feature")
    list_cmd.add_argument("--feature-dir", required=True)
    list_cmd.add_argument("--heartbeat-timeout", type=float, default=900.0)
    list_cmd.add_argument("--json", action="store_true")

    frontier = sub.add_parser("frontier", help="list ready tickets from the issue graph")
    frontier.add_argument("--feature-dir", required=True)
    frontier.add_argument("--ready-status", default="ready-for-agent")
    frontier.add_argument(
        "--satisfied", default="done,test-passed", help="comma-separated unblocking statuses"
    )
    frontier.add_argument("--pick", action="store_true", help="print one ready ticket path")
    frontier.add_argument("--fail-if-empty", action="store_true")
    frontier.add_argument("--json", action="store_true")

    prototype = sub.add_parser(
        "prototype",
        help="create an optional prototype.md record (only when the user asked to keep one) and print the prototype budget",
    )
    prototype.add_argument("--feature-dir", required=True)
    prototype.add_argument("--name", default=None, help="title; defaults to the feature dir name")
    prototype.add_argument("--timebox", default="1–2 小时")
    prototype.add_argument("--force", action="store_true")
    prototype.add_argument("--json", action="store_true")

    worktree = sub.add_parser("worktree", help="create/list/remove git worktrees")
    worktree_sub = worktree.add_subparsers(dest="worktree_command", required=True)

    wt_create = worktree_sub.add_parser("create")
    wt_create.add_argument("--repo", required=True)
    wt_create.add_argument("--feature-dir", required=True)
    wt_create.add_argument("--name", required=True)
    wt_create.add_argument("--base", default=None)
    wt_create.add_argument("--branch", default=None)
    wt_create.add_argument("--path", default=None)
    wt_create.add_argument("--force", action="store_true")
    wt_create.add_argument("--json", action="store_true")

    wt_list = worktree_sub.add_parser("list")
    wt_list.add_argument("--repo", required=True)
    wt_list.add_argument("--json", action="store_true")

    wt_remove = worktree_sub.add_parser("remove")
    wt_remove.add_argument("--repo", required=True)
    wt_remove.add_argument("--feature-dir", required=True)
    wt_remove.add_argument("--name", required=True)
    wt_remove.add_argument("--path", default=None)
    wt_remove.add_argument("--branch", default=None)
    wt_remove.add_argument("--force", action="store_true")
    wt_remove.add_argument("--delete-branch", action="store_true")

    merge = sub.add_parser("merge", help="merge a worker branch into an integration branch")
    merge.add_argument("--repo", required=True)
    merge.add_argument("--feature-dir", required=True)
    merge.add_argument("--name", required=True)
    merge.add_argument("--branch", default=None)
    merge.add_argument("--into", default=None)
    merge.add_argument("--message", default=None)
    merge.add_argument("--check", default=None, help="command to run after merge")
    merge.add_argument("--switch", action="store_true")
    merge.add_argument("--allow-dirty", action="store_true")
    merge.add_argument("--ff-only", action="store_true")
    merge.add_argument("--abort-on-conflict", action="store_true")
    merge.add_argument("--abort-on-fail", action="store_true")
    merge.add_argument("--dry-run", action="store_true")
    merge.add_argument("--json", action="store_true")

    smoke = sub.add_parser("smoke", help="run a real backend smoke test")
    smoke.add_argument("--backend", required=True)
    smoke.add_argument("--timeout", type=float, default=120.0)
    smoke.add_argument("--keep", action="store_true")
    smoke.add_argument("--json", action="store_true")

    doctor = sub.add_parser("doctor", help="check Python, config, backends")
    doctor.add_argument("--json", action="store_true")

    worker = sub.add_parser("_worker", help=argparse.SUPPRESS)
    worker.add_argument("--meta", required=True)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "dispatch":
            return cmd_dispatch(args)
        if args.command == "_worker":
            return cmd_worker(args)
        if args.command == "status":
            return cmd_status(args)
        if args.command == "wait":
            return cmd_wait(args)
        if args.command == "collect":
            return cmd_collect(args)
        if args.command == "kill":
            return cmd_kill(args)
        if args.command == "list":
            return cmd_list(args)
        if args.command == "frontier":
            return cmd_frontier(args)
        if args.command == "prototype":
            return cmd_prototype(args)
        if args.command == "worktree":
            if args.worktree_command == "create":
                return cmd_worktree_create(args)
            if args.worktree_command == "list":
                return cmd_worktree_list(args)
            if args.worktree_command == "remove":
                return cmd_worktree_remove(args)
            raise TeamctlError(f"unknown worktree command: {args.worktree_command}")
        if args.command == "merge":
            return cmd_merge(args)
        if args.command == "smoke":
            return cmd_smoke(args)
        if args.command == "doctor":
            return cmd_doctor(args)
        raise TeamctlError(f"unknown command: {args.command}")
    except TeamctlError as exc:
        eprint(f"teamctl: {exc}")
        return EXIT_ERROR
    except KeyboardInterrupt:
        eprint("teamctl: interrupted")
        return 130


if __name__ == "__main__":
    sys.exit(main())
