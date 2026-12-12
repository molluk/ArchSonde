# SPDX-License-Identifier: GPL-3.0-only
"""Единый локальный запуск автоматических проверок, без сети и устройств."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    """Запускаем Python и чистые Kotlin-контракты, если доступен локальный JVM toolchain."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--require-kotlin", action="store_true")
    args = parser.parse_args()
    status = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", ".", "-v"], cwd=ROOT).returncode
    if status:
        return status
    kotlin, java = shutil.which("kotlinc"), shutil.which("java")
    if not kotlin or not java:
        print("SKIP: Kotlin JVM checks (kotlinc/java not available)")
        return 1 if args.require_kotlin else 0
    mobile = ROOT / "mobile/android"
    source = mobile / "app/src/main/java/io/archsonde/mobile"
    with tempfile.TemporaryDirectory() as tmp:
        for name in ("DebugCommands", "LocaleLookup"):
            jar = Path(tmp) / (name + ".jar")
            result = subprocess.run([kotlin, str(source / (name + ".kt")),
                                     str(mobile / "checks" / (name + "Test.kt")),
                                     "-include-runtime", "-d", str(jar)], cwd=ROOT)
            if result.returncode:
                return result.returncode
            result = subprocess.run([java, "-jar", str(jar)], cwd=ROOT)
            if result.returncode:
                return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
