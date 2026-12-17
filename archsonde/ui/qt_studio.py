# SPDX-License-Identifier: GPL-3.0-only
"""Qt single-window Studio. Qt is an optional desktop dependency."""
from pathlib import Path
import sys
import sqlite3

from archsonde.core.i18n import config_dir
from archsonde.core import studio_profiles, project_catalog
from archsonde.ui.git_studio import FIELDS, analyze_git
from archsonde.ui.runtime_source_page import RuntimeSourcePage
from archsonde.ui.runtime_tree_view import RuntimeTreeView

from archsonde.ui.memory_studio import MemoryReport, SCHEME, analyze_graph, render_snapshot, export_graph, save_catalog_graph


def launch(tr, language, fallback, locale_dir=None, languages=(), *, _on_ready=None):
    try:
        from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QThread, QUrl, Signal, Qt, QTimer, QSize
        from PySide6.QtGui import QImage, QPixmap, QIcon
        from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
                                       QLabel, QLineEdit, QComboBox, QPushButton, QFileDialog,
                                       QMessageBox, QStackedWidget, QProgressBar, QTabWidget, QGroupBox,
                                       QFormLayout, QSpinBox, QPlainTextEdit, QTreeWidget, QTreeWidgetItem, QSplitter)
        from PySide6.QtWebEngineCore import (QWebEngineUrlScheme, QWebEngineUrlSchemeHandler,
                                           QWebEngineUrlRequestJob, QWebEngineUrlRequestInterceptor,
                                           QWebEngineProfile, QWebEnginePage, QWebEngineSettings)
        from PySide6.QtWebEngineWidgets import QWebEngineView
        from archsonde.ui.qt_runtime_canvas import RuntimeCanvas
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
        def __init__(self, reports, parent):
            super().__init__(parent)
            self.reports = reports

        def requestStarted(self, job):
            url = job.requestUrl().toString()
            report = self.reports.get(job.requestUrl().host())
            data = report.get(url) if report else None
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
        def __init__(self, profile, parent, host='session'):
            super().__init__(profile, parent)
            self.host = host

        def acceptNavigationRequest(self, url, kind, main_frame):
            return (main_frame and url.scheme() == SCHEME.decode()
                    and url.host() == self.host)

        def createWindow(self, kind):
            return None

    def image_thumbnail(image):
        preview = QImage.fromData(image.png)
        if preview.isNull() or (preview.width(), preview.height()) != (image.width, image.height):
            raise ValueError('PNG preview decode failed')
        return preview.scaled(360, 240, Qt.AspectRatioMode.KeepAspectRatio,
                              Qt.TransformationMode.SmoothTransformation)

    class Worker(QThread):
        ready = Signal(object)
        failed = Signal(str)
        stage = Signal(str)

        def __init__(self, request, parent):
            super().__init__(parent)
            self.request = request

        def run(self):
            try:
                if self.request[1] == 'runtime-observation-save':
                    from archsonde.cli.output import emit_result
                    path, _, raw = self.request
                    self.stage.emit('runtime_observation_save')
                    emit_result(raw, Path(path))
                    self.ready.emit(('runtime-observation-save', None, self.request))
                    return
                if self.request[1] in {'runtime-fragment-local', 'runtime-fragment-pull'}:
                    from archsonde.runtime.fragment_transfer import load_transfer
                    from archsonde.runtime.screen_snapshot import normalize_snapshot
                    self.stage.emit('runtime_fragment')
                    if self.request[1] == 'runtime-fragment-local':
                        raw, store = load_transfer(self.request[0])
                    else:
                        from archsonde.integrations.screen_transfer import pull_fragment
                        raw, store, _ = pull_fragment(self.request[0], self.request[2], self.request[3])
                    image = store.images()[0]
                    self.ready.emit(('runtime-fragment', (normalize_snapshot(raw), store, image_thumbnail(image)), raw))
                    return
                if self.request[1] == 'runtime-pull':
                    from archsonde.integrations.screen_transfer import pull_observation
                    from archsonde.runtime.screen_snapshot import normalize_snapshot
                    serial, _, package, filename = self.request
                    self.stage.emit('runtime_pull')
                    raw = pull_observation(serial, package, filename)
                    self.ready.emit(('runtime-screens', normalize_snapshot(raw), raw))
                    return
                if self.request[1] == 'runtime-screens':
                    from archsonde.runtime.screen_import import load_observation
                    from archsonde.runtime.screen_snapshot import normalize_snapshot
                    self.stage.emit('runtime_screens')
                    raw = load_observation(self.request[0])
                    self.ready.emit(('runtime-screens', normalize_snapshot(raw), raw))
                    return
                if self.request[1] == 'runtime-images-load':
                    from archsonde.runtime.screen_image_bundle import load_bundle
                    path, _, raw = self.request
                    self.stage.emit('runtime_images_load')
                    store = load_bundle(raw, path)
                    previews = {image.instance_id: image_thumbnail(image) for image in store.images()}
                    self.ready.emit(('runtime-images-load', (store, previews), self.request))
                    return
                if self.request[1] == 'runtime-images-save':
                    from archsonde.runtime.screen_image_bundle import save_bundle
                    path, _, store = self.request
                    self.stage.emit('runtime_images_save')
                    self.ready.emit(('runtime-images-save', save_bundle(store, path), self.request))
                    return
                if self.request[1] == 'runtime-capture':
                    from archsonde.integrations.screen_capture import capture_display
                    serial, _, raw, instance = self.request
                    self.stage.emit('runtime_capture')
                    image = capture_display(raw, instance, serial)
                    self.ready.emit(('runtime-screenshot', (image, image_thumbnail(image)), self.request))
                    return
                if self.request[1] == 'runtime-screenshot':
                    from archsonde.runtime.screen_image import bind_image
                    path, _, raw, instance = self.request
                    self.stage.emit('runtime_screenshot')
                    image = bind_image(raw, instance, path)
                    preview = image_thumbnail(image)
                    self.ready.emit(('runtime-screenshot', (image, preview), self.request))
                    return
                if self.request[1] == 'runtime-source':
                    from archsonde.runtime.screen_source import query_runtime_source
                    instance, _, graph, raw, offset = self.request
                    self.stage.emit('runtime_source')
                    self.ready.emit(('runtime-source', query_runtime_source(graph, raw, instance, offset=offset), self.request))
                    return
                if self.request[1] in {'source', 'runtime-source-preview'}:
                    from archsonde.core.source_location import source_location, read_source
                    root, mode, graph, node, origin = self.request[:5]
                    self.stage.emit('source')
                    result = source_location(graph, node)
                    if root and result['status'] not in {'not_indexed', 'ambiguous'}:
                        result = read_source(graph, node, root)
                    self.ready.emit((mode, result, self.request if mode == 'runtime-source-preview' else origin))
                    return
                if self.request[1] == 'catalog-list':
                    path, _, name, offset = self.request
                    result = (project_catalog.history(path, name or None, limit=30, offset=offset)
                              if Path(path).exists() else dict(items=[], next_offset=None))
                    self.ready.emit(('catalog-list', result, self.request))
                    return
                if self.request[1] == 'catalog-save':
                    path, _, name, graph = self.request
                    self.ready.emit(('catalog-save', save_catalog_graph(path, name, graph), None))
                    return
                if self.request[1] == 'screens':
                    from archsonde.core.screen_map import screen_projection
                    self.stage.emit('screens')
                    graph = screen_projection(self.request[2], self.request[3])
                elif self.request[1] == 'git':
                    self.stage.emit('git')
                    graph = analyze_git(self.request[0], self.request[2], self.request[3])
                else:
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
            self.git_report = MemoryReport('git')
            self.screen_report = MemoryReport('screens')
            self.screen_graph = None
            self.source_origin = None
            self.runtime_candidate_page = None
            self.git_graph = None
            self.git_last_request = None
            self.worker = None
            self.graph = None
            self.last_request = None
            self.profiles_path = config_dir() / 'studio-profiles.sqlite3'
            self.catalog_query = None
            self.catalog_next_offset = None
            self.profile = QWebEngineProfile(app)  # outlives the window/page; off-the-record
            self.profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.MemoryHttpCache)
            self.profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies)
            self.handler = Handler({'session': self.report, 'git': self.git_report, 'screens': self.screen_report}, self.profile)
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
            shell = QVBoxLayout(central)
            self.tabs = QTabWidget()
            shell.addWidget(self.tabs, 1)
            self.architecture_tab = QWidget()
            self.projects_tab = QWidget()
            self.git_tab = QWidget()
            self.screens_tab = QWidget()
            self.source_tab = QWidget()
            self.tabs.addTab(self.architecture_tab, tr('qt_tab_architecture'))
            self.tabs.addTab(self.projects_tab, tr('qt_tab_projects'))
            self.tabs.addTab(self.git_tab, tr('qt_tab_git'))
            self.tabs.addTab(self.screens_tab, tr('qt_tab_screens'))
            self.tabs.addTab(self.source_tab, tr('qt_tab_source'))
            outer = QVBoxLayout(self.architecture_tab)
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
            self.source_button = QPushButton(tr('qt_source_open'))
            self.source_button.setEnabled(False)
            self.source_button.clicked.connect(lambda: self.open_source(False))
            graph_actions.addWidget(self.source_button)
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
            shell.addLayout(status)
            self.state = QLabel(tr('qt_ready'))
            self.state.setTextFormat(Qt.TextFormat.PlainText)
            self.state.setWordWrap(True)
            status.addWidget(self.state, 1)
            self.progress = QProgressBar()
            self.progress.setRange(0, 0)
            self.progress.setMaximumWidth(170)
            self.progress.hide()
            status.addWidget(self.progress)
            self.build_projects_tab()
            self.build_git_tab()
            self.build_screens_tab()
            self.build_source_tab()
            self.reload_profiles()

        def build_source_tab(self):
            layout = QVBoxLayout(self.source_tab)
            self.source_header = QLabel(tr('qt_source_empty'))
            self.source_header.setTextFormat(Qt.TextFormat.PlainText)
            self.source_header.setWordWrap(True)
            layout.addWidget(self.source_header)
            back = QPushButton(tr('qt_source_back'))
            back.clicked.connect(lambda: self.tabs.setCurrentWidget(
                self.source_origin or self.architecture_tab))
            layout.addWidget(back)
            self.runtime_candidate_panel = QWidget()
            candidate_layout = QVBoxLayout(self.runtime_candidate_panel)
            self.runtime_candidate_choice = QComboBox()
            self.runtime_candidate_choice.currentIndexChanged.connect(self.runtime_candidate_controls)
            candidate_layout.addWidget(self.runtime_candidate_choice)
            actions = QHBoxLayout()
            self.runtime_candidate_open = QPushButton(tr('qt_runtime_candidate_open'))
            self.runtime_candidate_open.clicked.connect(self.open_runtime_candidate)
            self.runtime_candidate_first = QPushButton(tr('qt_runtime_candidate_first'))
            self.runtime_candidate_first.clicked.connect(lambda: self.request_runtime_candidate_page(0))
            self.runtime_candidate_next = QPushButton(tr('qt_runtime_candidate_next'))
            self.runtime_candidate_next.clicked.connect(lambda: self.request_runtime_candidate_page(
                self.runtime_candidate_page.result['next_offset'] if self.runtime_candidate_page else None))
            for button in (self.runtime_candidate_open, self.runtime_candidate_first, self.runtime_candidate_next):
                actions.addWidget(button)
            candidate_layout.addLayout(actions)
            layout.addWidget(self.runtime_candidate_panel)
            self.runtime_candidate_panel.hide()
            self.source_text = QPlainTextEdit()
            self.source_text.setReadOnly(True)
            self.source_text.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
            layout.addWidget(self.source_text, 1)

        def open_source(self, screens):
            if self.worker is not None or self.graph is None:
                return
            view = self.screens_view if screens else self.view
            report = self.screen_report if screens else self.report
            shown_graph = self.screen_graph if screens else self.graph
            graph = self.graph
            request = self.last_request
            origin = self.screens_tab if screens else self.architecture_tab
            url = report.url
            if not url or shown_graph is None or view.url().toString() != url:
                return

            def selected(node):
                if (self.worker is not None or graph is not self.graph or report.url != url
                        or view.url().toString() != url):
                    return
                if not isinstance(node, str) or not any(n['id'] == node for n in shown_graph['nodes']):
                    self.state.setText(tr('qt_source_empty'))
                    return
                from archsonde.core.source_location import SOURCE_ANALYSES
                root = request[0] if request and request[1] in {
                    'gradle', 'inventory', 'java', 'kotlin', 'unified'} and graph.get('analysis') in SOURCE_ANALYSES else None
                self.start_request((root, 'source', graph, node, origin))

            view.page().runJavaScript("typeof current === 'string' ? current : null", selected)

        def accept_source(self, result, origin, *, runtime=False):
            if not runtime:
                self.invalidate_runtime_candidates()
            self.source_origin = origin
            status = result.get('preview_status', result['status'])
            self.source_header.setText(result['path'] + ':' + str(result['line'] or '—')
                                       + '\n' + tr('qt_source_status_' + status))
            if runtime:
                self.source_header.setText(self.source_header.text() + '\n' + tr('qt_runtime_source_caution'))
            excerpt = result.get('text')
            if excerpt is None:
                self.source_text.clear()
            else:
                first = result['start_line']
                self.source_text.setPlainText('\n'.join(
                    ('▶ ' if i == result['selected_line'] else '  ') + f'{i:6d}  {line}'
                    for i, line in enumerate(excerpt.split('\n'), first)))
            self.tabs.setCurrentWidget(self.source_tab)
            self.state.setText(tr('qt_source_status_' + status))

        def build_screens_tab(self):
            shell = QVBoxLayout(self.screens_tab)
            self.screen_modes = QTabWidget()
            shell.addWidget(self.screen_modes)
            static = QWidget()
            self.runtime_tab = QWidget()
            self.screen_modes.addTab(static, tr('qt_static_screens'))
            self.screen_modes.addTab(self.runtime_tab, tr('qt_runtime_screens'))
            layout = QVBoxLayout(static)
            self.build_runtime_tab()
            hint = QLabel(tr('qt_screens_hint'))
            hint.setWordWrap(True)
            layout.addWidget(hint)
            row = QHBoxLayout()
            layout.addLayout(row)
            self.screens_filter = QLineEdit()
            self.screens_filter.setPlaceholderText(tr('qt_screens_filter'))
            row.addWidget(self.screens_filter, 1)
            self.screens_choice = QComboBox()
            self.screens_choice.setMinimumWidth(220)
            self.screens_choice.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            row.addWidget(self.screens_choice, 2)
            self.screens_choice.addItem(tr('qt_screens_all'), None)
            self.screens_filter.textChanged.connect(self.refresh_screen_choices)
            self.screens_run = QPushButton(tr('qt_screens_run'))
            self.screens_run.setEnabled(False)
            self.screens_run.clicked.connect(self.start_screens)
            row.addWidget(self.screens_run)
            self.screens_export = QPushButton(tr('qt_export'))
            self.screens_export.setEnabled(False)
            self.screens_export.clicked.connect(self.export_screens)
            row.addWidget(self.screens_export)
            self.screens_source = QPushButton(tr('qt_source_open'))
            self.screens_source.setEnabled(False)
            self.screens_source.clicked.connect(lambda: self.open_source(True))
            row.addWidget(self.screens_source)
            row.addStretch(1)
            self.screens_status = QLabel(tr('qt_screens_empty'))
            self.screens_status.setTextFormat(Qt.TextFormat.PlainText)
            self.screens_status.setWordWrap(True)
            layout.addWidget(self.screens_status)
            self.screens_stack = QStackedWidget()
            self.screens_empty = QLabel(tr('qt_screens_empty'))
            self.screens_empty.setWordWrap(True)
            self.screens_stack.addWidget(self.screens_empty)
            self.screens_view = QWebEngineView()
            self.screens_page = LocalPage(self.profile, self.screens_view, 'screens')
            self.screens_view.setPage(self.screens_page)
            attr = QWebEngineSettings.WebAttribute
            for option in (attr.LocalContentCanAccessRemoteUrls, attr.LocalContentCanAccessFileUrls,
                           attr.JavascriptCanOpenWindows, attr.JavascriptCanAccessClipboard, attr.PluginsEnabled):
                self.screens_page.settings().setAttribute(option, False)
            self.screens_view.loadFinished.connect(self.screens_loaded)
            self.screens_stack.addWidget(self.screens_view)
            layout.addWidget(self.screens_stack, 1)

        def build_runtime_tab(self):
            self.runtime_snapshot = None
            self.runtime_raw = None
            self.runtime_images = None
            self.runtime_image_previews = {}
            self.runtime_tree_view = RuntimeTreeView()
            self.runtime_tree_items = {}
            layout = QVBoxLayout(self.runtime_tab)
            hint = QLabel(tr('qt_runtime_hint'))
            hint.setWordWrap(True)
            layout.addWidget(hint)
            bar = QHBoxLayout()
            layout.addLayout(bar)
            self.runtime_open = QPushButton(tr('qt_runtime_open'))
            self.runtime_open.clicked.connect(self.open_runtime)
            self.runtime_observation_save = QPushButton(tr('qt_runtime_observation_save'))
            self.runtime_observation_save.clicked.connect(self.save_runtime_observation)
            self.runtime_branch = QPushButton(tr('qt_runtime_branch'))
            self.runtime_branch.clicked.connect(self.select_runtime_branch)
            self.runtime_all = QPushButton(tr('qt_screens_all'))
            self.runtime_all.clicked.connect(lambda: self.show_runtime())
            self.runtime_clear = QPushButton(tr('qt_runtime_clear'))
            self.runtime_clear.clicked.connect(self.clear_runtime)
            self.runtime_source = QPushButton(tr('qt_runtime_source'))
            self.runtime_source.clicked.connect(self.open_runtime_source)
            for button in (self.runtime_open, self.runtime_observation_save, self.runtime_branch, self.runtime_all, self.runtime_clear, self.runtime_source):
                bar.addWidget(button)
            transfer = QGroupBox(tr('qt_runtime_pull'))
            form = QFormLayout(transfer)
            self.runtime_serial = QLineEdit()
            self.runtime_package = QLineEdit()
            self.runtime_filename = QLineEdit()
            self.runtime_filename.setPlaceholderText('archsonde-screen-NAME.json')
            form.addRow(tr('cli_screen_serial'), self.runtime_serial)
            form.addRow(tr('cli_screen_package'), self.runtime_package)
            form.addRow(tr('cli_screen_filename'), self.runtime_filename)
            self.runtime_pull = QPushButton(tr('qt_runtime_pull'))
            self.runtime_pull.clicked.connect(self.pull_runtime)
            form.addRow(self.runtime_pull)
            self.runtime_fragment_filename = QLineEdit()
            self.runtime_fragment_filename.setPlaceholderText('archsonde-fragment-NAME.asf')
            form.addRow(tr('cli_fragment_file'), self.runtime_fragment_filename)
            self.runtime_fragment_pull = QPushButton(tr('qt_runtime_fragment_pull'))
            self.runtime_fragment_pull.clicked.connect(self.pull_runtime_fragment)
            form.addRow(self.runtime_fragment_pull)
            self.runtime_fragment_open = QPushButton(tr('qt_runtime_fragment_open'))
            self.runtime_fragment_open.clicked.connect(self.open_runtime_fragment)
            form.addRow(self.runtime_fragment_open)
            layout.addWidget(transfer)
            self.runtime_status = QLabel(tr('qt_runtime_empty'))
            self.runtime_status.setTextFormat(Qt.TextFormat.PlainText)
            self.runtime_status.setWordWrap(True)
            layout.addWidget(self.runtime_status)
            viewbar = QHBoxLayout()
            self.runtime_search = QLineEdit()
            self.runtime_search.setPlaceholderText(tr('qt_runtime_search'))
            self.runtime_search.returnPressed.connect(self.find_runtime_next)
            self.runtime_search_next = QPushButton(tr('qt_runtime_search_next'))
            self.runtime_search_next.clicked.connect(self.find_runtime_next)
            self.runtime_thumbnail_mode = QComboBox()
            for label, width in (('compact', 0), ('small', 96), ('medium', 160), ('large', 240)):
                self.runtime_thumbnail_mode.addItem(tr('qt_runtime_thumbnail_' + label), width)
            self.runtime_thumbnail_mode.setCurrentIndex(2)
            self.runtime_thumbnail_mode.currentIndexChanged.connect(self.update_runtime_thumbnails)
            viewbar.addWidget(self.runtime_search, 1)
            viewbar.addWidget(self.runtime_search_next)
            viewbar.addWidget(self.runtime_thumbnail_mode)
            self.runtime_view_mode = QComboBox()
            self.runtime_view_mode.addItem(tr('qt_runtime_canvas_tree'), 'tree')
            self.runtime_view_mode.addItem(tr('qt_runtime_canvas'), 'canvas')
            viewbar.addWidget(self.runtime_view_mode)
            layout.addLayout(viewbar)
            self.runtime_tree = QTreeWidget()
            self.runtime_tree.setHeaderLabels([tr('qt_runtime_class'), tr('qt_runtime_kind'),
                                               tr('qt_runtime_id'), tr('qt_runtime_depth'), tr('qt_runtime_image_column')])
            self.runtime_tree.setUniformRowHeights(False)
            self.runtime_tree.setIndentation(12)
            self.runtime_tree.setColumnWidth(0, 380)
            self.runtime_tree.header().setStretchLastSection(False)
            self.runtime_tree.header().moveSection(4, 1)
            self.runtime_views = QStackedWidget()
            self.runtime_views.addWidget(self.runtime_tree)
            canvas_panel = QWidget()
            canvas_layout = QVBoxLayout(canvas_panel)
            canvas_layout.setContentsMargins(0, 0, 0, 0)
            controls = QHBoxLayout()
            self.runtime_canvas = RuntimeCanvas(tr)
            self.runtime_canvas.picked.connect(self.select_runtime_item)
            self.runtime_canvas_fit = QPushButton(tr('qt_runtime_canvas_fit'))
            self.runtime_canvas_fit.clicked.connect(self.runtime_canvas.fit_cards)
            self.runtime_canvas_plus = QPushButton('+')
            self.runtime_canvas_plus.setAccessibleName(tr('qt_runtime_canvas_zoom_in'))
            self.runtime_canvas_plus.clicked.connect(lambda: self.runtime_canvas.zoom_by(1.2))
            self.runtime_canvas_minus = QPushButton('−')
            self.runtime_canvas_minus.setAccessibleName(tr('qt_runtime_canvas_zoom_out'))
            self.runtime_canvas_minus.clicked.connect(lambda: self.runtime_canvas.zoom_by(1/1.2))
            self.runtime_canvas_expand = QPushButton(tr('qt_runtime_canvas_expand'))
            self.runtime_canvas_expand.clicked.connect(self.toggle_runtime_canvas_children)
            for button in (self.runtime_canvas_fit, self.runtime_canvas_minus, self.runtime_canvas_plus, self.runtime_canvas_expand):
                controls.addWidget(button)
            controls.addStretch(1)
            canvas_layout.addLayout(controls)
            self.runtime_canvas_count = QLabel()
            self.runtime_canvas_count.setWordWrap(True)
            canvas_layout.addWidget(self.runtime_canvas_count)
            canvas_layout.addWidget(self.runtime_canvas, 1)
            self.runtime_views.addWidget(canvas_panel)
            self.runtime_view_mode.currentIndexChanged.connect(self.switch_runtime_view)
            self.runtime_canvas_timer = QTimer(self.runtime_tab)
            self.runtime_canvas_timer.setSingleShot(True)
            self.runtime_canvas_timer.timeout.connect(self.refresh_runtime_canvas)
            self.runtime_tree.itemExpanded.connect(lambda *_: self.runtime_canvas_timer.start(0))
            self.runtime_tree.itemCollapsed.connect(lambda *_: self.runtime_canvas_timer.start(0))
            split = QSplitter(Qt.Orientation.Horizontal)
            split.addWidget(self.runtime_views)
            panel = QGroupBox(tr('qt_runtime_image_column'))
            panel_layout = QVBoxLayout(panel)
            self.runtime_image_attach = QPushButton(tr('qt_runtime_image_attach'))
            self.runtime_image_attach.clicked.connect(self.attach_runtime_image)
            self.runtime_image_remove = QPushButton(tr('qt_runtime_image_remove'))
            self.runtime_image_remove.clicked.connect(self.remove_runtime_image)
            panel_layout.addWidget(self.runtime_image_attach)
            self.runtime_image_capture = QPushButton(tr('qt_runtime_image_capture'))
            self.runtime_image_capture.clicked.connect(self.capture_runtime_image)
            panel_layout.addWidget(self.runtime_image_capture)
            panel_layout.addWidget(self.runtime_image_remove)
            self.runtime_images_save = QPushButton(tr('qt_runtime_images_save'))
            self.runtime_images_save.clicked.connect(self.save_runtime_images)
            self.runtime_images_load = QPushButton(tr('qt_runtime_images_load'))
            self.runtime_images_load.clicked.connect(self.load_runtime_images)
            panel_layout.addWidget(self.runtime_images_save)
            panel_layout.addWidget(self.runtime_images_load)
            self.runtime_image_preview = QLabel()
            self.runtime_image_preview.setFixedSize(360, 240)
            self.runtime_image_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
            panel_layout.addWidget(self.runtime_image_preview)
            self.runtime_image_status = QLabel()
            self.runtime_image_status.setWordWrap(True)
            self.runtime_image_status.setTextFormat(Qt.TextFormat.PlainText)
            panel_layout.addWidget(self.runtime_image_status)
            caution = QLabel(tr('qt_runtime_image_caution'))
            caution.setWordWrap(True)
            panel_layout.addWidget(caution)
            panel_layout.addStretch(1)
            split.addWidget(panel)
            split.setStretchFactor(0, 1)
            split.setStretchFactor(1, 0)
            split.setSizes([800, 400])
            layout.addWidget(split, 1)
            self.runtime_tree.itemSelectionChanged.connect(self.runtime_selection)
            self.update_runtime_thumbnails()
            self.runtime_selection()

        def runtime_selection(self):
            present = self.runtime_snapshot is not None
            self.runtime_observation_save.setEnabled(present)
            self.runtime_search.setEnabled(present)
            self.runtime_search_next.setEnabled(present)
            self.runtime_thumbnail_mode.setEnabled(present and self.runtime_view_mode.currentData() == 'tree')
            self.runtime_view_mode.setEnabled(present)
            self.runtime_branch.setEnabled(present and bool(self.runtime_tree.selectedItems()))
            self.runtime_all.setEnabled(present)
            self.runtime_clear.setEnabled(present)
            self.runtime_source.setEnabled(present and self.graph is not None and bool(self.runtime_tree.selectedItems()))
            self.refresh_runtime_image()

        def runtime_instance(self):
            items = self.runtime_tree.selectedItems()
            return items[0].data(0, Qt.ItemDataRole.UserRole) if items else None

        def refresh_runtime_image(self):
            key = self.runtime_instance()
            image = self.runtime_images.get(key) if self.runtime_images is not None else None
            active = self.runtime_images is not None and key is not None
            self.runtime_image_attach.setEnabled(active)
            self.runtime_image_capture.setEnabled(active and key in self.runtime_images.activity_ids)
            self.runtime_image_remove.setEnabled(image is not None)
            self.runtime_images_save.setEnabled(self.runtime_images is not None and bool(self.runtime_images.images()))
            self.runtime_images_load.setEnabled(self.runtime_images is not None)
            self.runtime_image_preview.clear()
            if image is None:
                self.runtime_image_status.setText(tr('qt_runtime_image_empty'))
            else:
                self.runtime_image_preview.setPixmap(QPixmap.fromImage(self.runtime_image_previews[key]))
                self.runtime_image_status.setText(tr('qt_runtime_image_info').format(
                    width=image.width, height=image.height, digest=image.image_sha256[:12], instance=key)
                    + '\n' + tr('qt_runtime_image_evidence_' + image.evidence))
            for item in self.runtime_tree.selectedItems():
                self.decorate_runtime_item(item)
            self.refresh_runtime_canvas()

        def switch_runtime_view(self, *_):
            self.runtime_views.setCurrentIndex(self.runtime_view_mode.currentIndex())
            self.runtime_selection()

        def refresh_runtime_canvas(self):
            key = self.runtime_instance()
            if self.runtime_view_mode.currentData() != 'canvas':
                if self.runtime_canvas.snapshot is self.runtime_snapshot:
                    self.runtime_canvas.refresh_images(self.runtime_images, self.runtime_image_previews, key)
                return
            item = self.runtime_tree_items.get(key)
            expanded = {k for k, v in self.runtime_tree_items.items() if v.isExpanded()}
            count = self.runtime_canvas.sync(self.runtime_snapshot, self.runtime_tree_view.root, expanded,
                                             key, self.runtime_images, self.runtime_image_previews)
            self.runtime_canvas_count.setText(tr('qt_runtime_canvas_count').format(count=count, total=len(self.runtime_tree_items)))
            for button in (self.runtime_canvas_fit, self.runtime_canvas_plus, self.runtime_canvas_minus):
                button.setEnabled(count > 0)
            self.runtime_canvas_expand.setEnabled(item is not None and item.childCount() > 0)
            self.runtime_canvas_expand.setText(tr('qt_runtime_canvas_collapse' if item is not None and item.isExpanded() else 'qt_runtime_canvas_expand'))

        def toggle_runtime_canvas_children(self):
            item = self.runtime_tree_items.get(self.runtime_instance())
            if item is not None and item.childCount():
                item.setExpanded(not item.isExpanded())
                self.refresh_runtime_canvas()

        def decorate_runtime_item(self, item):
            key = item.data(0, Qt.ItemDataRole.UserRole)
            image = self.runtime_images.get(key) if self.runtime_images is not None else None
            width = self.runtime_thumbnail_mode.currentData()
            item.setText(4, tr('qt_runtime_image_present') if image is not None else '')
            item.setToolTip(4, tr('qt_runtime_image_evidence_' + image.evidence) if image else tr('qt_runtime_image_empty'))
            if image is not None and width and key in self.runtime_image_previews:
                item.setIcon(4, QIcon(QPixmap.fromImage(self.runtime_image_previews[key])))
                item.setSizeHint(4, QSize(width + 65, width * 2 // 3 + 8))
            else:
                item.setIcon(4, QIcon())
                item.setData(4, Qt.ItemDataRole.SizeHintRole, None)

        def update_runtime_thumbnails(self, *_):
            width = self.runtime_thumbnail_mode.currentData()
            self.runtime_tree.setIconSize(QSize(width or 16, width * 2 // 3 if width else 16))
            self.runtime_tree.setColumnWidth(4, max(100, width + 65))
            self.runtime_tree.setUpdatesEnabled(False)
            try:
                for item in self.runtime_tree_items.values():
                    self.decorate_runtime_item(item)
            finally:
                self.runtime_tree.setUpdatesEnabled(True)

        def select_runtime_item(self, key):
            item = self.runtime_tree_items.get(key)
            if item is None:
                return
            parent = item.parent()
            while parent is not None:
                parent.setExpanded(True)
                parent = parent.parent()
            self.runtime_tree.setCurrentItem(item)
            self.runtime_tree.scrollToItem(item)

        def find_runtime_next(self):
            key = self.runtime_tree_view.next_match(self.runtime_search.text(), self.runtime_instance())
            if key is None:
                self.state.setText(tr('qt_runtime_search_empty'))
            else:
                self.select_runtime_item(key)

        def save_runtime_images(self):
            if self.worker is not None or self.runtime_images is None or not self.runtime_images.images():
                return
            path, _ = QFileDialog.getSaveFileName(self, tr('qt_runtime_images_save'), 'screens.json', 'JSON (*.json)')
            if path:
                self.start_request((path, 'runtime-images-save', self.runtime_images))

        def load_runtime_images(self):
            if self.worker is not None or self.runtime_images is None:
                return
            path, _ = QFileDialog.getOpenFileName(self, tr('qt_runtime_images_load'), '', 'JSON (*.json)')
            if not path:
                return
            if self.runtime_images.images():
                yes, no = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
                if QMessageBox.question(self, 'ArchSonde', tr('qt_runtime_images_replace'), yes | no, no) != yes:
                    return
            self.start_request((path, 'runtime-images-load', self.runtime_raw))

        def capture_runtime_image(self):
            key = self.runtime_instance()
            if self.worker is not None or self.runtime_images is None or key not in self.runtime_images.activity_ids:
                return
            serial = self.runtime_serial.text().strip()
            if not serial:
                self.state.setText(tr('qt_runtime_capture_serial_required'))
                return
            yes, no = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
            if QMessageBox.question(self, 'ArchSonde', tr('qt_runtime_capture_confirm'), yes | no, no) != yes:
                return
            self.start_request((serial, 'runtime-capture', self.runtime_raw, key))

        def attach_runtime_image(self):
            key = self.runtime_instance()
            if self.worker is not None or self.runtime_images is None or key is None:
                return
            path, _ = QFileDialog.getOpenFileName(self, tr('qt_runtime_image_attach'), '', 'PNG (*.png)')
            if path:
                self.start_request((path, 'runtime-screenshot', self.runtime_raw, key))

        def remove_runtime_image(self):
            key = self.runtime_instance()
            if self.worker is not None or self.runtime_images is None or key is None:
                return
            self.runtime_images.remove(key)
            self.runtime_image_previews.pop(key, None)
            self.refresh_runtime_image()

        def open_runtime(self):
            if self.worker is not None:
                return
            path, _ = QFileDialog.getOpenFileName(self, tr('qt_runtime_open'), '', 'JSON (*.json)')
            if path:
                self.start_request((path, 'runtime-screens', None, None))

        def save_runtime_observation(self):
            if self.worker is not None or self.runtime_raw is None:
                return
            path, _ = QFileDialog.getSaveFileName(self, tr('qt_runtime_observation_save'), 'observation.json', 'JSON (*.json)')
            if path:
                self.start_request((path, 'runtime-observation-save', self.runtime_raw))

        def open_runtime_fragment(self):
            if self.worker is not None:
                return
            path, _ = QFileDialog.getOpenFileName(self, tr('qt_runtime_fragment_open'), '', 'ArchSonde (*.asf)')
            if path:
                self.start_request((path, 'runtime-fragment-local', None, None))

        def pull_runtime_fragment(self):
            if self.worker is not None:
                return
            serial, package, filename = (self.runtime_serial.text().strip(), self.runtime_package.text().strip(),
                                         self.runtime_fragment_filename.text().strip())
            if not all((serial, package, filename)):
                self.state.setText(tr('qt_runtime_pull_required'))
                return
            yes, no = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
            if QMessageBox.question(self, 'ArchSonde', tr('qt_runtime_fragment_confirm'), yes | no, no) != yes:
                return
            self.start_request((serial, 'runtime-fragment-pull', package, filename))

        def pull_runtime(self):
            if self.worker is not None:
                return
            serial = self.runtime_serial.text().strip()
            package = self.runtime_package.text().strip()
            filename = self.runtime_filename.text().strip()
            if not all((serial, package, filename)):
                self.state.setText(tr('qt_runtime_pull_required'))
                return
            yes = QMessageBox.StandardButton.Yes
            no = QMessageBox.StandardButton.No
            if QMessageBox.question(self, 'ArchSonde', tr('qt_runtime_pull_confirm'), yes | no, no) != yes:
                return
            self.start_request((serial, 'runtime-pull', package, filename))

        def open_runtime_source(self):
            items = self.runtime_tree.selectedItems()
            if self.worker is None and self.graph is not None and self.runtime_raw is not None and items:
                self.start_request((items[0].data(0, Qt.ItemDataRole.UserRole), 'runtime-source',
                                    self.graph, self.runtime_raw, 0))

        def invalidate_runtime_candidates(self):
            had_page = self.runtime_candidate_page is not None
            self.runtime_candidate_page = None
            self.runtime_candidate_panel.hide()
            self.runtime_candidate_choice.clear()
            if had_page:
                self.source_header.setText(tr('qt_source_empty'))
                self.source_text.clear()
                self.source_origin = None

        def runtime_candidate_controls(self, *_):
            page = self.runtime_candidate_page
            active = self.worker is None and page is not None and page.matches(self.graph, self.runtime_raw)
            self.runtime_candidate_open.setEnabled(active and self.runtime_candidate_choice.currentData() in page.nodes)
            self.runtime_candidate_first.setEnabled(active and page.offset != 0)
            self.runtime_candidate_next.setEnabled(active and page.result['next_offset'] is not None)

        def request_runtime_candidate_page(self, offset):
            page = self.runtime_candidate_page
            if self.worker is None and page is not None:
                request = page.page_request(self.graph, self.runtime_raw, offset)
                if request is not None:
                    self.start_request(request)

        def open_runtime_candidate(self):
            page = self.runtime_candidate_page
            if self.worker is None and page is not None:
                request = page.preview_request(self.graph, self.runtime_raw,
                    self.runtime_candidate_choice.currentData(), self.last_request, self.screens_tab)
                if request is not None:
                    self.start_request(request)

        def accept_runtime_source(self, result, request):
            page = RuntimeSourcePage(request, result)
            if not page.matches(self.graph, self.runtime_raw):
                return
            self.runtime_candidate_page = page
            self.runtime_candidate_choice.clear()
            self.runtime_candidate_choice.addItem(tr('qt_runtime_candidate_select'), None)
            for item in result['items']:
                label = item['path'] + ':' + str(item['line'] or '—') + ' · ' + (item['project_id'] or '—') + ' · ' + item['node']
                self.runtime_candidate_choice.addItem(label, item['node'])
            self.runtime_candidate_panel.show()
            self.runtime_candidate_controls()
            self.source_origin = self.screens_tab
            self.source_header.setText(result['instance']['class_name'] + '\n' +
                                       tr('qt_runtime_source_' + result['status']) + ' · ' + str(result['total']) + '\n' +
                                       tr('qt_runtime_source_caution'))
            lines = []
            for item in result['items']:
                lines.extend([item['path'] + ':' + str(item['line'] or '—'),
                              tr('qt_runtime_source_node') + ': ' + item['node'],
                              tr('qt_runtime_source_module') + ': ' + (item['module_id'] or '—'),
                              tr('qt_runtime_source_project') + ': ' + (item['project_id'] or '—'),
                              'Evidence: ' + item['identity_evidence'], ''])
            lines.append(tr('qt_runtime_candidate_range').format(
                start=page.offset + 1 if result['items'] else 0,
                end=page.offset + len(result['items']) if result['items'] else 0, total=result['total']))
            self.source_text.setPlainText('\n'.join(lines))
            self.tabs.setCurrentWidget(self.source_tab)
            self.state.setText(tr('qt_runtime_source_' + result['status']))

        def clear_runtime(self):
            self.invalidate_runtime_candidates()
            self.runtime_snapshot = None
            self.runtime_raw = None
            self.runtime_images = None
            self.runtime_image_previews.clear()
            self.runtime_tree_view = RuntimeTreeView()
            self.runtime_tree_items = {}
            self.runtime_canvas.clear_runtime()
            self.runtime_search.clear()
            self.runtime_tree.clear()
            self.runtime_status.setText(tr('qt_runtime_empty'))
            self.runtime_selection()

        def select_runtime_branch(self):
            items = self.runtime_tree.selectedItems()
            if items:
                self.show_runtime(items[0].data(0, Qt.ItemDataRole.UserRole))

        def show_runtime(self, root=None):
            snapshot = self.runtime_snapshot
            if snapshot is None:
                return
            fresh = snapshot is not self.runtime_tree_view.snapshot
            rows, selected, expanded = self.runtime_tree_view.rebuild(
                snapshot, root, selected=self.runtime_instance(),
                expanded={key for key, item in self.runtime_tree_items.items() if item.isExpanded()})
            if fresh:
                self.runtime_search.clear()
                self.runtime_canvas.clear_runtime()
            self.runtime_tree.setUpdatesEnabled(False)
            blocked = self.runtime_tree.blockSignals(True)
            try:
                self.runtime_tree_items = {}
                self.runtime_tree.clear()
                items = self.runtime_tree_items
                for row in rows:
                    key, parent = row['id'], row['parent_id']
                    owner = items.get(parent, self.runtime_tree)
                    item = QTreeWidgetItem(owner, [row['class_name'], row['kind'], key, str(row['depth']), ''])
                    item.setData(0, Qt.ItemDataRole.UserRole, key)
                    item.setToolTip(0, row['class_name'])
                    items[key] = item
                    self.decorate_runtime_item(item)
                for key in expanded:
                    items[key].setExpanded(True)
                if selected is not None:
                    self.runtime_tree.setCurrentItem(items[selected])
                self.runtime_status.setText(tr('qt_runtime_summary').format(
                    package=snapshot['package'], pid=snapshot['pid'], capture=snapshot['capture_id'],
                    count=len(items), total=len(snapshot['instances']), timestamp=snapshot['captured_at_ms']))
            finally:
                self.runtime_tree.blockSignals(blocked)
                self.runtime_tree.setUpdatesEnabled(True)
            if selected is not None:
                self.runtime_tree.scrollToItem(self.runtime_tree_items[selected])
            self.runtime_selection()

        def refresh_screen_choices(self, *_):
            from archsonde.core.screen_map import screen_entries
            old = self.screens_choice.currentData()
            self.screens_choice.clear()
            self.screens_choice.addItem(tr('qt_screens_all'), None)
            if self.graph is not None:
                query = self.screens_filter.text().casefold()
                rows = [n for n in screen_entries(self.graph)
                        if query in ' '.join(str(n.get(k, '')) for k in
                                            ('id', 'name', 'kind', 'path', 'project_id')).casefold()]
                for n in rows[:200]:
                    self.screens_choice.addItem(str(n.get('name', n['id'])) + ' · ' +
                                                str(n.get('path', n['id'])), n['id'])
                self.screens_choice.setToolTip(tr('qt_screens_matches').format(count=len(rows)))
                index = self.screens_choice.findData(old)
                if index >= 0:
                    self.screens_choice.setCurrentIndex(index)

        def start_screens(self):
            if self.graph is not None and self.worker is None:
                self.start_request((None, 'screens', self.graph, self.screens_choice.currentData()))

        def accept_screens(self, graph, result):
            data, nodes, edges, _ = result
            if not graph['nodes']:
                self.screens_status.setText(tr('qt_screens_no_nodes'))
                self.state.setText(tr('qt_screens_no_nodes'))
                self.invalidate_screens(tr('qt_screens_no_nodes'))
                return
            url = self.screen_report.replace(data)
            self.screen_graph = graph
            self.screens_status.setText(tr('qt_screens_summary').format(
                screens=graph['screen_map_count'], nodes=nodes, edges=edges))
            self.screens_stack.setCurrentWidget(self.screens_view)
            self.tabs.setCurrentWidget(self.screens_tab)
            self.screens_view.load(QUrl(url))
            self.state.setText(tr('qt_screens_ready'))

        def invalidate_screens(self, message):
            self.screens_view.stop()
            self.screen_report.clear()
            self.screen_graph = None
            self.screens_source.setEnabled(False)
            self.screens_stack.setCurrentWidget(self.screens_empty)
            self.screens_empty.setText(message)
            self.screens_status.setText(message)
            self.screens_export.setEnabled(False)

        def screens_loaded(self, ok):
            if not ok and self.screen_report.data:
                self.screens_status.setText(tr('qt_load_failed'))

        def export_screens(self):
            path, _ = QFileDialog.getSaveFileName(self, tr('qt_export'), 'screens.html', 'HTML (*.html)')
            if path:
                try:
                    self.screen_report.export(path)
                    self.state.setText(tr('qt_exported') + ': ' + path)
                except (OSError, ValueError) as exc:
                    self.failure(str(exc))

        def build_git_tab(self):
            layout = QVBoxLayout(self.git_tab)
            self.git_form = QWidget()
            layout.addWidget(self.git_form)
            form = QFormLayout(self.git_form)
            row = QHBoxLayout()
            self.git_repo = QLineEdit()
            row.addWidget(self.git_repo, 1)
            browse = QPushButton(tr('gui_browse'))
            browse.clicked.connect(lambda: self.choose(self.git_repo))
            row.addWidget(browse)
            use_project = QPushButton(tr('qt_git_use_project'))
            use_project.clicked.connect(lambda: self.git_repo.setText(self.path.text()))
            row.addWidget(use_project)
            form.addRow(tr('cli_history_repo'), row)
            self.git_mode = QComboBox()
            for mode in FIELDS:
                self.git_mode.addItem(tr('qt_git_' + mode), mode)
            form.addRow(tr('qt_git_operation'), self.git_mode)
            self.git_fields = {}
            self.git_rows = {}
            for key, label, default in (
                    ('file', 'cli_history_file', ''), ('ref', 'cli_history_ref', 'HEAD'),
                    ('before', 'cli_diff_before', 'HEAD~1'), ('after', 'cli_diff_after', 'HEAD'),
                    ('old_path', 'cli_diff_old_path', ''), ('left', 'cli_delta_left', ''),
                    ('right', 'cli_delta_right', '')):
                edit = QLineEdit(default)
                self.git_fields[key] = edit
                if key in {'file', 'old_path', 'left', 'right'}:
                    container = QWidget()
                    line = QHBoxLayout(container)
                    line.setContentsMargins(0, 0, 0, 0)
                    line.addWidget(edit, 1)
                    button = QPushButton(tr('gui_browse'))
                    button.clicked.connect(lambda checked=False, key=key: self.choose_git_file(key))
                    line.addWidget(button)
                    widget = container
                else:
                    widget = edit
                form.addRow(tr(label), widget)
                self.git_rows[key] = widget
            scope = QComboBox()
            for value in ('revision', 'branches', 'renames'):
                scope.addItem(tr('qt_git_scope_' + value), value)
            self.git_fields['scope'] = self.git_rows['scope'] = scope
            form.addRow(tr('qt_git_scope'), scope)
            for key, label, minimum, maximum, default in (
                    ('limit', 'cli_limit', 1, 2000, 200),
                    ('parent', 'qt_git_parent', 0, 128, 0),
                    ('context', 'cli_diff_context', 0, 20, 3)):
                spin = QSpinBox()
                spin.setRange(minimum, maximum)
                spin.setValue(default)
                if key == 'parent':
                    spin.setSpecialValueText(tr('qt_git_parent_auto'))
                self.git_fields[key] = self.git_rows[key] = spin
                form.addRow(tr(label), spin)
            self.git_layout = form
            self.git_mode.currentIndexChanged.connect(self.git_mode_changed)
            scope.currentIndexChanged.connect(self.git_scope_changed)
            self.git_mode_changed()
            row = QHBoxLayout()
            layout.addLayout(row)
            self.git_run = QPushButton(tr('qt_git_run'))
            self.git_run.clicked.connect(self.start_git)
            row.addWidget(self.git_run)
            self.git_repeat = QPushButton(tr('qt_repeat'))
            self.git_repeat.setEnabled(False)
            self.git_repeat.clicked.connect(self.repeat_git)
            row.addWidget(self.git_repeat)
            self.git_json = QPushButton(tr('qt_export_graph'))
            self.git_json.setEnabled(False)
            self.git_json.clicked.connect(lambda: self.export_git(False))
            row.addWidget(self.git_json)
            self.git_html = QPushButton(tr('qt_export'))
            self.git_html.setEnabled(False)
            self.git_html.clicked.connect(lambda: self.export_git(True))
            row.addWidget(self.git_html)
            row.addStretch(1)
            hint = QLabel(tr('qt_git_hint'))
            hint.setWordWrap(True)
            layout.addWidget(hint)
            self.git_result = QLabel(tr('qt_git_empty'))
            self.git_result.setTextFormat(Qt.TextFormat.PlainText)
            self.git_result.setWordWrap(True)
            layout.addWidget(self.git_result)
            self.git_stack = QStackedWidget()
            self.git_stack.addWidget(QLabel(tr('qt_git_empty')))
            self.git_view = QWebEngineView()
            self.git_page = LocalPage(self.profile, self.git_view, 'git')
            self.git_view.setPage(self.git_page)
            attr = QWebEngineSettings.WebAttribute
            for option in (attr.LocalContentCanAccessRemoteUrls, attr.LocalContentCanAccessFileUrls,
                           attr.JavascriptCanOpenWindows, attr.JavascriptCanAccessClipboard,
                           attr.PluginsEnabled):
                self.git_page.settings().setAttribute(option, False)
            self.git_view.loadFinished.connect(self.git_loaded)
            self.git_stack.addWidget(self.git_view)
            layout.addWidget(self.git_stack, 1)

        def git_mode_changed(self, *_):
            mode = self.git_mode.currentData()
            for key, widget in self.git_rows.items():
                self.git_layout.setRowVisible(widget, key in FIELDS[mode])
            limit = self.git_fields['limit']
            limit.setMaximum(500 if mode == 'history' else 2000)
            limit.setValue(200 if mode == 'history' else 500)
            self.git_scope_changed()

        def git_scope_changed(self, *_):
            self.git_fields['ref'].setEnabled(not (self.git_mode.currentData() == 'history'
                                                 and self.git_fields['scope'].currentData() == 'branches'))

        def choose_git_file(self, key):
            root = self.git_repo.text().strip()
            if key in {'file', 'old_path'} and not root:
                self.state.setText(tr('qt_git_repo_required'))
                return
            path, _ = QFileDialog.getOpenFileName(self, tr('gui_browse'), root,
                                                  'JSON (*.json)' if key in {'left', 'right'} else 'All files (*)')
            if not path:
                return
            try:
                if key in {'file', 'old_path'}:
                    path = Path(path).absolute().relative_to(Path(root).expanduser().absolute()).as_posix()
                self.git_fields[key].setText(str(path))
            except (ValueError, OSError, RuntimeError) as exc:
                self.failure(str(exc))

        def start_git(self):
            if self.worker is not None:
                return
            mode = self.git_mode.currentData()
            raw = self.git_repo.text().strip()
            if not raw:
                self.state.setText(tr('qt_git_repo_required'))
                return
            try:
                options = {}
                for key in FIELDS[mode]:
                    widget = self.git_fields[key]
                    if key == 'scope':
                        options[key] = widget.currentData()
                    elif key in {'limit', 'parent', 'context'}:
                        options[key] = widget.value()
                    else:
                        value = widget.text()
                        # File names are literal: preserve spaces including leading/trailing ones.
                        if key not in {'file', 'old_path'}:
                            value = value.strip()
                        if key in {'left', 'right'} and value:
                            value = str(Path(value).expanduser().absolute())
                        if key == 'ref' and mode == 'history' and self.git_fields['scope'].currentData() == 'branches':
                            value = 'HEAD'  # ignored by the all-local-branches request
                        if not value and key != 'old_path':
                            raise ValueError(tr('qt_git_required'))
                        options[key] = value
                self.start_request((str(Path(raw).expanduser().absolute()), 'git', mode, options))
            except (ValueError, OSError, RuntimeError) as exc:
                self.failure(str(exc))

        def repeat_git(self):
            if self.git_last_request is not None:
                self.start_request(self.git_last_request)

        def accept_git(self, graph, result, request):
            data, nodes, edges, complete = result
            url = self.git_report.replace(data)
            self.git_graph = graph
            self.git_last_request = request
            label = Path(request[0]).name + ' · ' + tr('qt_git_' + request[2])
            self.git_result.setText(label + ' · ' + tr('qt_summary').format(nodes=nodes, edges=edges)
                                    + ' · ' + tr('qt_complete' if complete else 'qt_partial'))
            self.git_stack.setCurrentWidget(self.git_view)
            self.tabs.setCurrentWidget(self.git_tab)
            self.state.setText(tr('qt_git_ready'))
            self.git_view.load(QUrl(url))

        def git_loaded(self, ok):
            if not ok and self.git_report.data:
                self.git_result.setText(self.git_result.text() + ' · ' + tr('qt_load_failed'))

        def export_git(self, html):
            if self.git_graph is None:
                return
            if self.git_graph.get('analysis') in {'git_file_diff', 'git_file_blame'}:
                if QMessageBox.question(self, 'ArchSonde', tr('qt_git_export_source')) != QMessageBox.StandardButton.Yes:
                    return
            path, _ = QFileDialog.getSaveFileName(self, tr('qt_export' if html else 'qt_export_graph'),
                                                 'git-report.html' if html else 'git-report.json',
                                                 'HTML (*.html)' if html else 'JSON (*.json)')
            if path:
                try:
                    if html:
                        self.git_report.export(path)
                    else:
                        export_graph(self.git_graph, path)
                    self.state.setText(tr('qt_exported') + ': ' + path)
                except (OSError, ValueError) as exc:
                    self.failure(str(exc))

        def build_projects_tab(self):
            layout = QVBoxLayout(self.projects_tab)
            settings = QGroupBox(tr('qt_profiles'))
            layout.addWidget(settings)
            form = QVBoxLayout(settings)
            hint = QLabel(tr('qt_profiles_hint'))
            hint.setWordWrap(True)
            form.addWidget(hint)
            row = QHBoxLayout()
            form.addLayout(row)
            self.profile_list = QComboBox()
            row.addWidget(self.profile_list, 1)
            self.apply_profile_button = QPushButton(tr('qt_apply_profile'))
            self.apply_profile_button.clicked.connect(self.apply_profile)
            row.addWidget(self.apply_profile_button)
            self.delete_profile_button = QPushButton(tr('qt_delete_profile'))
            self.delete_profile_button.clicked.connect(self.delete_profile)
            row.addWidget(self.delete_profile_button)
            self.reload_profiles_button = QPushButton(tr('qt_reload'))
            self.reload_profiles_button.clicked.connect(self.reload_profiles)
            row.addWidget(self.reload_profiles_button)
            self.profile_detail = QLabel()
            self.profile_detail.setTextFormat(Qt.TextFormat.PlainText)
            self.profile_detail.setWordWrap(True)
            form.addWidget(self.profile_detail)
            self.profile_list.currentIndexChanged.connect(self.profile_selected)
            row = QHBoxLayout()
            form.addLayout(row)
            self.profile_name = QLineEdit()
            self.profile_name.setPlaceholderText(tr('qt_profile_name'))
            row.addWidget(self.profile_name, 1)
            self.save_profile_button = QPushButton(tr('qt_save_profile'))
            self.save_profile_button.clicked.connect(self.save_profile)
            row.addWidget(self.save_profile_button)
            group = QGroupBox(tr('qt_catalog'))
            layout.addWidget(group)
            form = QVBoxLayout(group)
            hint = QLabel(tr('qt_catalog_hint'))
            hint.setWordWrap(True)
            form.addWidget(hint)
            row = QHBoxLayout()
            form.addLayout(row)
            self.catalog_path = QLineEdit(str(config_dir() / 'catalog.sqlite3'))
            row.addWidget(self.catalog_path, 1)
            self.catalog_browse = QPushButton(tr('gui_browse'))
            self.catalog_browse.clicked.connect(self.choose_catalog)
            row.addWidget(self.catalog_browse)
            row = QHBoxLayout()
            form.addLayout(row)
            self.catalog_name = QLineEdit()
            self.catalog_name.setPlaceholderText(tr('qt_catalog_name'))
            row.addWidget(self.catalog_name, 1)
            self.catalog_list_button = QPushButton(tr('qt_catalog_list'))
            self.catalog_list_button.clicked.connect(lambda: self.list_catalog(0))
            row.addWidget(self.catalog_list_button)
            self.catalog_save_button = QPushButton(tr('qt_catalog_save'))
            self.catalog_save_button.setEnabled(False)
            self.catalog_save_button.clicked.connect(self.save_catalog)
            row.addWidget(self.catalog_save_button)
            row = QHBoxLayout()
            form.addLayout(row)
            self.catalog_items = QComboBox()
            row.addWidget(self.catalog_items, 1)
            self.catalog_open_button = QPushButton(tr('qt_catalog_open'))
            self.catalog_open_button.setEnabled(False)
            self.catalog_open_button.clicked.connect(self.open_catalog)
            row.addWidget(self.catalog_open_button)
            self.catalog_next_button = QPushButton(tr('qt_catalog_next'))
            self.catalog_next_button.setEnabled(False)
            self.catalog_next_button.clicked.connect(self.next_catalog)
            row.addWidget(self.catalog_next_button)
            self.catalog_items.currentIndexChanged.connect(self.catalog_selected)
            self.catalog_path.textChanged.connect(self.clear_catalog_list)
            self.catalog_name.textChanged.connect(self.clear_catalog_list)
            layout.addStretch(1)

        def reload_profiles(self):
            try:
                previous = self.profile_list.currentText()
                rows = studio_profiles.list_profiles(self.profiles_path)
                self.profile_list.clear()
                for item in rows:
                    self.profile_list.addItem(item['name'], item)
                index = self.profile_list.findText(previous)
                if index >= 0:
                    self.profile_list.setCurrentIndex(index)
                self.profile_selected()
            except (OSError, ValueError, sqlite3.Error) as exc:
                self.failure(str(exc))

        def profile_selected(self, *_):
            item = self.profile_list.currentData()
            self.apply_profile_button.setEnabled(item is not None and self.worker is None)
            self.delete_profile_button.setEnabled(item is not None and self.worker is None)
            self.profile_detail.setText((item['root'] + '\n' + tr('qt_mode_' + item['mode']) +
                                         '\n' + (item['kotlin_home'] or '—') +
                                         '\n' + (item['java_executable'] or '—')) if item else '')

        def save_profile(self):
            try:
                def absolute(value):
                    return str(Path(value).expanduser().absolute()) if value else ''
                item = studio_profiles.profile(self.profile_name.text(), absolute(self.path.text().strip()),
                                                self.mode.currentData(), absolute(self.kotlin.text().strip()),
                                                absolute(self.java.text().strip()))
                index = self.profile_list.findText(item['name'])
                previous = self.profile_list.itemData(index) if index >= 0 else None
                if previous and QMessageBox.question(self, 'ArchSonde', tr('qt_profile_replace')) != QMessageBox.StandardButton.Yes:
                    return
                studio_profiles.save_profile(self.profiles_path, item, expected=previous)
                self.reload_profiles()
                self.profile_list.setCurrentText(item['name'])
                self.state.setText(tr('qt_profile_saved'))
            except (OSError, RuntimeError, ValueError, sqlite3.Error) as exc:
                self.failure(str(exc))

        def apply_profile(self):
            item = self.profile_list.currentData()
            if item:
                self.path.setText(item['root'])
                self.mode.setCurrentIndex(self.mode.findData(item['mode']))
                self.kotlin.setText(item['kotlin_home'])
                self.java.setText(item['java_executable'])
                self.profile_name.setText(item['name'])
                self.tabs.setCurrentWidget(self.architecture_tab)
                self.state.setText(tr('qt_profile_applied'))

        def delete_profile(self):
            item = self.profile_list.currentData()
            if item and QMessageBox.question(self, 'ArchSonde', tr('qt_profile_remove_confirm')) == QMessageBox.StandardButton.Yes:
                try:
                    studio_profiles.delete_profile(self.profiles_path, item)
                    self.reload_profiles()
                    self.state.setText(tr('qt_profile_deleted'))
                except (OSError, ValueError, sqlite3.Error) as exc:
                    self.failure(str(exc))

        def choose_catalog(self):
            path, _ = QFileDialog.getOpenFileName(self, tr('qt_catalog'), self.catalog_path.text(),
                                                  'SQLite (*.sqlite3 *.db);;All files (*)')
            if path:
                self.catalog_path.setText(path)

        def clear_catalog_list(self, *_):
            self.catalog_query = None
            self.catalog_next_offset = None
            self.catalog_items.clear()
            self.catalog_selected()

        def catalog_selected(self, *_):
            self.catalog_open_button.setEnabled(self.worker is None and self.catalog_items.currentData() is not None)
            self.catalog_next_button.setEnabled(self.worker is None and self.catalog_next_offset is not None)

        def catalog_file(self):
            raw = self.catalog_path.text().strip()
            if not raw:
                raise ValueError(tr('qt_catalog_path_required'))
            return str(Path(raw).expanduser().absolute())

        def list_catalog(self, offset):
            try:
                self.start_request((self.catalog_file(), 'catalog-list', self.catalog_name.text().strip(), offset))
            except (OSError, RuntimeError, ValueError) as exc:
                self.failure(str(exc))

        def next_catalog(self):
            if self.catalog_query and self.catalog_next_offset is not None:
                path, name = self.catalog_query
                self.start_request((path, 'catalog-list', name, self.catalog_next_offset))

        def open_catalog(self):
            item = self.catalog_items.currentData()
            if item:
                path, name, digest = item
                self.start_request((path, 'catalog', name, digest))

        def save_catalog(self):
            if not self.can_save_catalog():
                return
            try:
                path = self.catalog_file()
                name = self.catalog_name.text().strip()
                if not name:
                    raise ValueError(tr('qt_catalog_name'))
                if QMessageBox.question(self, 'ArchSonde',
                                        tr('qt_catalog_save_confirm').format(name=name)) != QMessageBox.StandardButton.Yes:
                    return
                self.start_request((path, 'catalog-save', name, self.graph))
            except (OSError, RuntimeError, ValueError) as exc:
                self.failure(str(exc))

        def can_save_catalog(self):
            return self.graph is not None and self.graph.get('analysis') in {
                'inventory', 'gradle_literals', 'java_source', 'kotlin_source', 'unified_source'}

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
            self.projects_tab.setEnabled(not value)
            self.git_form.setEnabled(not value)
            self.git_run.setEnabled(not value)
            self.git_repeat.setEnabled(not value and self.git_last_request is not None)
            self.git_json.setEnabled(not value and self.git_graph is not None)
            self.git_html.setEnabled(not value and bool(self.git_report.data))
            self.runtime_tab.setEnabled(not value)
            self.runtime_candidate_panel.setEnabled(not value)
            if not value:
                self.runtime_candidate_controls()
            self.screens_run.setEnabled(not value and self.graph is not None)
            self.screens_filter.setEnabled(not value)
            self.screens_choice.setEnabled(not value)
            self.screens_export.setEnabled(not value and bool(self.screen_report.data))
            self.screens_source.setEnabled(not value and bool(self.screen_report.data))
            self.source_button.setEnabled(not value and bool(self.report.data))
            self.catalog_save_button.setEnabled(not value and self.can_save_catalog())
            self.profile_selected()
            self.catalog_selected()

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
                    path = str(Path(path).expanduser().resolve(strict=True))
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
            if graph == 'runtime-observation-save':
                self.state.setText(tr('qt_runtime_observation_saved'))
                return
            if graph == 'runtime-fragment':
                snapshot, store, preview = report
                self.invalidate_runtime_candidates()
                self.runtime_raw, self.runtime_snapshot, self.runtime_images = request, snapshot, store
                key = store.images()[0].instance_id
                self.runtime_image_previews = {key: preview}
                self.show_runtime()
                self.select_runtime_item(key)
                self.tabs.setCurrentWidget(self.screens_tab)
                self.screen_modes.setCurrentWidget(self.runtime_tab)
                self.state.setText(tr('qt_runtime_fragment_ready'))
                return
            if graph == 'runtime-images-save':
                self.state.setText(tr('qt_runtime_images_saved'))
                return
            if graph == 'runtime-images-load':
                if request[2] is self.runtime_raw:
                    self.runtime_images, self.runtime_image_previews = report
                    self.show_runtime(self.runtime_tree_view.root)
                    self.state.setText(tr('qt_runtime_images_loaded'))
                return
            if graph == 'runtime-screenshot':
                if request[2] is not self.runtime_raw or self.runtime_images is None:
                    return
                image, preview = report
                try:
                    self.runtime_images.put(image)
                except ValueError as exc:
                    self.failure(str(exc))
                    return
                self.runtime_image_previews[image.instance_id] = preview
                self.refresh_runtime_image()
                self.state.setText(tr('qt_runtime_image_ready'))
                return
            if graph == 'runtime-screens':
                from archsonde.runtime.screen_image import ScreenImageSet
                self.invalidate_runtime_candidates()
                self.runtime_images = ScreenImageSet(request)
                self.runtime_image_previews.clear()
                self.runtime_snapshot = report
                self.runtime_raw = request
                self.show_runtime()
                self.tabs.setCurrentWidget(self.screens_tab)
                self.screen_modes.setCurrentWidget(self.runtime_tab)
                self.state.setText(tr('qt_runtime_ready'))
                return
            if graph == 'runtime-source':
                self.accept_runtime_source(report, request)
                return
            if graph == 'runtime-source-preview':
                page = self.runtime_candidate_page
                if page is not None and page.matches(self.graph, self.runtime_raw) and request[2] is self.graph and request[5] is self.runtime_raw:
                    self.accept_source(report, request[4], runtime=True)
                return
            if graph == 'source':
                self.accept_source(report, request)
                return
            if graph == 'catalog-list':
                path, _, name, offset = request
                self.catalog_items.clear()
                self.catalog_query = (path, name)
                self.catalog_next_offset = report['next_offset']
                for item in report['items']:
                    label = item['name'] + ' · ' + item['created_at'] + ' · ' + item['snapshot'][:12]
                    self.catalog_items.addItem(label, (path, item['name'], item['snapshot']))
                self.state.setText(tr('qt_catalog_count').format(count=len(report['items']), offset=offset))
                return
            if graph == 'catalog-save':
                self.clear_catalog_list()
                self.state.setText(tr('qt_catalog_saved') + ': ' + report['snapshot'][:12])
                return
            if request[1] == 'screens':
                self.accept_screens(graph, report)
                return
            if request[1] == 'git':
                self.accept_git(graph, report, request)
                return
            self.show_report(report)
            self.graph = graph
            self.invalidate_runtime_candidates()
            self.runtime_selection()
            self.source_text.clear()
            self.source_header.setText(tr('qt_source_empty'))
            self.source_origin = None
            self.refresh_screen_choices()
            self.invalidate_screens(tr('qt_screens_refresh'))
            self.last_request = request
            self.tabs.setCurrentWidget(self.architecture_tab)
            # The displayed map may be from an earlier request than the current form.
            name = (request[2] if request[1] == 'catalog' else
                    Path(request[0]).name if request[1] != 'demo' else tr('qt_demo'))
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
                self.git_view.stop()
                self.screens_view.stop()
                event.accept()

    window = Window()
    window.show()
    if _on_ready is not None:
        QTimer.singleShot(0, lambda: _on_ready(window))
    return app.exec()
