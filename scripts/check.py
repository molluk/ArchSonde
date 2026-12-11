# SPDX-License-Identifier: GPL-3.0-only
"""Локальный запуск автоматических тестов без сети, ADB и GitHub Actions."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    """Запускаем весь доступный Python-набор из корня проекта."""
    return subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"], cwd=ROOT).returncode


if __name__ == "__main__":
    raise SystemExit(main())
