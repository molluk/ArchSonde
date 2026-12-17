# SPDX-License-Identifier: GPL-3.0-only
"""Нативное полотно runtime: ограниченные карточки, без HTML, сети и записи."""
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QFontMetrics, QPainter, QPainterPath, QPalette, QPen, QPixmap
from PySide6.QtWidgets import QGraphicsRectItem, QGraphicsScene, QGraphicsView

from archsonde.ui.runtime_canvas_layout import CARD_W, CARD_H, RuntimeCanvasLayout


class ScreenCard(QGraphicsRectItem):
    def __init__(self, row, position, hidden, tr):
        super().__init__(0, 0, CARD_W, CARD_H)
        self.row, self.hidden, self.tr = row, hidden, tr
        self.key = row['id']
        self.selected = False
        self.preview_key = None
        self.preview = QPixmap()
        self.evidence = None
        self.setPos(*position)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)

    def refresh(self, image, preview, selected):
        cache = preview.cacheKey() if preview is not None else None
        if cache != self.preview_key:
            self.preview_key = cache
            self.preview = QPixmap.fromImage(preview) if preview is not None else QPixmap()
        self.selected = selected
        self.evidence = image.evidence if image is not None else None
        description = self.tr('qt_runtime_image_evidence_' + self.evidence) if self.evidence else self.tr('qt_runtime_image_empty')
        self.setToolTip(self.row['class_name'] + '\n' + self.key + '\n' + description)
        self.update()

    def paint(self, painter, option, widget=None):
        palette = option.palette
        role = QPalette.ColorRole
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QBrush(palette.color(role.Base)))
        painter.setPen(QPen(palette.color(role.Highlight if self.selected else role.Mid), 3 if self.selected else 1))
        painter.drawRoundedRect(self.rect().adjusted(2, 2, -2, -2), 9, 9)
        painter.setPen(palette.color(role.Text))
        font = painter.font()
        font.setBold(True)
        painter.setFont(font)
        metrics = QFontMetrics(font)
        title = self.row['class_name'].rsplit('.', 1)[-1]
        painter.drawText(QPointF(10, 22), metrics.elidedText(title, Qt.TextElideMode.ElideRight, CARD_W-20))
        font.setBold(False)
        painter.setFont(font)
        metrics = QFontMetrics(font)
        detail = self.row['kind'] + ' · ' + self.key + ' · ' + str(self.row['depth'])
        painter.drawText(QPointF(10, 40), metrics.elidedText(detail, Qt.TextElideMode.ElideRight, CARD_W-20))
        area = QRectF(10, 48, CARD_W-20, 108)
        painter.fillRect(area, palette.color(role.AlternateBase))
        if not self.preview.isNull():
            size = self.preview.size()
            size.scale(int(area.width()), int(area.height()), Qt.AspectRatioMode.KeepAspectRatio)
            target = QRectF(area.center().x()-size.width()/2, area.center().y()-size.height()/2, size.width(), size.height())
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawPixmap(target, self.preview, QRectF(self.preview.rect()))
        else:
            label = metrics.elidedText(self.tr('qt_runtime_canvas_no_image'), Qt.TextElideMode.ElideRight, CARD_W-24)
            painter.drawText(QPointF(area.center().x()-metrics.horizontalAdvance(label)/2, area.center().y()+5), label)
        status = self.tr('qt_runtime_canvas_unverified') if self.evidence else self.tr('qt_runtime_canvas_no_image')
        painter.drawText(QPointF(10, 171), metrics.elidedText(status, Qt.TextElideMode.ElideRight, CARD_W-20))
        if self.hidden:
            text = self.tr('qt_runtime_canvas_hidden').format(count=self.hidden)
            painter.drawText(QPointF(10, 187), metrics.elidedText(text, Qt.TextElideMode.ElideRight, CARD_W-20))


class RuntimeCanvas(QGraphicsView):
    picked = Signal(str)

    def __init__(self, tr, parent=None):
        super().__init__(parent)
        self.tr = tr
        self.setScene(QGraphicsScene(self))
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.snapshot = None
        self.layout_model = None
        self.root = None
        self.projection = None
        self.cards = {}
        self.selected = None
        self.press = None
        self.setAccessibleName(tr('qt_runtime_canvas'))

    def clear_runtime(self):
        self.cards.clear()
        self.scene().clear()
        self.scene().setSceneRect(QRectF())
        self.snapshot = self.layout_model = self.projection = self.selected = self.root = None
        self.press = None
        self.resetTransform()

    def sync(self, snapshot, root, expanded, selected, store, previews):
        if snapshot is None:
            self.clear_runtime()
            return 0
        fresh = snapshot is not self.snapshot
        branch_changed = fresh or root != self.root
        if fresh:
            self.clear_runtime()
            self.snapshot = snapshot
            self.layout_model = RuntimeCanvasLayout(snapshot)
        self.root = root
        projection = self.layout_model.project(root, expanded, selected)
        cards, edges = projection
        if projection != self.projection:
            center = self.mapToScene(self.viewport().rect().center())
            self.cards.clear()
            scene = self.scene()
            scene.clear()
            positions = {key: pos for key, pos, _ in cards}
            pen = QPen(self.palette().color(QPalette.ColorRole.Mid), 2)
            for parent, child in edges:
                x, y = positions[parent]
                cx, cy = positions[child]
                path = QPainterPath(QPointF(x+CARD_W/2, y+CARD_H))
                middle = (y+CARD_H+cy)/2
                path.cubicTo(QPointF(x+CARD_W/2, middle), QPointF(cx+CARD_W/2, middle), QPointF(cx+CARD_W/2, cy))
                scene.addPath(path, pen).setZValue(-1)
            for key, pos, hidden in cards:
                card = ScreenCard(self.layout_model.nodes[key], pos, hidden, self.tr)
                scene.addItem(card)
                self.cards[key] = card
            scene.setSceneRect(scene.itemsBoundingRect().adjusted(-32, -32, 32, 32) if cards else QRectF())
            self.projection = projection
            if not branch_changed:
                self.centerOn(center)
        self.refresh_images(store, previews, selected)
        if branch_changed:
            self.fit_cards()
            # Широкий лес на общем плане нечитаем: начать с разумного масштаба.
            if self.transform().m11() < .08:
                self.resetTransform()
                self.scale(.35, .35)
                if self.cards:
                    self.centerOn(self.cards.get(selected, next(iter(self.cards.values()))))
        if selected in self.cards and (selected != self.selected or branch_changed):
            self.ensureVisible(self.cards[selected], 24, 24)
        self.selected = selected
        return len(cards)

    def refresh_images(self, store, previews, selected):
        # Снятые вложения освобождаются даже на скрытом полотне.
        for key, card in self.cards.items():
            card.refresh(store.get(key) if store is not None else None, previews.get(key), key == selected)

    def fit_cards(self):
        if self.cards:
            self.fitInView(self.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
            if self.transform().m11() > 3.0:
                self.zoom_by(1.0)

    def zoom_by(self, factor):
        scale = self.transform().m11()
        if scale > 0:
            target = max(.0001, min(3.0, scale*factor))
            self.scale(target/scale, target/scale)

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if delta:
            self.zoom_by(1.2 ** (delta/120))
            event.accept()
        else:
            super().wheelEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.press = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        point = event.position().toPoint()
        item = self.itemAt(point) if self.press is not None and (point-self.press).manhattanLength() <= 5 else None
        key = item.key if isinstance(item, ScreenCard) else None
        self.press = None
        super().mouseReleaseEvent(event)
        if key is not None and event.button() == Qt.MouseButton.LeftButton:
            self.picked.emit(key)
