# SPDX-License-Identifier: GPL-3.0-only
"""Qt single-window Studio. Qt is an optional desktop dependency."""
from pathlib import Path
import sys

from archsonde.ui.memory_studio import MemoryReport, SCHEME, analyze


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

        def __init__(self, path, mode, kotlin_home, parent):
            super().__init__(parent)
            self.path, self.mode, self.kotlin_home = path, mode, kotlin_home

        def run(self):
            try:
                self.ready.emit(analyze(self.path, self.mode, tr, language, self.kotlin_home))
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
            browse = QPushButton(tr('gui_browse'))
            browse.clicked.connect(lambda: self.choose(self.path))
            row.addWidget(browse)
            self.mode = QComboBox()
            for mode in ('gradle', 'inventory', 'java', 'kotlin'):
                self.mode.addItem(tr('qt_mode_' + mode), mode)
            row.addWidget(self.mode)
            self.run_button = QPushButton(tr('qt_analyze'))
            self.run_button.clicked.connect(lambda: self.start(self.mode.currentData()))
            row.addWidget(self.run_button)
            self.demo_button = QPushButton(tr('qt_demo'))
            self.demo_button.clicked.connect(lambda: self.start('demo'))
            row.addWidget(self.demo_button)
            self.export_button = QPushButton(tr('qt_export'))
            self.export_button.setEnabled(False)
            self.export_button.clicked.connect(self.export)
            row.addWidget(self.export_button)
            self.kotlin_row = QWidget()
            kotlin_layout = QHBoxLayout(self.kotlin_row)
            kotlin_layout.setContentsMargins(0, 0, 0, 0)
            kotlin_layout.addWidget(QLabel(tr('cli_kotlin_home')))
            self.kotlin = QLineEdit()
            kotlin_layout.addWidget(self.kotlin, 1)
            kotlin_browse = QPushButton(tr('gui_browse'))
            kotlin_browse.clicked.connect(lambda: self.choose(self.kotlin))
            kotlin_layout.addWidget(kotlin_browse)
            outer.addWidget(self.kotlin_row)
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
            self.kotlin_row.setVisible(self.mode.currentData() == 'kotlin')

        def busy(self, value):
            for widget in (self.run_button, self.demo_button, self.mode, self.path, self.kotlin):
                widget.setEnabled(not value)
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
            self.busy(True)
            self.state.setText(tr('gui_running'))
            self.worker = Worker(path, mode, kotlin_home, self)
            self.worker.ready.connect(self.show_report)
            self.worker.failed.connect(self.failure)
            self.worker.finished.connect(self.finished)
            self.worker.start()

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
