#!/usr/bin/env python3
"""Self-test for teamctl's git/ticket commands (no codex, no network).

Run: python scripts/selftest_teamctl.py
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

TEAMCTL = Path(__file__).resolve().with_name("teamctl.py")


def run(*args: str, cwd: Path | None = None, expect: int = 0) -> subprocess.CompletedProcess[str]:
    process = subprocess.run(
        [sys.executable, str(TEAMCTL), *args],
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if process.returncode != expect:
        raise AssertionError(
            f"expected exit {expect}, got {process.returncode}\n"
            f"args: {args}\nstdout:\n{process.stdout}\nstderr:\n{process.stderr}"
        )
    return process


def git(repo: Path, *args: str, check: bool = True) -> str:
    process = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if check and process.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {process.stderr}")
    return process.stdout.strip()


def write_ticket(feature: Path, filename: str, status: str, blocked: str) -> None:
    issues = feature / "issues"
    issues.mkdir(parents=True, exist_ok=True)
    number, slug = filename.split("-", 1)
    body = (
        f"# {number}: {slug.replace('-', ' ')}\n\n"
        f"**What to build:** test\n\n"
        f"**Blocked by:** {blocked}\n\n"
        f"**Status:** {status}\n"
    )
    (issues / filename).write_text(body, encoding="utf-8")


def main() -> int:
    root = Path(tempfile.mkdtemp(prefix="teamctl-selftest-"))
    repo = root / "repo"
    repo.mkdir()
    git(repo, "init", "-b", "main")
    git(repo, "config", "user.email", "selftest@example.invalid")
    git(repo, "config", "user.name", "teamctl selftest")
    (repo / "base.txt").write_text("base\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "base")
    branch = git(repo, "rev-parse", "--abbrev-ref", "HEAD")

    feature = repo / ".scratch" / "demo"
    write_ticket(feature, "01-alpha.md", "done", "None (can start immediately)")
    write_ticket(feature, "02-beta.md", "ready-for-agent", "01")
    write_ticket(feature, "03-gamma.md", "ready-for-agent", "02")
    write_ticket(feature, "04-delta.md", "ready-for-agent", "99")
    write_ticket(feature, "05-epsilon.md", "in-progress", "None")

    # frontier
    payload = json.loads(run("frontier", "--feature-dir", str(feature), "--json").stdout)
    ready_numbers = [ticket["number"] for ticket in payload["frontier"]]
    assert ready_numbers == ["02"], ready_numbers
    assert payload["warnings"], payload["warnings"]
    picked = run("frontier", "--feature-dir", str(feature), "--pick").stdout.strip()
    assert picked.endswith("02-beta.md"), picked

    # dispatch dry-run renders the codex command with the feature dir writable
    prompts = feature / "prompts"
    prompts.mkdir(parents=True, exist_ok=True)
    prompt = prompts / "round-1-coding-prompt.md"
    prompt.write_text("test prompt\n", encoding="utf-8")
    dispatched = json.loads(
        run(
            "dispatch",
            "--backend",
            "codex",
            "--feature-dir",
            str(feature),
            "--name",
            "dry",
            "--workdir",
            str(repo),
            "--prompt",
            str(prompt),
            "--dry-run",
            "--json",
        ).stdout
    )
    assert dispatched["state"] == "dry-run", dispatched
    assert "--add-dir" in dispatched["command"], dispatched["command"]
    assert str(feature) in dispatched["command"], dispatched["command"]

    # worktree create
    created = json.loads(
        run(
            "worktree",
            "create",
            "--repo",
            str(repo),
            "--feature-dir",
            str(feature),
            "--name",
            "w1",
            "--base",
            branch,
            "--json",
        ).stdout
    )
    worktree_path = Path(created["path"])
    assert worktree_path.is_dir(), worktree_path
    assert git(repo, "rev-parse", "--abbrev-ref", "HEAD") == branch
    assert git(worktree_path, "rev-parse", "--abbrev-ref", "HEAD") == "teamctl/w1"

    (worktree_path / "feature.txt").write_text("from worker\n", encoding="utf-8")
    git(worktree_path, "add", ".")
    git(worktree_path, "commit", "-m", "worker change")

    # merge with a passing check
    merged = json.loads(
        run(
            "merge",
            "--repo",
            str(repo),
            "--feature-dir",
            str(feature),
            "--name",
            "w1",
            "--into",
            branch,
            "--check",
            "git rev-parse --verify HEAD",
            "--json",
        ).stdout
    )
    assert merged["ok"] is True, merged
    assert (repo / "feature.txt").is_file()

    # worktree remove
    run(
        "worktree",
        "remove",
        "--repo",
        str(repo),
        "--feature-dir",
        str(feature),
        "--name",
        "w1",
        "--delete-branch",
    )
    assert not worktree_path.exists(), worktree_path

    # failing check must revert the merge
    created = json.loads(
        run(
            "worktree",
            "create",
            "--repo",
            str(repo),
            "--feature-dir",
            str(feature),
            "--name",
            "w2",
            "--base",
            branch,
            "--json",
        ).stdout
    )
    worktree_path = Path(created["path"])
    (worktree_path / "bad.txt").write_text("bad\n", encoding="utf-8")
    git(worktree_path, "add", ".")
    git(worktree_path, "commit", "-m", "bad change")
    before = git(repo, "rev-parse", "HEAD")
    failed = json.loads(
        run(
            "merge",
            "--repo",
            str(repo),
            "--feature-dir",
            str(feature),
            "--name",
            "w2",
            "--into",
            branch,
            "--check",
            "cmd /c exit 1",
            "--abort-on-fail",
            "--json",
            expect=3,
        ).stdout
    )
    assert failed["ok"] is False, failed
    assert git(repo, "rev-parse", "HEAD") == before
    assert not (repo / "bad.txt").exists()

    # conflict path: same file changed on both sides must surface, then abort
    created = json.loads(
        run(
            "worktree",
            "create",
            "--repo",
            str(repo),
            "--feature-dir",
            str(feature),
            "--name",
            "w3",
            "--base",
            branch,
            "--json",
        ).stdout
    )
    worktree_path = Path(created["path"])
    (worktree_path / "base.txt").write_text("worker side\n", encoding="utf-8")
    git(worktree_path, "add", ".")
    git(worktree_path, "commit", "-m", "worker edit")
    (repo / "base.txt").write_text("main side\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "main edit")
    conflicted = json.loads(
        run(
            "merge",
            "--repo",
            str(repo),
            "--feature-dir",
            str(feature),
            "--name",
            "w3",
            "--into",
            branch,
            "--abort-on-conflict",
            "--json",
            expect=3,
        ).stdout
    )
    assert conflicted["ok"] is False, conflicted
    assert "base.txt" in conflicted["conflicts"], conflicted
    assert git(repo, "rev-parse", "--verify", "-q", "MERGE_HEAD", check=False) == ""

    # prototype scaffold: JSON output, template content, duplicate guard, force
    proto_feature = repo / ".scratch" / "proto-demo"
    proto_payload = json.loads(
        run(
            "prototype",
            "--feature-dir",
            str(proto_feature),
            "--name",
            "demo",
            "--timebox",
            "30 分钟",
            "--json",
        ).stdout
    )
    proto_path = Path(proto_payload["path"])
    assert proto_path == proto_feature / "prototype.md", proto_path
    assert proto_payload["ok"] is True, proto_payload
    assert "2–3 条基础 TDD 测试" in proto_payload["budget"]["测试"], proto_payload
    proto_text = proto_path.read_text(encoding="utf-8")
    assert "# Prototype: demo" in proto_text, proto_text
    assert "时间盒：30 分钟" in proto_text, proto_text
    assert "## 结论" in proto_text, proto_text

    # existing file must not be overwritten without --force
    run("prototype", "--feature-dir", str(proto_feature), expect=1)
    forced = json.loads(
        run("prototype", "--feature-dir", str(proto_feature), "--force", "--json").stdout
    )
    assert forced["name"] == "proto-demo", forced
    assert "1–2 小时" in Path(forced["path"]).read_text(encoding="utf-8")

    # human output prints the budget checklist
    human = run("prototype", "--feature-dir", str(repo / ".scratch" / "proto-human")).stdout
    assert "原型预算：" in human, human
    assert "下一步：" in human, human

    print("selftest OK")
    print(f"root: {root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
