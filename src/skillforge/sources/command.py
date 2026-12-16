"""Capture `--help` output from a CLI and its main subcommands."""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path

from ..models import SkillforgeError, Source, slugify

ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|.\x08")
HEADER = re.compile(r"commands?\b.*:?$|^available .*commands", re.IGNORECASE)
ENTRY = re.compile(r"^\s{1,8}([a-z][a-z0-9_-]{1,30})\*?:?(?:,\s*[a-z0-9_-]+)*(?:\s{2,}|\s*$)")
# Never probed: a badly written tool could ignore --help and run the action.
RISKY = {
    "delete", "destroy", "rm", "rmi", "remove", "drop", "purge", "prune", "reset", "kill",
    "stop", "uninstall", "deploy", "publish", "push", "apply", "shutdown", "reboot",
}
SECRET_VAR = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|CREDENTIAL", re.IGNORECASE)


def parse_subcommands(help_text: str, limit: int = 12) -> list[str]:
    """Return names listed under headings such as 'Commands:'."""
    found: list[str] = []
    in_section = False
    for line in help_text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        # Rich/Typer draws boxes around the command list.
        if stripped.startswith("╭"):
            in_section = "command" in stripped.lower()
            continue
        if stripped.startswith("╰"):
            in_section = False
            continue
        if stripped.startswith("│"):
            line = "  " + stripped.strip("│").strip()
        elif not line[0].isspace():
            # git groups commands under lowercase subtitles: stay in the section.
            if not (in_section and stripped[0].islower()):
                in_section = bool(HEADER.search(stripped))
            continue
        match = ENTRY.match(line) if in_section else None
        if match:
            name = match.group(1)
            if name != "help" and name not in RISKY and name not in found:
                found.append(name)
    return found[:limit]


def _run(argv: list[str], timeout: float) -> str:
    env = {k: v for k, v in os.environ.items() if not SECRET_VAR.search(k)}
    env.update(PAGER="cat", GIT_PAGER="cat", MANPAGER="cat", NO_COLOR="1", COLUMNS="100")
    try:
        proc = subprocess.run(
            argv,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            env=env,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return ""
    except OSError as exc:
        raise SkillforgeError(f"Could not run {argv[0]}: {exc}") from exc
    return ANSI.sub("", proc.stdout or proc.stderr).strip()


def load_command(command: str, max_subcommands: int = 12, timeout: float = 15) -> Source:
    argv = shlex.split(command, posix=os.name != "nt")
    if not argv:
        raise SkillforgeError("Empty command.")
    executable = shutil.which(argv[0])
    if not executable:
        raise SkillforgeError(f"'{argv[0]}' is not in PATH.")
    base = [executable, *argv[1:]]

    root = _run([*base, "--help"], timeout)
    if not root:
        raise SkillforgeError(f"'{command} --help' produced no output.")

    sections = [f"$ {command} --help\n{root[:20_000]}"]
    for sub in parse_subcommands(root, max_subcommands):
        output = _run([*base, sub, "--help"], timeout)
        if output and output != root:
            sections.append(f"$ {command} {sub} --help\n{output[:6_000]}")

    name = slugify(" ".join([Path(argv[0]).stem, *argv[1:]]))
    return Source("cli", name, command, "\n\n".join(sections))
