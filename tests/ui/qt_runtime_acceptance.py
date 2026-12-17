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
from tests.runtime.test_screen_image import png
from tests.runtime.test_fragment_transfer import envelope
from archsonde.runtime.screen_image import SDK_IMAGE
from archsonde.runtime.screen_image import DISPLAY_IMAGE


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def main():
    from PySide6.QtCore import QTimer, Qt
    from PySide6.QtTest import QTest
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
        fragment_file = Path(directory) / 'fragment.asf'
        fragment_file.write_bytes(envelope(fixture))
        exported_observation = Path(directory) / 'exported-observation.json'
        invalid_fragment = Path(directory) / 'invalid.asf'
        invalid_fragment.write_bytes(b'invalid')
        image1 = Path(directory) / 'first.png'
        image2 = Path(directory) / 'second.png'
        bad_image = Path(directory) / 'bad.png'
        bundle = Path(directory) / 'screens.json'
        bad_bundle = Path(directory) / 'bad-screens.json'
        bad_bundle.write_text('{}', encoding='utf-8')
        image1.write_bytes(png(width=2, height=1, color=2))
        image2.write_bytes(png(width=3, height=2, color=2))
        bad_image.write_bytes(b'not PNG')
        source = Path(directory) / 'source.json'
        path = 'app/src/main/java/com/example/ContentFragment.java'
        graph_fixture = dict(schema_version=1, analysis='java_source', complete=False,
            nodes=[dict(id='m',kind='module_candidate',name='app',path='app',evidence='declared'),
                   dict(id='file',kind='file',name='ContentFragment.java',path=path,evidence='declared'),
                   dict(id='class',kind='class',name='ContentFragment',path=path,line=7,evidence='declared',
                        jvm_descriptor='Lcom/example/ContentFragment;',jvm_identity_evidence='javac_exact')],
            edges=[dict(source='m',target='file',kind='contains',evidence='declared'),
                   dict(source='file',target='class',kind='contains',evidence='declared')])
        # Одиннадцать одинаковых бинарных имён: требуется вторая страница и явный выбор.
        for i in range(10):
            key = f'duplicate-{i:02d}'
            graph_fixture['nodes'].append(dict(graph_fixture['nodes'][2], id=key, line=20+i))
            graph_fixture['edges'].append(dict(source='file',target=key,kind='contains',evidence='declared'))
        source.write_text(json.dumps(graph_fixture), encoding='utf-8')

        # Диалоги и ADB-адаптер подменены; worker, дерево и кнопки настоящие.
        with patch.object(QMessageBox, 'warning', return_value=QMessageBox.StandardButton.Ok) as warning, \
                patch('archsonde.integrations.screen_transfer.pull_observation', return_value=fixture) as pull, \
                patch('archsonde.integrations.screen_capture.tool', return_value='adb'), \
                patch('archsonde.integrations.screen_capture._read_bounded', return_value=png()) as capture, \
                patch('archsonde.integrations.screen_transfer.tool', return_value='adb'), \
                patch('archsonde.integrations.screen_transfer._read_bounded', return_value=envelope(fixture)) as fragment_read:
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

                def attach(path):
                    with patch.object(QFileDialog, 'getOpenFileName', return_value=(str(path), 'PNG (*.png)')):
                        window.runtime_image_attach.click()
                    require(window.worker is not None, 'image worker did not start')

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
                            require(window.runtime_instance() == 'f2', 'branch selection lost')
                            window.runtime_search.setText('deep21')
                            window.runtime_search_next.click()
                            require(window.runtime_instance() == 'deep21', 'deep search did not select exact ID')
                            require(rows()['deep20'][2].isExpanded(), 'deep search did not reveal ancestors')
                            window.runtime_all.click()
                            require(set(rows()) == set(expected), 'all did not restore tree')
                            require(window.runtime_instance() == 'deep21', 'return to full tree lost selected ID')
                            window.runtime_search.clear()
                            window.runtime_view_mode.setCurrentIndex(1)
                            canvas = window.runtime_canvas
                            require('deep21' in canvas.cards and canvas.selected == 'deep21', 'map omitted deep selection')
                            require(len(canvas.cards) <= 160, 'map card budget exceeded')
                            old_projection = canvas.projection
                            scale = canvas.transform().m11()
                            window.runtime_canvas_plus.click()
                            require(canvas.transform().m11() > scale and canvas.projection is old_projection, 'zoom rebuilt projection or failed')
                            window.runtime_canvas_minus.click()
                            canvas.centerOn(canvas.cards['f2'])
                            click_point = canvas.mapFromScene(canvas.cards['f2'].sceneBoundingRect().center())
                            require(canvas.viewport().rect().contains(click_point), 'map card outside viewport')
                            QTest.mouseClick(canvas.viewport(), Qt.MouseButton.LeftButton, pos=click_point)
                            require(window.runtime_instance() == 'f2' and canvas.selected == 'f2', 'map/tree selection mismatch')
                            position = canvas.cards['f2'].pos()
                            window.runtime_canvas_expand.click()
                            require(canvas.cards['f2'].pos() == position, 'map disclosure moved card')
                            window.runtime_view_mode.setCurrentIndex(0)
                            require(window.runtime_instance() == 'f2', 'switch to tree lost selection')
                            window.runtime_tree.setCurrentItem(rows()['f2'][2])
                            require(window.runtime_image_attach.isEnabled(), 'attach disabled')
                            require(not window.runtime_image_capture.isEnabled(), 'Fragment display capture enabled')
                            window.runtime_tree.setCurrentItem(rows()['a1'][2])
                            require(window.runtime_image_capture.isEnabled(), 'Activity display capture disabled')
                            window.runtime_serial.setText('emulator-5554')
                            with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.No):
                                window.runtime_image_capture.click()
                            require(window.worker is None and not capture.called, 'declined capture started')
                            with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes):
                                window.runtime_image_capture.click()
                            phase = 'display-capture'
                        elif phase == 'display-capture':
                            require(capture.call_count == 1, 'expected one ADB display read')
                            image = window.runtime_images.get('a1')
                            require(image is not None and image.evidence == DISPLAY_IMAGE, 'display evidence missing')
                            require(tr('qt_runtime_image_evidence_' + DISPLAY_IMAGE) in window.runtime_image_status.text(), 'display warning missing')
                            baseline['display'] = image
                            capture.side_effect = ValueError('synthetic display failure')
                            with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes):
                                window.runtime_image_capture.click()
                            phase = 'display-error'
                        elif phase == 'display-error':
                            require(warning.call_count == 1, 'capture failure did not warn')
                            require(window.runtime_images.get('a1') is baseline['display'], 'failed capture lost image')
                            window.runtime_image_remove.click()
                            window.runtime_tree.setCurrentItem(rows()['f2'][2])
                            attach(image1)
                            phase = 'image-first'
                        elif phase == 'image-first':
                            require(window.runtime_images.get('f2').width == 2, 'image not attached')
                            require(not window.runtime_image_preview.pixmap().isNull(), 'preview missing')
                            require(rows()['f2'][2].text(4) == tr('qt_runtime_image_present'), 'marker missing')
                            require(not rows()['f2'][2].icon(4).isNull(), 'tree thumbnail missing')
                            window.runtime_view_mode.setCurrentIndex(1)
                            require(not window.runtime_canvas.cards['f2'].preview.isNull(), 'map image missing')
                            if 'f3' in window.runtime_canvas.cards:
                                require(window.runtime_canvas.cards['f3'].preview.isNull(), 'same class inherited map image')
                            window.runtime_view_mode.setCurrentIndex(0)
                            require(rows()['f3'][2].icon(4).isNull(), 'same class inherited thumbnail')
                            item = rows()['f2'][2]
                            window.runtime_thumbnail_mode.setCurrentIndex(0)
                            require(item.icon(4).isNull() and item.text(4) == tr('qt_runtime_image_present'), 'compact mode lost marker or retained icon')
                            window.runtime_thumbnail_mode.setCurrentIndex(3)
                            require(not item.icon(4).isNull() and window.runtime_tree.iconSize().width() == 240, 'large thumbnail not restored')
                            require(rows()['f2'][2] is item and window.runtime_instance() == 'f2', 'thumbnail resize rebuilt tree')
                            window.runtime_thumbnail_mode.setCurrentIndex(2)
                            window.runtime_tree.setCurrentItem(rows()['f3'][2])
                            require(window.runtime_images.get('f3') is None and not window.runtime_image_remove.isEnabled(), 'same-class instance inherited image')
                            attach(image2)
                            phase = 'image-second'
                        elif phase == 'image-second':
                            require(window.runtime_images.get('f3').width == 3, 'second image not attached')
                            require(not rows()['f2'][2].icon(4).isNull() and not rows()['f3'][2].icon(4).isNull(), 'independent thumbnails not displayed')
                            window.runtime_image_remove.click()
                            require(window.runtime_images.get('f3') is None and not rows()['f3'][2].text(4) and rows()['f3'][2].icon(4).isNull(), 'remove failed')
                            if 'f3' in window.runtime_canvas.cards:
                                require(window.runtime_canvas.cards['f3'].preview.isNull(), 'hidden map retained removed image')
                            window.runtime_tree.setCurrentItem(rows()['f2'][2])
                            baseline['image'] = window.runtime_images.get('f2')
                            with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(bundle), 'JSON (*.json)')):
                                window.runtime_images_save.click()
                            phase = 'bundle-save'
                        elif phase == 'bundle-save':
                            require(bundle.is_file(), 'bundle not saved')
                            window.runtime_image_remove.click()
                            require(window.runtime_images.get('f2') is None, 'remove before restore failed')
                            with patch.object(QFileDialog, 'getOpenFileName', return_value=(str(bundle), 'JSON (*.json)')):
                                window.runtime_images_load.click()
                            phase = 'bundle-load'
                        elif phase == 'bundle-load':
                            require(window.runtime_images.get('f2') == baseline['image'], 'bundle restoration failed')
                            require(window.runtime_instance() == 'f2' and not rows()['f2'][2].icon(4).isNull(), 'bundle reload lost selection or thumbnail')
                            baseline['image'] = window.runtime_images.get('f2')
                            with patch.object(QFileDialog, 'getOpenFileName', return_value=(str(bad_bundle), 'JSON (*.json)')), patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.No):
                                window.runtime_images_load.click()
                            require(window.worker is None, 'cancel started bundle import')
                            with patch.object(QFileDialog, 'getOpenFileName', return_value=(str(bad_bundle), 'JSON (*.json)')), patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes):
                                window.runtime_images_load.click()
                            phase = 'bundle-error'
                        elif phase == 'bundle-error':
                            require(warning.call_count == 2, 'bad bundle did not warn')
                            require(window.runtime_images.get('f2') is baseline['image'], 'bad bundle lost previous attachment')
                            window.runtime_tree.setCurrentItem(rows()['f2'][2])
                            attach(bad_image)
                            phase = 'image-error'
                        elif phase == 'image-error':
                            require(warning.call_count == 3, 'invalid image did not warn')
                            require(window.runtime_images.get('f2') is baseline['image'], 'failed replacement lost previous image')
                            open_file(invalid)
                            phase = 'invalid'
                        elif phase == 'invalid':
                            require(warning.call_count == 4, 'invalid import did not warn')
                            require(window.runtime_images.get('f2') is baseline['image'], 'invalid observation lost attachment')
                            require(window.runtime_snapshot is baseline['runtime'], 'invalid import replaced snapshot')
                            require(set(rows()) == set(expected), 'invalid import changed tree')
                            window.runtime_serial.setText('emulator-5554')
                            window.runtime_package.setText('com.example')
                            window.runtime_filename.setText('archsonde-screen-test.json')
                            with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.No):
                                window.runtime_pull.click()
                            require(window.worker is None and not pull.called, 'declined transfer started')
                            with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes):
                                window.runtime_pull.click()
                            require(window.worker is not None, 'ADB worker did not start')
                            phase = 'pull'
                        elif phase == 'pull':
                            pull.assert_called_once_with('emulator-5554', 'com.example', 'archsonde-screen-test.json')
                            require(window.runtime_snapshot is not baseline['runtime'] and set(rows()) == set(expected),
                                    'ADB import did not replace observation')
                            baseline['runtime'] = window.runtime_snapshot
                            require(window.runtime_images.get('f2') is None, 'new observation retained old attachment')
                            pull.side_effect = ValueError('synthetic ADB failure')
                            with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes):
                                window.runtime_pull.click()
                            phase = 'pull-failure'
                        elif phase == 'pull-failure':
                            require(warning.call_count == 5, 'ADB failure did not warn')
                            require(window.runtime_snapshot is baseline['runtime'] and set(rows()) == set(expected),
                                    'ADB failure replaced observation')
                            with patch.object(QFileDialog, 'getOpenFileName', return_value=(str(fragment_file), 'ArchSonde (*.asf)')):
                                window.runtime_fragment_open.click()
                            phase = 'fragment-local'
                        elif phase == 'fragment-local':
                            require(window.runtime_images.get('f2').evidence == SDK_IMAGE, 'SDK image missing')
                            require(window.runtime_instance() == 'f2', 'SDK instance not selected')
                            require(window.runtime_images.get('f3') is None, 'same class inherited SDK image')
                            baseline['sdk'] = window.runtime_images
                            with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(exported_observation), 'JSON (*.json)')):
                                window.runtime_observation_save.click()
                            phase = 'fragment-save'
                        elif phase == 'fragment-save':
                            require(json.loads(exported_observation.read_text()) == fixture, 'SDK observation export mismatch')
                            require(window.runtime_images is baseline['sdk'], 'export changed session')
                            with patch.object(QFileDialog, 'getOpenFileName', return_value=(str(invalid_fragment), 'ArchSonde (*.asf)')):
                                window.runtime_fragment_open.click()
                            phase = 'fragment-invalid'
                        elif phase == 'fragment-invalid':
                            require(warning.call_count == 6, 'invalid SDK file did not warn')
                            require(window.runtime_images is baseline['sdk'], 'invalid SDK file changed prior state')
                            window.runtime_fragment_filename.setText('archsonde-fragment-test.asf')
                            with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.No):
                                window.runtime_fragment_pull.click()
                            require(window.worker is None and not fragment_read.called, 'declined SDK read started')
                            with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes):
                                window.runtime_fragment_pull.click()
                            require(window.worker is not None, 'SDK read not started')
                            phase = 'fragment-pull'
                        elif phase == 'fragment-pull':
                            require(window.runtime_images.get('f2').evidence == SDK_IMAGE, 'ADB SDK image missing')
                            require(fragment_read.call_count == 1, 'ADB SDK read count mismatch')
                            baseline['runtime'] = window.runtime_snapshot
                            window.start_request((str(source), 'snapshot', None, None))
                            phase = 'source-graph'
                        elif phase == 'source-graph':
                            require(window.graph.get('analysis') == 'java_source', 'source graph not loaded')
                            require(window.runtime_snapshot is baseline['runtime'], 'graph load replaced observation')
                            baseline.update(graph=window.graph, url=window.report.url, request=window.last_request)
                            window.tabs.setCurrentWidget(window.screens_tab)
                            window.screen_modes.setCurrentWidget(window.runtime_tab)
                            window.runtime_tree.setCurrentItem(rows()['f2'][2])
                            require(window.runtime_source.isEnabled(), 'source candidates disabled')
                            window.runtime_source.click()
                            phase = 'source-candidate'
                        elif phase == 'source-candidate':
                            require(window.tabs.currentWidget() is window.source_tab, 'source tab not selected')
                            require('ContentFragment.java:7' in window.source_text.toPlainText(), 'source candidate missing')
                            require(tr('qt_runtime_source_caution') in window.source_header.text(), 'candidate warning missing')
                            require(window.runtime_snapshot is baseline['runtime'], 'candidate query changed observation')
                            require(not window.runtime_candidate_open.isEnabled(), 'candidate preselected')
                            require(window.runtime_candidate_next.isEnabled(), 'missing next page')
                            window.runtime_candidate_next.click()
                            phase = 'source-page-two'
                        elif phase == 'source-page-two':
                            require(window.runtime_candidate_choice.count() == 2, 'incorrect second page')
                            require(not window.runtime_candidate_open.isEnabled(), 'page auto-selected candidate')
                            window.runtime_candidate_choice.setCurrentIndex(1)
                            require(window.runtime_candidate_choice.currentData() == 'duplicate-09', 'wrong candidate ID')
                            window.runtime_candidate_open.click()
                            phase = 'source-preview'
                        elif phase == 'source-preview':
                            require('ContentFragment.java:29' in window.source_header.text(), 'wrong candidate opened')
                            require(not window.source_text.toPlainText(), 'saved snapshot unexpectedly read source text')
                            require(tr('qt_runtime_source_caution') in window.source_header.text(), 'preview lost runtime warning')
                            window.runtime_candidate_first.click()
                            phase = 'source-first'
                        elif phase == 'source-first':
                            require(window.runtime_candidate_choice.count() == 11, 'first page not restored')
                            require(not window.runtime_candidate_open.isEnabled(), 'first page auto-selected candidate')
                            window.tabs.setCurrentWidget(window.screens_tab)
                            window.runtime_clear.click()
                            require(window.runtime_snapshot is None and not rows(), 'clear did not reset tree')
                            require(window.runtime_images is None and not window.runtime_image_attach.isEnabled(), 'clear retained image context')
                            require(window.runtime_candidate_page is None and window.runtime_candidate_panel.isHidden(), 'stale source candidate survived clear')
                            require(not window.runtime_branch.isEnabled() and not window.runtime_all.isEnabled()
                                    and not window.runtime_clear.isEnabled() and not window.runtime_source.isEnabled(), 'actions enabled after clear')
                            require(window.graph is baseline['graph'] and window.report.url == baseline['url']
                                    and window.last_request == baseline['request'], 'runtime changed architecture')
                            require(valid.read_bytes() == original_bytes, 'import modified input')
                            timer.stop()
                            print('Qt runtime acceptance: PASS; import, depth 25, instance IDs, branch/all, '
                                  'mocked display capture/decline/failure, PNG binding, bundle roundtrip/cancel/error, preview, repeated instance isolation, remove, failed replacement, reset, invalid input preservation, mocked ADB confirmation/success/failure, source candidates, pagination, explicit metadata navigation, clear, architecture unchanged')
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
