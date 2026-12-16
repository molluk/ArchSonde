# SPDX-License-Identifier: GPL-3.0-only
"""Явная Qt-приёмка импорта runtime-дерева; без устройств и реальных проектов."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import monotonic
from unittest.mock import patch

from archsonde.core.i18n import Catalog
from archsonde.ui.qt_studio import launch


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def main():
    from PySide6.QtCore import QTimer, Qt
    from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

    root = Path(__file__).resolve().parents[2]
    catalog = Catalog(root / 'archsonde' / 'locales')
    tr = lambda key: catalog.text(key, 'ru')
    fixture = json.loads((root / 'tests/fixtures/runtime-screen-example.json').read_text(encoding='utf-8'))
    parent = 'f3'
    for index in range(22):
        key = f'deep{index}'
        fixture['instances'].append(dict(id=key, kind='fragment',
                                         class_name='com.example.ContentFragment', parent_id=parent))
        parent = key
    expected = {row['id']: row['parent_id'] for row in fixture['instances']}

    with TemporaryDirectory(prefix='archsonde-qt-runtime-') as directory:
        valid = Path(directory) / 'valid.json'
        invalid = Path(directory) / 'invalid.json'
        valid.write_text(json.dumps(fixture), encoding='utf-8')
        invalid.write_text('{"schema_version":', encoding='utf-8')
        original_bytes = valid.read_bytes()

        # Подменяются только диалоги; worker, импорт, дерево и кнопки настоящие.
        with patch.object(QMessageBox, 'warning', return_value=QMessageBox.StandardButton.Ok) as warning:
            def on_ready(window):
                app = QApplication.instance()
                phase = 'demo'
                deadline = monotonic() + 45
                baseline = {}

                def open_file(path):
                    with patch.object(QFileDialog, 'getOpenFileName',
                                      return_value=(str(path), 'JSON (*.json)')):
                        window.runtime_open.click()
                    require(window.worker is not None, 'import worker did not start')

                def rows():
                    tree = window.runtime_tree
                    stack = [(tree.topLevelItem(i), None) for i in range(tree.topLevelItemCount())]
                    found = {}
                    while stack:
                        item, owner = stack.pop()
                        key = item.data(0, Qt.ItemDataRole.UserRole)
                        require(key not in found, 'duplicate visible instance')
                        found[key] = (owner, int(item.text(3)), item)
                        stack.extend((item.child(i), key) for i in range(item.childCount()))
                    return found

                def tick():
                    nonlocal phase
                    try:
                        require(monotonic() < deadline, 'timeout: ' + phase)
                        if window.worker is not None:
                            return
                        if phase == 'demo':
                            require(window.graph is not None and bool(window.report.data), 'demo not loaded')
                            require(not warning.called, 'unexpected demo error')
                            baseline.update(graph=window.graph, url=window.report.url, request=window.last_request)
                            window.tabs.setCurrentWidget(window.screens_tab)
                            window.screen_modes.setCurrentWidget(window.runtime_tab)
                            open_file(valid)
                            phase = 'import'
                        elif phase == 'import':
                            require(not warning.called, 'valid import failed')
                            snapshot = window.runtime_snapshot
                            require(snapshot is not None, 'missing runtime snapshot')
                            require(window.tabs.currentWidget() is window.screens_tab
                                    and window.screen_modes.currentWidget() is window.runtime_tab,
                                    'runtime tab not selected')
                            found = rows()
                            require({key: row[0] for key, row in found.items()} == expected, 'incorrect hierarchy')
                            require(found['deep21'][1] == 25, 'deep hierarchy truncated')
                            require(found['f2'][2].text(0) == found['f3'][2].text(0), 'fixture class identity')
                            baseline['runtime'] = snapshot
                            window.runtime_tree.setCurrentItem(found['f2'][2])
                            require(window.runtime_branch.isEnabled(), 'branch button disabled')
                            window.runtime_branch.click()
                            branch = rows()
                            require(set(branch) == {'f2', 'f3', *(f'deep{i}' for i in range(22))},
                                    'branch contains unrelated or missing instances')
                            require(branch['f2'][:2] == (None, 2), 'absolute depth not retained')
                            window.runtime_all.click()
                            require(set(rows()) == set(expected), 'all did not restore tree')
                            open_file(invalid)
                            phase = 'invalid'
                        elif phase == 'invalid':
                            require(warning.call_count == 1, 'invalid import did not show exactly one warning')
                            require(window.runtime_snapshot is baseline['runtime'], 'invalid import replaced snapshot')
                            require(set(rows()) == set(expected), 'invalid import changed tree')
                            window.runtime_clear.click()
                            require(window.runtime_snapshot is None and not rows(), 'clear did not reset tree')
                            require(not window.runtime_branch.isEnabled() and not window.runtime_all.isEnabled()
                                    and not window.runtime_clear.isEnabled(), 'actions enabled after clear')
                            require(window.graph is baseline['graph'] and window.report.url == baseline['url']
                                    and window.last_request == baseline['request'], 'runtime changed architecture')
                            require(valid.read_bytes() == original_bytes, 'import modified input')
                            timer.stop()
                            print('Qt runtime acceptance: PASS; import, depth 25, instance IDs, branch/all, '
                                  'invalid input preservation, clear, architecture unchanged')
                            app.exit(0)
                    except Exception as exc:
                        timer.stop()
                        print(f'Qt runtime acceptance: FAIL; {phase}: {exc}', file=sys.stderr)
                        app.exit(1)

                timer = QTimer(window)
                timer.setInterval(50)
                timer.timeout.connect(tick)
                window.demo_button.click()
                timer.start()

            return launch(tr, 'ru', 'en', languages=catalog.languages(), _on_ready=on_ready)


if __name__ == '__main__':
    raise SystemExit(main())
