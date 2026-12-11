# SPDX-License-Identifier: GPL-3.0-only
"""Явные адаптеры внешних инструментов без shell и автоматической сети."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from urllib.parse import urlsplit


def tool(name: str) -> str:
    found = shutil.which(name)
    if not found:
        raise ValueError(f"Required executable not found on PATH: {name}")
    return found


def doctor() -> dict:
    return {name: shutil.which(name) is not None for name in ("git", "adb", "scrcpy")}


def validate_remote(url: str) -> None:
    if any(ord(c) <= 32 or ord(c) == 127 for c in url):
        raise ValueError("Invalid characters in Git URL")
    parsed = urlsplit(url)
    if (parsed.scheme not in {"https", "ssh"} or not parsed.hostname
            or not parsed.path.strip("/") or parsed.query or parsed.fragment
            or parsed.password is not None
            or (parsed.scheme == "https" and parsed.username is not None)):
        raise ValueError("Use a credential-free https:// or ssh:// Git URL")


def clone_repo(url: str, destination: Path, branch: str | None = None) -> None:
    """Явный checkout доверенного репозитория; авторизацию выполняет Git."""
    validate_remote(url)
    if destination.exists() or destination.is_symlink():
        raise ValueError("Clone destination must not exist")
    if not destination.parent.is_dir():
        raise ValueError("Clone destination parent must exist")
    args = [tool("git"), "-c", "protocol.file.allow=never",
            "-c", "protocol.ext.allow=never", "-c", "submodule.recurse=false",
            "clone", "--no-recurse-submodules"]
    if branch:
        args.append("--branch=" + branch)
    args.extend(["--", url, str(destination.resolve())])
    env = {**os.environ, "GIT_LFS_SKIP_SMUDGE": "1",
           "GIT_ALLOW_PROTOCOL": "https:ssh"}
    # Локальные настройки Git, helpers и filters должны быть доверенными.
    with tempfile.TemporaryDirectory(prefix="archsonde-hooks-") as hooks:
        args[1:1] = ["-c", "core.hooksPath=" + hooks]
        subprocess.run(args, check=True, env=env)


def parse_devices(output: str) -> list[dict]:
    devices = []
    for line in output.splitlines():
        if not line.strip() or line.startswith(("List of devices", "*")):
            continue
        fields = line.split()
        if len(fields) >= 2:
            devices.append({"serial": fields[0], "state": fields[1]})
    return devices


def devices() -> list[dict]:
    result = subprocess.run([tool("adb"), "devices", "-l"], check=True,
                            capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=20)
    return parse_devices(result.stdout)


def mirror(serial: str, control: bool = False) -> None:
    """Открываем scrcpy только для явно выбранного авторизованного устройства."""
    if not serial or any(c.isspace() or ord(c) < 32 for c in serial):
        raise ValueError("Select a valid explicit device serial")
    if not any(d["serial"] == serial and d["state"] == "device" for d in devices()):
        raise ValueError("Selected device is not connected and authorized")
    args = [tool("scrcpy"), "--serial=" + serial, "--no-audio",
            "--no-clipboard-autosync"]
    if not control:
        args.append("--no-control")
    subprocess.run(args, check=True)
