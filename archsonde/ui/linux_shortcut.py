# SPDX-License-Identifier: GPL-3.0-only
"""Explicit per-user freedesktop launcher installation; no shell or privileges."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

NAME = "io.archsonde.ArchSonde.desktop"
MARKER = "X-ArchSonde-Managed=true"


def value(text):
    if any(ord(c) < 32 or ord(c) == 127 for c in text):
        raise ValueError("Invalid desktop entry value")
    return text.replace("\\", "\\\\").replace(" ", "\\s")


def exec_arg(text):
    # Exec quoting is a second layer on top of Desktop Entry string escaping.
    return '"' + ''.join("\\" + c if c in '\\' + '"' + '$' + chr(96) else
                         "%%" if c == "%" else c for c in text) + '"'


def entry(python, cwd, language, fallback, locale_dir=None):
    # Some desktop implementations resolve the executable before expanding %%.
    if "%" in str(python):
        raise ValueError("Python executable path contains unsupported percent character")
    args = [str(python), "-m", "archsonde", "--lang", language, "--fallback-lang", fallback]
    if locale_dir is not None:
        args.extend(["--locale-dir", str(Path(locale_dir).resolve())])
    args.extend(["gui", "launch"])
    return "\n".join([
        "[Desktop Entry]", "Type=Application", "Version=1.0", "Name=ArchSonde",
        "Comment=Explore application architecture",
        "Comment[ru]=Исследование архитектуры приложений",
        "Exec=" + value(" ".join(map(exec_arg, args))),
        "Path=" + value(str(cwd)), "Icon=applications-development",
        "Terminal=false", "Categories=Development;", MARKER, ""
    ])


def desktop_directory(home):
    tool = shutil.which("xdg-user-dir")
    if tool:
        result = subprocess.run([tool, "DESKTOP"], capture_output=True, text=True,
                                check=True, timeout=5)
        path = Path(result.stdout.rstrip("\n"))
        if not path.is_absolute() or path.resolve() == home.resolve():
            raise ValueError("XDG desktop directory is disabled; use --menu-only")
        return path
    # Do not guess localized folders if XDG discovery is unavailable.
    path = home / "Desktop"
    if not path.is_dir():
        raise ValueError("Desktop directory unavailable; install xdg-user-dirs or use --menu-only")
    return path


def check_target(path):
    if path.is_symlink():
        raise ValueError("Refusing symlink launcher: " + str(path))
    if path.exists():
        if not path.is_file() or path.stat().st_size > 16384:
            raise ValueError("Refusing unrelated launcher: " + str(path))
        if MARKER not in path.read_text(encoding="utf-8").splitlines():
            raise ValueError("Refusing unrelated launcher: " + str(path))


def write_launcher(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    check_target(path)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=".archsonde-", delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(content)
            stream.flush()
            os.fchmod(stream.fileno(), 0o755)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    try:
        if path.exists():
            check_target(path)
            os.replace(tmp, path)
        else:
            # Atomic creation, no replacement of a concurrently created file.
            os.link(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def install_shortcut(language, fallback, locale_dir=None, *, menu_only=False):
    if not sys.platform.startswith("linux"):
        raise ValueError("Desktop shortcut installation currently supports Linux only")
    home = Path.home()
    data = Path(os.environ.get("XDG_DATA_HOME", ""))
    if not data.is_absolute():
        data = home / ".local" / "share"
    root = Path(__file__).resolve().parents[2]
    cwd = root if (root / "pyproject.toml").is_file() else home
    python = Path(sys.executable).absolute()
    if not python.is_file():
        raise ValueError("Python executable unavailable")
    content = entry(python, cwd, language, fallback, locale_dir)
    menu = data / "applications" / NAME
    targets = [menu]
    if not menu_only:
        desktop = desktop_directory(home) / NAME
        check_target(desktop)
        if desktop.resolve() != menu.resolve():
            targets.append(desktop)
    for target in targets:
        check_target(target)
    for target in targets:
        write_launcher(target, content)
    return {"status": "installed", "launchers": [str(target) for target in targets],
            "working_directory": str(cwd)}
