# SPDX-License-Identifier: GPL-3.0-only
"""Qt single-window Studio. Qt is an optional desktop dependency."""
from pathlib import Path
import sys

from archsonde.ui.memory_studio import MemoryReport, SCHEME, analyze_graph, render_snapshot, export_graph


def launch(tr, language, fallback, locale_dir=None, languages=(), *, _on_ready=None):
    try:
        from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QThread, QUrl, Signal, Qt, QTimer
        from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
                                       QLabel, QLineEdit, QComboBox, QPushButton, QFileDialog,
                                       QMessageBox, QStackedWidget, QProgressBar)
        from PySide6.QtWebEngineCore import (QWebEngineUrlScheme, QWebEngineUrlSchemeHandler,
                                           QWebEngineUrlRequestJob, QWebEngineUrlRequestInterceptor,
                                           QWebEngineProfile, QWebEnginePage, QWebEngineSettings)
        from PySide6.QtWebEngineWidgets import QWebEngineView
    except (ImportError, OSError) as exc:
        raise ValueError(tr('qt_missing') + f': {exc}') from exc

    # Registration precedes QApplication and WebEngine object creation.
    scheme = QWebEngineUrlScheme(SCHEME)
    scheme.setSyntax(QWebEngineUrlScheme.Syntax.Host)
    scheme.setFlags(QWebEngineUrlScheme.Flag.SecureScheme)
    QWebEngineUrlScheme.registerScheme(scheme)
    app = QApplication([sys.argv[0]])
    app.setApplicationName('ArchSonde')

    class Handler(QWebEngineUrlSchemeHandler):
        def __init__(self, report, parent):
            super().__init__(parent)
            self.report = report

        def requestStarted(self, job):
            url = job.requestUrl().toString()
            data = self.report.get(url)
            if data is None or bytes(job.requestMethod()) != b'GET':
                job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
                return
            # The job owns the buffer until Chromium finishes reading it.
            buffer = QBuffer(job)
            buffer.setData(QByteArray(data))
            buffer.open(QIODevice.OpenModeFlag.ReadOnly)
            job.reply(QByteArray(b'text/html'), buffer)

    class Offline(QWebEngineUrlRequestInterceptor):
        def interceptRequest(self, info):
            if info.requestUrl().scheme() != SCHEME.decode():
                info.block(True)

    class LocalPage(QWebEnginePage):
        def acceptNavigationRequest(self, url, kind, main_frame):
            return (main_frame and url.scheme() == SCHEME.decode()
                    and url.host() == 'session')

        def createWindow(self, kind):
            return None

    class Worker(QThread):
        ready = Signal(object)
        failed = Signal(str)
        stage = Signal(str)

        def __init__(self, request, parent):
            super().__init__(parent)
            self.request = request

        def run(self):
            try:
                graph = analyze_graph(*self.request, progress=self.stage.emit)
                self.stage.emit('render')
                self.ready.emit((graph, render_snapshot(graph, tr, language), self.request))
            except Exception as exc:
                self.failed.emit(f'{type(exc).__name__}: {exc}')

    class Window(QMainWindow):
        def __init__(self):
            super().__init__()
            self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            self.setWindowTitle('ArchSonde — Studio')
            self.resize(1500, 950)
            self.setMinimumSize(820, 540)
            self.report = MemoryReport()
            self.worker = None
            self.graph = None
            self.last_request = None
            self.profile = QWebEngineProfile(app)  # outlives the window/page; off-the-record
            self.profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.MemoryHttpCache)
            self.profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies)
            self.handler = Handler(self.report, self.profile)
            self.profile.installUrlSchemeHandler(SCHEME, self.handler)
            self.interceptor = Offline(self.profile)
            self.profile.setUrlRequestInterceptor(self.interceptor)
            self.profile.downloadRequested.connect(lambda download: download.cancel())
            self.view = QWebEngineView()
            self.page = LocalPage(self.profile, self.view)
            self.view.setPage(self.page)
            settings = self.page.settings()
            attr = QWebEngineSettings.WebAttribute
            for option in (attr.LocalContentCanAccessRemoteUrls, attr.LocalContentCanAccessFileUrls,
                           attr.JavascriptCanOpenWindows, attr.JavascriptCanAccessClipboard,
                           attr.PluginsEnabled):
                settings.setAttribute(option, False)
            self.view.loadFinished.connect(self.loaded)
            central = QWidget()
            self.setCentralWidget(central)
            outer = QVBoxLayout(central)
            outer.setContentsMargins(10, 10, 10, 8)
            row = QHBoxLayout()
            outer.addLayout(row)
            row.addWidget(QLabel(tr('qt_project')))
            self.path = QLineEdit()
            self.path.setPlaceholderText(tr('qt_choose_project'))
            row.addWidget(self.path, 1)
            self.browse = QPushButton(tr('gui_browse'))
            self.browse.clicked.connect(lambda: self.choose(self.path))
            row.addWidget(self.browse)
            self.mode = QComboBox()
            for mode in ('gradle', 'unified', 'inventory', 'java', 'kotlin'):
                self.mode.addItem(tr('qt_mode_' + mode), mode)
            row.addWidget(self.mode)
            self.run_button = QPushButton(tr('qt_analyze'))
            self.run_button.clicked.connect(lambda: self.start(self.mode.currentData()))
            row.addWidget(self.run_button)
            self.demo_button = QPushButton(tr('qt_demo'))
            self.demo_button.clicked.connect(lambda: self.start('demo'))
            row.addWidget(self.demo_button)
            graph_actions = QHBoxLayout()
            outer.addLayout(graph_actions)
            self.repeat_button = QPushButton(tr('qt_repeat'))
            self.repeat_button.setEnabled(False)
            self.repeat_button.clicked.connect(self.repeat)
            graph_actions.addWidget(self.repeat_button)
            self.open_button = QPushButton(tr('qt_open_graph'))
            self.open_button.clicked.connect(self.open_graph)
            graph_actions.addWidget(self.open_button)
            self.export_graph_button = QPushButton(tr('qt_export_graph'))
            self.export_graph_button.setEnabled(False)
            self.export_graph_button.clicked.connect(self.save_graph)
            graph_actions.addWidget(self.export_graph_button)
            self.export_button = QPushButton(tr('qt_export'))
            self.export_button.setEnabled(False)
            self.export_button.clicked.connect(self.export)
            graph_actions.addWidget(self.export_button)
            graph_actions.addStretch(1)
            self.kotlin_row = QWidget()
            kotlin_layout = QHBoxLayout(self.kotlin_row)
            kotlin_layout.setContentsMargins(0, 0, 0, 0)
            kotlin_layout.addWidget(QLabel(tr('cli_kotlin_home')))
            self.kotlin = QLineEdit()
            kotlin_layout.addWidget(self.kotlin, 1)
            self.kotlin_browse = QPushButton(tr('gui_browse'))
            self.kotlin_browse.clicked.connect(lambda: self.choose(self.kotlin))
            kotlin_layout.addWidget(self.kotlin_browse)
            outer.addWidget(self.kotlin_row)
            self.java_row = QWidget()
            java_layout = QHBoxLayout(self.java_row)
            java_layout.setContentsMargins(0, 0, 0, 0)
            java_layout.addWidget(QLabel(tr('qt_java_executable')))
            self.java = QLineEdit()
            self.java.setPlaceholderText(tr('qt_java_auto'))
            java_layout.addWidget(self.java, 1)
            self.java_browse = QPushButton(tr('gui_browse'))
            self.java_browse.clicked.connect(self.choose_java)
            java_layout.addWidget(self.java_browse)
            outer.addWidget(self.java_row)
            self.mode.currentIndexChanged.connect(self.mode_changed)
            self.mode_changed()
            self.notice = QLabel(tr('qt_mode_hint'))
            self.notice.setWordWrap(True)
            outer.addWidget(self.notice)
            self.stack = QStackedWidget()
            self.empty = QLabel(tr('qt_empty'))
            self.empty.setWordWrap(True)
            self.stack.addWidget(self.empty)
            self.stack.addWidget(self.view)
            outer.addWidget(self.stack, 1)
            status = QHBoxLayout()
            outer.addLayout(status)
            self.state = QLabel(tr('qt_ready'))
            self.state.setWordWrap(True)
            status.addWidget(self.state, 1)
            self.progress = QProgressBar()
            self.progress.setRange(0, 0)
            self.progress.setMaximumWidth(170)
            self.progress.hide()
            status.addWidget(self.progress)

        def choose(self, target):
            path = QFileDialog.getExistingDirectory(self, tr('qt_choose_project'), target.text())
            if path:
                target.setText(path)

        def mode_changed(self, *_):
            mode = self.mode.currentData()
            self.kotlin_row.setVisible(mode in {'kotlin', 'unified'})
            self.java_row.setVisible(mode in {'java', 'kotlin', 'unified'})

        def busy(self, value):
            for widget in (self.run_button, self.demo_button, self.mode, self.path, self.kotlin,
                           self.java, self.browse, self.kotlin_browse, self.java_browse, self.open_button):
                widget.setEnabled(not value)
            self.repeat_button.setEnabled(not value and self.last_request is not None)
            self.export_graph_button.setEnabled(not value and self.graph is not None)
            self.export_button.setEnabled(not value and bool(self.report.data))
            self.progress.setVisible(value)

        def start(self, mode):
            if self.worker is not None:
                return
            path = self.path.text().strip()
            kotlin_home = self.kotlin.text().strip()
            if mode != 'demo' and not path:
                self.state.setText(tr('qt_choose_project'))
                return
            if mode == 'kotlin' and not kotlin_home:
                self.state.setText(tr('qt_kotlin_required'))
                return
            try:
                if mode != 'demo':
                    path = str(Path(path).expanduser().absolute())
                if kotlin_home:
                    kotlin_home = str(Path(kotlin_home).expanduser().absolute())
                java = self.java.text().strip()
                if java:
                    java = str(Path(java).expanduser().absolute())
                self.start_request((path, mode, kotlin_home, java))
            except (OSError, RuntimeError, ValueError) as exc:
                self.failure(str(exc))

        def choose_java(self):
            path, _ = QFileDialog.getOpenFileName(self, tr('qt_java_executable'), self.java.text())
            if path:
                self.java.setText(path)

        def open_graph(self):
            path, _ = QFileDialog.getOpenFileName(self, tr('qt_open_graph'), '', 'JSON (*.json)')
            if path:
                self.start_request((path, 'snapshot', None, None))

        def repeat(self):
            if self.last_request is not None:
                self.start_request(self.last_request)

        def start_request(self, request):
            if self.worker is not None:
                return
            self.busy(True)
            self.state.setText(tr('gui_running'))
            self.worker = Worker(request, self)
            self.worker.stage.connect(self.stage_changed)
            self.worker.ready.connect(self.accept_graph)
            self.worker.failed.connect(self.failure)
            self.worker.finished.connect(self.finished)
            self.worker.start()

        def stage_changed(self, stage):
            self.state.setText(tr('qt_stage_' + stage))

        def accept_graph(self, payload):
            graph, report, request = payload
            self.show_report(report)
            self.graph = graph
            self.last_request = request
            # The displayed map may be from an earlier request than the current form.
            name = Path(request[0]).name if request[1] != 'demo' else tr('qt_demo')
            self.setWindowTitle('ArchSonde — Studio · ' + name)
            if request[1] == 'snapshot':
                self.state.setText(self.state.text() + ' · ' + tr('qt_open_graph'))

        def save_graph(self):
            path, _ = QFileDialog.getSaveFileName(self, tr('qt_export_graph'), 'architecture.json', 'JSON (*.json)')
            if path:
                try:
                    export_graph(self.graph, path)
                    self.state.setText(tr('qt_exported') + ': ' + path)
                except (OSError, ValueError) as exc:
                    QMessageBox.warning(self, 'ArchSonde', str(exc))

        def show_report(self, result):
            data, nodes, edges, complete = result
            url = self.report.replace(data)
            self.stack.setCurrentWidget(self.view)
            self.state.setText(tr('qt_summary').format(nodes=nodes, edges=edges)
                               + ' · ' + tr('qt_complete' if complete else 'qt_partial'))
            self.view.load(QUrl(url))

        def loaded(self, ok):
            if not ok and self.report.data:
                self.state.setText(tr('qt_load_failed'))

        def failure(self, error):
            self.state.setText(error)
            QMessageBox.warning(self, 'ArchSonde', error)

        def finished(self):
            worker, self.worker = self.worker, None
            worker.deleteLater()
            self.busy(False)

        def export(self):
            path, _ = QFileDialog.getSaveFileName(self, tr('qt_export'), 'architecture.html', 'HTML (*.html)')
            if not path:
                return
            try:
                self.report.export(path)
                self.state.setText(tr('qt_exported') + ': ' + path)
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, 'ArchSonde', str(exc))

        def closeEvent(self, event):
            if self.worker is not None:
                self.state.setText(tr('gui_running'))
                event.ignore()
            else:
                # Destroy the page before its nonpersistent profile.
                self.view.stop()
                event.accept()

    window = Window()
    window.show()
    if _on_ready is not None:
        QTimer.singleShot(0, lambda: _on_ready(window))
    return app.exec()
