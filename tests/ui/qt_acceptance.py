# SPDX-License-Identifier: GPL-3.0-only
"""Explicit real-Qt acceptance, run in a graphical session; no network or project writes."""
from pathlib import Path
import sys

from archsonde.core.i18n import Catalog
from archsonde.ui.qt_studio import launch


def main():
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    root = Path(__file__).resolve().parents[2]
    catalog = Catalog(root / 'archsonde' / 'locales')
    tr = lambda key: catalog.text(key, 'ru')

    def check(window):
        app = QApplication.instance()
        phase = 0

        def fail(message):
            print('Qt Studio acceptance: FAIL; ' + message, file=sys.stderr)
            app.exit(1)

        def inspect(ok):
            if not ok:
                fail('WebEngine load failed')
                return
            window.page.runJavaScript(
                "({title:document.title, nodes:JSON.parse(document.getElementById('data').textContent).nodes.length,"
                " graph:!!document.getElementById('graph')})", verified)

        def verified(result):
            nonlocal phase
            if not isinstance(result, dict) or not result.get('graph') or result.get('nodes', 0) < 2:
                fail('Studio DOM or graph missing: ' + str(result))
                return
            if phase == 0:
                phase = 1
                # Same self-contained report with harmless padding over the setHtml limit.
                data = window.report.data + b' ' * (3 * 1024 * 1024)
                previous = window.report.url
                window.show_report((data, result['nodes'], 0, False))
                if window.report.get(previous) is not None:
                    fail('stale URL retained')
            else:
                print('Qt Studio acceptance: PASS; same-window demo, >3 MiB report, stale URL rejection')
                app.exit(0)

        window.view.loadFinished.connect(inspect)
        QTimer.singleShot(45000, lambda: fail('timeout'))
        window.demo_button.click()

    return launch(tr, 'ru', 'en', languages=catalog.languages(), _on_ready=check)


if __name__ == '__main__':
    raise SystemExit(main())
