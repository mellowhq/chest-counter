"""宝箱カウンター：画面（PySide6）"""
import datetime
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QFontMetricsF, QIcon, QPainter, QPainterPath, QPalette, QPen,
                           QTransform)
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFileDialog, QFrame, QHBoxLayout, QInputDialog, QLabel,
                               QLineEdit, QMessageBox, QProgressBar, QPushButton, QScrollArea, QSlider, QSpinBox,
                               QStackedWidget, QVBoxLayout, QWidget)

import core
import i18n
import notes
import sim
import startup
import updater
from i18n import t
from version import VERSION

ACCENT, ON_ACCENT = "#e8b23a", "#1d1c1a"
THEMES = {
    "light": {"ink": "#1d1c1a", "paper": "#f6f5f2", "line": "#dedbd4", "surface": "#ffffff", "border": "#c9c5bc",
              "hover": "#efede8", "sub": "#5f5b53", "groove": "#d3cfc6", "off": "#8f8b83", "frame": "#b9b5ac"},
    "dark": {"ink": "#eceae5", "paper": "#1c1b19", "line": "#34322e", "surface": "#272623", "border": "#4a473f",
             "hover": "#33312d", "sub": "#a8a399", "groove": "#46433d", "off": "#625e55", "frame": "#4a473f"},
}
C = dict(THEMES["light"])  # いま使っている色


def style_sheet():
    return """
QWidget {{ color: {ink}; font-family: "Yu Gothic UI", "Meiryo"; font-size: 13px; }}
QScrollArea, QWidget#view, QWidget#body, QWidget#column {{ background: transparent; border: 0; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {border}; border-radius: 2px; min-height: 30px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QLabel#sub {{ color: {sub}; font-size: 12px; }}
QLabel#head {{ font-weight: bold; }}
QFrame#rule {{ background: {line}; max-height: 1px; min-height: 1px; border: 0; }}
QPushButton {{ background: {surface}; border: 1px solid {border}; border-radius: 6px; padding: 8px 14px; }}
QPushButton:hover {{ background: {hover}; }}
QPushButton:disabled {{ color: {sub}; background: transparent; }}
QPushButton#tab {{ background: transparent; border: 0; border-bottom: 3px solid transparent; border-radius: 0; padding: 8px 4px; color: {sub}; font-size: 14px; }}
QPushButton#tab:checked {{ color: {ink}; border-bottom-color: {accent}; font-weight: bold; }}
QPushButton#seg:checked, QPushButton#dark {{ background: {ink}; color: {paper}; border-color: {ink}; }}
QSlider::groove:horizontal {{ height: 4px; background: {groove}; border-radius: 2px; }}
QSlider::handle:horizontal {{ width: 14px; margin: -6px 0; background: {ink}; border-radius: 7px; }}
QLineEdit, QSpinBox {{ background: {surface}; border: 1px solid {border}; border-radius: 6px; padding: 8px; }}
QDialog, QMessageBox, QInputDialog {{ background: {paper}; }}
QProgressBar {{ background: {groove}; border: 0; border-radius: 2px; }}
QProgressBar::chunk {{ background: {accent}; border-radius: 2px; }}
""".format(accent=ACCENT, on_accent=ON_ACCENT, **C)


def apply_theme(name):
    C.clear()
    C.update(THEMES.get(name, THEMES["light"]))
    app = QApplication.instance()
    palette = QPalette()
    roles = QPalette.ColorRole
    for role, key in ((roles.Window, "paper"), (roles.WindowText, "ink"), (roles.Base, "surface"), (roles.Text, "ink"),
                      (roles.Button, "surface"), (roles.ButtonText, "ink")):
        palette.setColor(role, QColor(C[key]))
    app.setPalette(palette)
    app.setStyleSheet(style_sheet())


def ask(parent, title, text):
    box = QMessageBox(QMessageBox.Icon.Question, title, text, parent=parent)
    yes = box.addButton(t("はい"), QMessageBox.ButtonRole.YesRole)
    box.addButton(t("いいえ"), QMessageBox.ButtonRole.NoRole)
    box.exec()
    return box.clickedButton() is yes


FONTS = {"num": "Impact", "jp": "Yu Gothic UI"}


def load_fonts():
    for key, name in (("num", "Anton-Regular.ttf"), ("jp", "DelaGothicOne-Regular.ttf")):
        path = core.APP_DIR / "fonts" / name
        if path.is_file():
            families = QFontDatabase.applicationFontFamilies(QFontDatabase.addApplicationFont(str(path)))
            if families:
                FONTS[key] = families[0]


def font(key, size):
    f = QFont(FONTS[key])
    f.setPixelSize(size)
    if key == "jp" and FONTS[key] == "Yu Gothic UI":
        f.setWeight(QFont.Weight.Black)
    return f


class Light(QPushButton):
    """左上の丸ボタン。3つのどれかに乗せると記号が出る"""

    def __init__(self, color, mark, name, action):
        super().__init__()
        self.color, self.mark, self.show_mark = color, mark, False
        self.setFixedSize(14, 14)
        self.setToolTip(name)
        self.setAccessibleName(name)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.clicked.connect(action)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self.color))
        p.drawEllipse(QRectF(0.5, 0.5, 13, 13))
        if self.show_mark:
            p.setPen(QPen(QColor(0, 0, 0, 170), 1.4))
            if self.mark == "x":
                p.drawLine(4, 4, 10, 10)
                p.drawLine(10, 4, 4, 10)
            else:
                p.drawLine(4, 7, 10, 7)
                if self.mark == "+":
                    p.drawLine(7, 4, 7, 10)


class Toggle(QPushButton):
    """行のどこを押しても切り替わる、オン・オフのスイッチ"""

    def __init__(self, text, on):
        super().__init__()
        self.text_label = text
        self.setCheckable(True)
        self.setChecked(on)
        self.setFixedHeight(48)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAccessibleName(text)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        on = self.isChecked()
        focus = self.hasFocus()
        if not self.isEnabled():
            p.setOpacity(0.45)
        p.setPen(QPen(QColor(C["ink" if focus else "border"]), 2 if focus else 1))
        p.setBrush(QColor(C["hover" if self.underMouse() and self.isEnabled() else "surface"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 6, 6)

        f = QFont(self.font())
        f.setPixelSize(14)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(C["ink"]))
        area = QRectF(self.rect()).adjusted(14, 0, -118, 0)
        p.drawText(area, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text_label)

        right = self.width() - 14
        track = QRectF(right - 50, (self.height() - 26) / 2, 50, 26)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(ACCENT if on else C["off"]))
        p.drawRoundedRect(track, 13, 13)
        p.setBrush(QColor(ON_ACCENT if on else "#ffffff"))
        p.drawEllipse(QRectF(track.right() - 23 if on else track.left() + 3, track.top() + 3, 20, 20))

        p.setPen(QColor(C["ink" if on else "sub"]))
        state = QRectF(track.left() - 50, 0, 40, self.height())
        p.drawText(state, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, t("オン") if on else t("オフ"))


class TitleBar(QWidget):
    def __init__(self, window):
        super().__init__()
        self.setFixedHeight(46)
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 0, 16, 0)
        row.setSpacing(8)
        self.lights = [Light("#ff5f57", "x", t("閉じる"), window.close),
                       Light("#febc2e", "-", t("最小化"), window.showMinimized),
                       Light("#28c840", "+", t("最大化"), window.toggle_max)]
        for light in self.lights:
            row.addWidget(light)
        row.addStretch()
        title = QLabel(t("宝箱カウンター"), objectName="head")
        title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        row.addWidget(title)
        row.addStretch()
        row.addSpacing(58)  # 丸ボタンの幅ぶん。題名を中央に寄せる
        self.setMouseTracking(True)

    def mouseMoveEvent(self, e):
        self.hover(e.position().x() < 80)

    def leaveEvent(self, _):
        self.hover(False)

    def enterEvent(self, e):
        self.hover(e.position().x() < 80)

    def hover(self, on):
        for light in self.lights:
            light.show_mark = on
            light.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and not self.window().isMaximized():
            self.window().windowHandle().startSystemMove()


class Overlay(QWidget):
    """ゲーム画面に重ねる小窓"""

    def __init__(self, store):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.store, self.offset, self.items = store, None, []
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("宝箱カウンター 小窓")
        self.move(store.data["x"], store.data["y"])
        self.apply_lock()
        self.refresh()
        # 画面の構成が変わって外に出ていたら、左上に戻す
        if not any(screen.geometry().intersects(self.frameGeometry()) for screen in QApplication.screens()):
            self.move(40, 40)

    def apply_lock(self):
        """固定中は、マウスに一切反応せず、クリックが下のゲームに届く"""
        locked, shown = self.store.data["locked"], self.isVisible()
        self.offset = None
        self.setWindowFlag(Qt.WindowType.WindowTransparentForInput, locked)
        self.setCursor(Qt.CursorShape.ArrowCursor if locked else Qt.CursorShape.SizeAllCursor)
        if shown:  # 設定を変えると一度隠れるので、出し直す
            self.show()

    def place(self):
        """四隅に寄せる指定があれば、今いる画面のその位置へ。数字の桁が増えてもはみ出ない"""
        corner = self.store.data["corner"]
        if not corner:
            return
        area = (self.screen() or QApplication.primaryScreen()).availableGeometry()
        margin = 20
        x = area.left() + margin if corner[1] == "l" else area.left() + area.width() - self.width() - margin
        y = area.top() + margin if corner[0] == "t" else area.top() + area.height() - self.height() - margin
        self.move(x, y)
        self.store.data.update(x=x, y=y)

    def refresh(self):
        s = self.store.data["size"] / 32
        style = self.store.data["style"]
        number = str(self.store.shown())
        num = font("num", round((68 if style == "text" else 46) * s))
        label = font("jp", round({"plate": 17, "text": 22, "split": 12, "goal": 15}[style] * s))
        nm, lm = QFontMetricsF(num), QFontMetricsF(label)
        pad, gap = 20 * s, 14 * s
        self.bar = None
        if style == "goal":
            goal, filled, note, percent = self.store.goal_progress()
            big, word_font, small = font("num", round(40 * s)), font("jp", round(15 * s)), font("jp", round(12 * s))
            of_font = font("num", round(22 * s))
            bm, wm, sm = QFontMetricsF(big), QFontMetricsF(word_font), QFontMetricsF(small)
            word, of = t("宝箱"), f"/ {goal}" if goal else ""
            head = wm.horizontalAdvance(word) + gap + bm.horizontalAdvance(number)
            if of:
                head += gap * 0.6 + QFontMetricsF(of_font).horizontalAdvance(of)
            foot = sm.horizontalAdvance(note) + gap + sm.horizontalAdvance(percent)
            inner = max(head, foot, 220 * s)
            width = inner + pad * 2
            base = 3 * s + bm.ascent()
            bar_top = bm.height() + 6 * s
            foot_base = bar_top + 16 * s + sm.ascent()
            height = bar_top + 20 * s + sm.height()
            x = pad + wm.horizontalAdvance(word) + gap
            self.items = [(word, word_font, "#ffffff", pad, base), (number, big, "#ffffff", x, base),
                          (note, small, "#ffffff", pad, foot_base),
                          (percent, small, "#ffd75e", pad + inner - sm.horizontalAdvance(percent), foot_base)]
            if of:
                self.items.append((of, of_font, "#cfcfcf", x + bm.horizontalAdvance(number) + gap * 0.6, base))
            self.bar = (QRectF(pad, bar_top, inner, 10 * s), filled / 100)
        elif style == "split":
            sub = t("自分 {a} ／ 味方 {b}", a=self.store.value("self"), b=self.store.value("team"))
            width = max(nm.horizontalAdvance(number), lm.horizontalAdvance(sub)) + pad * 2
            height = nm.height() + lm.height() + 16 * s
            self.items = [(number, num, "#ffd75e", pad, 4 * s + nm.ascent()),
                          (sub, label, "#ffffff", pad, 8 * s + nm.height() + lm.ascent())]
        else:
            word = t("宝箱")
            width = lm.horizontalAdvance(word) + gap + nm.horizontalAdvance(number) + pad * 2
            height = nm.height() + 10 * s
            base = 3 * s + nm.ascent()
            self.items = [(word, label, "#ffffff", pad, height / 2 + (lm.ascent() - lm.descent()) / 2),
                          (number, num, "#ffffff", pad + lm.horizontalAdvance(word) + gap, base)]
        self.scale = s
        self.setFixedSize(int(width + 8 * s), int(height + 6 * s))
        self.place()
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        style, s = self.store.data["style"], self.scale
        if style == "text":
            p.fillRect(self.rect(), QColor(0, 0, 0, 1))  # 掴んで動かせるように、ほぼ透明な下地
        else:
            p.fillRect(self.rect(), QColor("#171717"))
            if style == "plate":
                p.fillRect(QRectF(0, 0, 5 * s, self.height()), QColor(ACCENT))
        if self.bar:
            track, filled = self.bar
            p.fillRect(track, QColor("#3a3a3a"))
            p.fillRect(QRectF(track.x(), track.y(), track.width() * filled, track.height()), QColor(ACCENT))
        for text, f, color, x, y in self.items:
            path = QPainterPath()
            path.addText(0, 0, f, text)
            path = QTransform().translate(x, y).shear(-0.12, 0).map(path)
            outline = QPen(QColor("#111111"), max(3.0, 4 * s))
            outline.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.strokePath(path.translated(0, 3 * s), outline)
            p.strokePath(path, outline)
            p.fillPath(path, QColor(color))

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and not self.store.data["locked"]:
            self.offset = e.globalPosition().toPoint() - self.pos()
            self.moved = False

    def mouseMoveEvent(self, e):
        if self.offset is not None:
            self.move(e.globalPosition().toPoint() - self.offset)
            self.moved = True

    def mouseReleaseEvent(self, _):
        if self.offset is None:
            return
        self.offset = None
        if self.moved:
            self.store.data.update(x=self.x(), y=self.y(), corner=None)
            self.store.save()


class PulseDot(QWidget):
    """試合中の目印。緑の点から輪がふわっと広がる"""

    def __init__(self):
        super().__init__()
        self.setFixedSize(22, 22)
        self.phase = 0.0
        self.timer = QTimer(self, timeout=self.step)

    def step(self):
        self.phase = (self.phase + 0.022) % 1.0
        self.update()

    def showEvent(self, _):
        self.timer.start(33)

    def hideEvent(self, _):
        self.timer.stop()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        center = QRectF(self.rect()).center()
        ring = QColor("#28c840")
        ring.setAlphaF(0.55 * (1 - self.phase))
        p.setBrush(ring)
        radius = 5 + 6 * self.phase
        p.drawEllipse(center, radius, radius)
        p.setBrush(QColor("#28c840"))
        p.drawEllipse(center, 5, 5)


class UpdateScreen(QWidget):
    """更新中に画面を覆う。下のボタンは押せない（題名の行は残すので、最小化と閉じるは使える）"""

    def __init__(self, window):
        super().__init__(window)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.WaitCursor)
        column = QVBoxLayout(self)
        column.setContentsMargins(48, 24, 48, 24)
        column.setSpacing(12)
        self.title = QLabel(objectName="head")
        self.note = QLabel(objectName="sub")
        self.note.setWordWrap(True)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(10)
        column.addStretch()
        column.addWidget(self.title)
        column.addWidget(self.bar)
        column.addWidget(self.note)
        column.addStretch()
        self.hide()

    def downloading(self, version):
        self.title.setText(t("{new} に更新中", new=version))
        self.progress(None)

    def progress(self, percent):
        self.bar.setRange(0, 0 if percent is None else 100)  # 割合が分かるまでは、動き続ける表示
        if percent is not None:
            self.bar.setValue(percent)
        self.note.setText(t("ダウンロード中… {p}%", p=percent) if percent is not None else t("ダウンロード中…"))

    def installing(self):
        self.bar.setRange(0, 0)
        self.note.setText(t("インストーラーを起動するよ。いったん閉じて、終わると自動で開き直す。"))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(C["paper"]))
        radius = 0 if self.window().isMaximized() else 11
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0, -radius, 0, 0), radius, radius)


class NewsScreen(QWidget):
    """更新したあと最初に出す、追加・変更した内容のお知らせ。閉じるまで下の画面は押せない"""

    def __init__(self, window, items, done):
        super().__init__(window)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea(widgetResizable=True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.viewport().setObjectName("view")
        body = QWidget(objectName="body")
        column = QVBoxLayout(body)
        column.setContentsMargins(36, 26, 36, 12)
        column.setSpacing(6)
        column.addWidget(QLabel(t("お知らせ"), objectName="sub"))
        for number, (version, groups) in enumerate(items):
            if number:
                column.addSpacing(10)
                column.addWidget(QFrame(objectName="rule"))
            title = QLabel(t("{v} に更新した", v=version))
            title.setStyleSheet("font-size: 20px; font-weight: bold")
            column.addWidget(title)
            for kind in ("追加", "変更"):
                if not groups.get(kind):
                    continue
                column.addSpacing(8)
                column.addWidget(QLabel(t(kind), objectName="head"))
                for line in groups[kind]:
                    item = QLabel(f"・{t(line)}")
                    item.setWordWrap(True)
                    column.addWidget(item)
        column.addStretch()
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)
        bottom = QHBoxLayout()
        bottom.setContentsMargins(36, 10, 36, 22)
        bottom.addStretch()
        ok = QPushButton(t("OK"), objectName="dark")
        ok.setCursor(Qt.CursorShape.PointingHandCursor)
        ok.setMinimumWidth(120)
        ok.clicked.connect(done)
        bottom.addWidget(ok)
        outer.addLayout(bottom)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(C["paper"]))
        radius = 0 if self.window().isMaximized() else 11
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0, -radius, 0, 0), radius, radius)


class Main(QWidget):
    def __init__(self, store):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.store = store
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.status_message = ("試合が終わるのを待ってる", {})
        self.playing = False
        self.update_message = None
        self.replay_events = queue.Queue()
        self.update_events = queue.Queue()
        self.updating = False
        self.watcher = core.Watcher(store, core.DEMOS_DIR, self.replay_events)
        self.overlay = Overlay(store)
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(1, 1, 1, 12)
        self.content = None
        self.build()
        self.update_screen = UpdateScreen(self)
        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(520, min(660, screen.height() - 40))
        if store.data["overlay"]:
            self.overlay.show()
        self.news = None
        self.show_news()
        self.refresh()
        self.watcher.start()
        self.timer = QTimer(self, timeout=self.poll)
        self.timer.start(50)
        self.check_update(manual=False)
        self.top_timer = QTimer(self, timeout=lambda: self.overlay.isVisible() and self.overlay.raise_())
        self.top_timer.start(2000)

    def build(self):
        """画面の中身を作る。言語やテーマを変えたときは作り直す"""
        self.setWindowTitle(t("宝箱カウンター"))
        self.content = QWidget(objectName="view")
        self.outer.addWidget(self.content)
        outer = QVBoxLayout(self.content)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(TitleBar(self))
        tabs = QHBoxLayout()
        tabs.setContentsMargins(28, 6, 28, 0)
        tabs.setSpacing(20)
        self.pages = QStackedWidget()
        self.pages.setObjectName("view")
        self.tabs = QButtonGroup(self.content)
        # 番号はページを作る順（抽選は後から足したので2）。並びは画面の左から
        for index, text in ((0, "カウンター"), (2, "抽選"), (1, "設定")):
            tab = QPushButton(t(text), objectName="tab")
            tab.setCheckable(True)
            tab.setChecked(index == 0)
            tab.setCursor(Qt.CursorShape.PointingHandCursor)
            tab.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            tab.clicked.connect(lambda _=False, i=index: self.show_page(i))
            self.tabs.addButton(tab, index)
            tabs.addWidget(tab)
        tabs.addStretch()
        outer.addLayout(tabs)
        outer.addWidget(QFrame(objectName="rule"))
        outer.addWidget(self.pages)

        def page():
            scroll = QScrollArea(widgetResizable=True)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            scroll.viewport().setObjectName("view")
            body = QWidget(objectName="body")
            holder = QHBoxLayout(body)
            holder.setContentsMargins(0, 0, 0, 0)
            column = QWidget(objectName="column")
            column.setMaximumWidth(620)
            holder.addWidget(column)
            layout = QVBoxLayout(column)
            layout.setContentsMargins(28, 12, 28, 8)
            layout.setSpacing(8)
            scroll.setWidget(body)
            self.pages.addWidget(scroll)
            return layout

        col = page()

        def row(*widgets):
            line = QHBoxLayout()
            for w in widgets:
                if w is None:
                    line.addStretch()
                else:
                    line.addWidget(w)
            col.addLayout(line)

        def button(text, action, name=""):
            b = QPushButton(t(text), objectName=name)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            b.clicked.connect(lambda _=False: action())
            return b

        def section(title=None):
            col.addSpacing(4)
            col.addWidget(QFrame(objectName="rule"))
            if title:
                col.addWidget(QLabel(t(title), objectName="head"))

        top = QHBoxLayout()
        left = QVBoxLayout()
        left.setSpacing(0)
        left.addWidget(QLabel(t("累計"), objectName="sub"))
        self.total = QLabel()
        self.total.setFont(font("num", 72))
        self.total.setStyleSheet(f"font-family: '{FONTS['num']}'; font-size: 72px")
        left.addWidget(self.total)
        self.detail = QLabel(objectName="sub")
        left.addWidget(self.detail)
        top.addLayout(left)
        top.addStretch()
        col.addLayout(top)
        row(button("自分の数を直す", lambda: self.edit("self")), button("味方の数を直す", lambda: self.edit("team")), None)
        hint = QLabel(t("導入前の分などは、ここで合計を入力。直した数に、次の試合の分が足される。"), objectName="sub")
        hint.setWordWrap(True)
        col.addWidget(hint)

        section("リプレイ自動集計")
        self.status = QLabel(objectName="sub")
        self.status.setWordWrap(True)
        self.pulse = PulseDot()
        status_row = QHBoxLayout()
        status_row.addWidget(self.pulse)
        status_row.addWidget(self.status, 1)
        col.addLayout(status_row)
        self.import_button = button("", self.import_old)
        row(self.import_button, None)
        note = QLabel(t("一度数えた試合は、もう一度足されないよ。"), objectName="sub")
        note.setWordWrap(True)
        col.addWidget(note)
        self.failures = QLabel(objectName="sub")
        self.failures.setWordWrap(True)
        col.addWidget(self.failures)
        self.log_button = button("失敗の記録を開く", self.open_log)
        row(self.log_button, None)
        section("試合ごとの記録")
        self.history = QLabel()
        self.history.setWordWrap(True)
        self.history.setTextFormat(Qt.TextFormat.RichText)
        col.addWidget(self.history)
        col.addStretch()

        col = page()
        col.addWidget(QLabel(t("数え方"), objectName="head"))
        for key, text in (("include_team", "味方の分を累計に含める"), ("include_broken", "壊した宝箱も数える（リプレイ集計分）")):
            box = Toggle(t(text), self.store.data[key])
            box.toggled.connect(lambda on, k=key: self.setting(k, on))
            col.addWidget(box)

        section("オーバーレイ")
        shown = Toggle(t("小窓を表示する"), self.store.data["overlay"])
        shown.toggled.connect(self.set_overlay)
        col.addWidget(shown)
        note = QLabel(t("オフにすると、ゲーム画面の小窓を完全に隠す。集計とOBS用の表示はそのまま動く。"), objectName="sub")
        note.setWordWrap(True)
        col.addWidget(note)
        group = QButtonGroup(self.content)
        segments = []
        for style, text in (("plate", "プレート"), ("text", "文字だけ"), ("split", "内訳"), ("goal", "目標バー")):
            b = button(text, lambda s=style: self.set_style(s), "seg")
            b.setCheckable(True)
            b.setChecked(self.store.data["style"] == style)
            group.addButton(b)
            segments.append(b)
        row(*segments, None)
        self.goal_label = QLabel()
        row(self.goal_label, None, button("目標を入力", self.edit_goal))
        self.show_goal()
        slider = QSlider(Qt.Orientation.Horizontal, minimum=18, maximum=72, value=self.store.data["size"])
        slider.valueChanged.connect(lambda v: self.setting("size", v))
        row(QLabel(t("大きさ")), slider)
        lock = Toggle(t("位置を固定する"), self.store.data["locked"])
        lock.toggled.connect(self.set_lock)
        col.addWidget(lock)
        note = QLabel(t("固定中はマウスに反応せず、クリックはゲームに届く。掴んで動かすときはオフ。"), objectName="sub")
        note.setWordWrap(True)
        col.addWidget(note)
        corners = [button(text, lambda c=corner: self.set_corner(c))
                   for corner, text in (("tl", "左上"), ("tr", "右上"), ("bl", "左下"), ("br", "右下"))]
        row(QLabel(t("四隅に寄せる")), None, *corners)

        section("OBSのブラウザソースに貼るURL")
        url = QLineEdit(f"http://127.0.0.1:{core.PORT}/", readOnly=True)
        row(url, button("コピー", lambda: QApplication.clipboard().setText(url.text()), "dark"))
        section("表示と起動")
        for label, key, choices, current in (
                ("テーマ", "theme", (("light", t("ライト")), ("dark", t("ダーク"))), self.store.data["theme"]),
                ("言語", "lang", (("ja", "日本語"), ("en", "English")), i18n.LANG)):
            group = QButtonGroup(self.content)
            line = [QLabel(t(label)), None]
            for value, text in choices:
                b = button(text, lambda k=key, v=value: self.change_look(k, v), "seg")
                b.setCheckable(True)
                b.setChecked(value == current)
                group.addButton(b)
                line.append(b)
            row(*line)
        self.startup_toggle = Toggle(t("PC起動時に自動で起動する"), startup.enabled())
        self.startup_toggle.setEnabled(startup.available())
        self.startup_toggle.toggled.connect(self.set_startup)
        col.addWidget(self.startup_toggle)
        if not startup.available():
            col.addWidget(QLabel(t("インストールした版でだけ使える。"), objectName="sub"))

        section("記録のバックアップ")
        about = QLabel(t("数と試合の記録、見た目の設定をファイルに保存する。PCを替えるときや、念のために。"), objectName="sub")
        about.setWordWrap(True)
        col.addWidget(about)
        row(button("ファイルに保存", self.save_backup), button("ファイルから戻す", self.load_backup), None)
        self.backup_status = QLabel(objectName="sub")
        self.backup_status.setWordWrap(True)
        self.backup_status.hide()
        col.addWidget(self.backup_status)

        section("アプリの更新")
        self.update_status = QLabel(objectName="sub")
        self.update_status.setWordWrap(True)
        self.update_button = button("更新を確認", lambda: self.check_update(manual=True))
        update_row = QHBoxLayout()
        update_row.addWidget(self.update_status, 1)
        update_row.addWidget(self.update_button)
        col.addLayout(update_row)
        self.update_button.setEnabled(not self.updating)
        col.addWidget(QLabel(t("非公式ツール。Epic Games とは関係ありません。"), objectName="sub"))
        col.addStretch()

        col = page()
        col.addWidget(QLabel(t("パイレーツショップの抽選"), objectName="head"))
        intro = QLabel(t("宝箱を開けるペースと時間から、パイレーツショップアクセスが当たる確率を試算する。"), objectName="sub")
        intro.setWordWrap(True)
        col.addWidget(intro)
        col.addSpacing(6)
        col.addWidget(QLabel(t("この条件で1回以上当たる確率"), objectName="sub"))
        self.odds = QLabel()
        self.odds.setStyleSheet(f"font-family: '{FONTS['num']}'; font-size: 52px")
        col.addWidget(self.odds)
        self.odds_note = QLabel(objectName="sub")
        self.odds_note.setWordWrap(True)
        col.addWidget(self.odds_note)

        section()
        self.sim_inputs = {}
        for key, label, top in (("pace", "1時間に開ける宝箱の数", 10000), ("minutes", "探索する時間（分）", 100000)):
            box = QSpinBox()
            box.setRange(1, top)
            box.setValue(self.store.data[key])
            box.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
            box.setAlignment(Qt.AlignmentFlag.AlignRight)
            box.setFixedWidth(110)
            box.setAccessibleName(t(label))
            box.valueChanged.connect(lambda value, k=key: self.set_sim(k, value))
            self.sim_inputs[key] = box
            row(QLabel(t(label)), None, box)
        group = QButtonGroup(self.content)
        choices = []
        for boost in sim.BOOSTS:
            b = button("通常" if boost == 1 else t("{n}倍", n=f"{boost:g}"), lambda v=boost: self.set_sim("boost", v), "seg")
            b.setCheckable(True)
            b.setChecked(boost == self.store.data["boost"])
            group.addButton(b)
            choices.append(b)
        row(QLabel(t("確率の倍率")), None, *choices)
        hint = QLabel(t("倍率はトレジャー・アワー中のもの。回によって違うので、ゲーム内や公式の告知を確認。"), objectName="sub")
        hint.setWordWrap(True)
        col.addWidget(hint)

        section("引いてみる")
        row(button("当たるまで引く", self.draw_until, "dark"), button("この時間で試す", self.draw_once), None)
        self.draw_result = QLabel(t("まだ引いていない。"))
        self.draw_result.setWordWrap(True)
        col.addWidget(self.draw_result)

        section("当たる確率ごとの目安")
        self.targets = QLabel()
        self.targets.setTextFormat(Qt.TextFormat.RichText)
        col.addWidget(self.targets)
        source = QLabel(t("通常は宝箱1個につき13万7,500分の1（2026年11月公表）。毎回独立した抽選なので、この数を開ければ必ず当たるわけではない。"), objectName="sub")
        source.setWordWrap(True)
        col.addWidget(source)
        col.addStretch()
        self.show_odds()
        self.show_status()
        self.show_update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        radius = 0 if self.isMaximized() else 12
        p.setPen(QPen(QColor(C["frame"]), 1))
        p.setBrush(QColor(C["paper"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
        p.setPen(QPen(QColor(C["line"]), 1))
        p.drawLine(1, 47, self.width() - 1, 47)

    def show_page(self, index):
        self.pages.setCurrentIndex(index)
        self.tabs.button(index).setChecked(True)

    def change_look(self, key, value):
        self.store.data[key] = value
        self.store.save()
        QTimer.singleShot(0, self.rebuild)  # 押したボタン自体を作り直すので、押し終わってから

    def rebuild(self):
        page = self.pages.currentIndex()
        self.show_page(page)  # キー入力待ちなら取りやめる
        i18n.use(self.store.data["lang"])
        apply_theme(self.store.data["theme"])
        old = self.content
        self.outer.removeWidget(old)
        old.hide()
        old.deleteLater()
        self.build()
        self.show_page(page)
        self.refresh()
        self.update()

    # 抽選の試算
    def set_sim(self, key, value):
        self.store.data[key] = value
        self.store.save()
        self.draw_result.setText(t("まだ引いていない。"))
        self.show_odds()

    def time_text(self, chests):
        hours, minutes = sim.duration(chests, self.store.data["pace"])
        return t("{h}時間{m}分", h=f"{hours:,}", m=minutes)

    def sim_chests(self):
        """入力した時間で開けられる宝箱の数"""
        return self.store.data["pace"] * self.store.data["minutes"] // 60

    def show_odds(self):
        boost, count, total = self.store.data["boost"], self.sim_chests(), self.store.shown()
        self.odds.setText(t(sim.percent(sim.chance(count, boost))))
        self.odds_note.setText(t("宝箱 {n}個。累計の{total}個を通常の確率で引いた場合は {p}。",
                                 n=f"{count:,}", total=f"{total:,}", p=t(sim.percent(sim.chance(total)))))
        rows = "".join(
            f'<tr><td style="padding:4px 22px 4px 0;font-weight:bold">{int(target * 100)}%</td>'
            f'<td align="right" style="padding:4px 22px 4px 0">{t("{n}個", n=f"{sim.needed(target, boost):,}")}</td>'
            f'<td align="right" style="padding:4px 0;color:{C["sub"]}">{self.time_text(sim.needed(target, boost))}</td></tr>'
            for target in (0.1, 0.5, 0.9))
        self.targets.setText(f'<table cellspacing="0" cellpadding="0">{rows}</table>')

    def draw_until(self):
        chests = sim.draw(self.store.data["boost"])
        self.draw_result.setText(t("{n}個目で当たり。探索時間は{time}。", n=f"{chests:,}", time=self.time_text(chests)))

    def draw_once(self):
        limit, chests = self.sim_chests(), sim.draw(self.store.data["boost"])
        if chests <= limit:
            text = t("当たり。{n}個目、{time}で出た。", n=f"{chests:,}", time=self.time_text(chests))
        else:
            text = t("はずれ。{n}個開けても出なかった。", n=f"{limit:,}")
        self.draw_result.setText(text)

    def set_overlay(self, on):
        self.store.data["overlay"] = on
        self.store.save()
        self.overlay.setVisible(on)
        if on:
            self.overlay.refresh()

    # 更新のお知らせ
    def show_news(self):
        seen = VERSION if self.store.fresh else self.store.data["seen_version"]
        items = notes.since(seen, VERSION)
        if not items:
            self.mark_news_seen()
            return
        self.news = NewsScreen(self, items, self.close_news)
        self.lock_page(True)
        self.place_update_screen()
        self.news.show()
        self.news.raise_()
        self.news.setFocus()

    def close_news(self):
        self.news.hide()
        self.news.deleteLater()
        self.news = None
        self.lock_page(self.update_screen.isVisible())
        self.mark_news_seen()

    def mark_news_seen(self):
        if self.store.data["seen_version"] != VERSION:
            self.store.data["seen_version"] = VERSION
            self.store.save()

    def set_lock(self, on):
        self.store.data["locked"] = on
        self.store.save()
        self.overlay.apply_lock()

    def set_corner(self, corner):
        self.store.data["corner"] = corner
        self.overlay.place()
        self.store.save()

    def set_startup(self, on):
        try:
            startup.set_enabled(on)
        except OSError as error:
            QMessageBox.warning(self, t("自動起動を変更できなかった"), str(error))
            self.startup_toggle.blockSignals(True)
            self.startup_toggle.setChecked(startup.enabled())
            self.startup_toggle.blockSignals(False)

    def set_status(self, key, **values):
        self.status_message = (key, values)
        self.show_status()

    def show_status(self):
        key, values = self.status_message
        self.pulse.setVisible(self.playing)
        if self.playing:
            self.status.setText(t("集計中（数は試合が終わると増える）"))
        elif key == "added":
            self.status.setText(t("反映した：自分 開けた{a}・壊した{b}、味方 開けた{c}・壊した{d}", **values))
        else:
            self.status.setText(t(key, **values))

    def set_update(self, key=None, **values):
        self.update_message = (key, values) if key else None
        self.show_update()

    def show_update(self):
        key, values = self.update_message or ("今のバージョン {v}", {"v": VERSION})
        self.update_status.setText(t(key, **values))

    def toggle_max(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def refresh(self):
        self.total.setText(str(self.store.shown()))
        self.detail.setText(t("自分 {a}　味方 {b}　今日（自分） {c}", a=self.store.value("self"), b=self.store.value("team"), c=self.store.today()))
        self.refresh_replays()
        self.refresh_history()
        self.show_odds()
        self.overlay.refresh()

    def replay_names(self, state):
        """その状態のリプレイのうち、フォルダにまだ残っているもの"""
        files = self.store.data["files"] or {}
        return [name for name, now in list(files.items()) if now == state and (core.DEMOS_DIR / name).is_file()]

    def refresh_history(self):
        matches = self.store.recent_matches(30)
        if not matches:
            self.history.setText(f'<span style="color:{C["sub"]}">{t("次の試合から、ここに増えた数が残る。")}</span>')
            return
        rows = []
        for m in matches:
            at = m["at"][5:16].replace("-", "/")
            detail = t("自分 開{a}・壊{b}　味方 開{c}・壊{d}", a=m["self_opened"], b=m["self_broken"],
                       c=m["team_opened"], d=m["team_broken"])
            if m.get("past"):
                detail += t("（過去分）")
            rows.append(f'<tr><td style="padding:5px 14px 5px 0;color:{C["sub"]}">{at}</td>'
                        f'<td align="right" style="padding:3px 16px 3px 0;font-size:17px;font-weight:bold">+{self.store.match_added(m)}</td>'
                        f'<td style="padding:5px 0;color:{C["sub"]}">{detail}</td></tr>')
        self.history.setText(f'<table cellspacing="0" cellpadding="0">{"".join(rows)}</table>')

    def save_backup(self):
        name = t("宝箱カウンター-バックアップ") + f"-{datetime.date.today():%Y%m%d}.json"
        path, _ = QFileDialog.getSaveFileName(self, t("ファイルに保存"), str(Path.home() / name), "JSON (*.json)")
        if not path:
            return
        try:
            self.store.export_backup(path)
        except OSError as error:
            QMessageBox.warning(self, t("保存できなかった"), str(error))
            return
        self.show_backup(t("保存した：{path}", path=path))

    def load_backup(self):
        path, _ = QFileDialog.getOpenFileName(self, t("ファイルから戻す"), str(Path.home()), "JSON (*.json)")
        if not path:
            return
        try:
            saved, data = self.store.read_backup(path)
        except ValueError:
            QMessageBox.warning(self, t("読み込めなかった"), t("宝箱カウンターのバックアップではないか、壊れている。"))
            return
        question = t("{saved} のバックアップに戻す？\n今の累計 {now} → {then}", saved=saved, now=self.store.shown(), then=self.store.shown_with(data))
        if not ask(self, t("ファイルから戻す"), question):
            return
        replays = [p.name for p in core.DEMOS_DIR.glob("*.replay") if core.replay_finished(p)]
        try:
            self.store.restore(data, replays)
        except OSError as error:
            QMessageBox.warning(self, t("読み込めなかった"), str(error))
            return
        self.watcher.failed.clear()
        self.rebuild()  # 言語やテーマも戻るので、画面を作り直す
        self.show_backup(t("戻した。直前の状態は before-restore.json に残してある。"))

    def show_backup(self, text):
        self.backup_status.setText(text)
        self.backup_status.show()

    def refresh_replays(self):
        queued = [n for n in self.replay_names("queued") if n not in self.watcher.failed]
        old = self.replay_names("old")
        if queued:
            self.import_button.setText(t("過去のリプレイを取り込み中（残り{n}件）", n=len(queued)))
        elif old:
            self.import_button.setText(t("残っている過去のリプレイも数える（{n}件）", n=len(old)))
        else:
            self.import_button.setText(t("数えていない過去のリプレイはない"))
        self.import_button.setEnabled(bool(old) and not queued)
        skipped, failed = len(self.replay_names("skip")), len(self.watcher.failed)
        lines = []
        if skipped:
            lines.append(t("対応していない形式で読めないリプレイを{n}件飛ばした。", n=skipped))
        if failed:
            lines.append(t("{n}件は読み取りに失敗した。次に起動したとき、もう一度試すよ。", n=failed))
        self.failures.setText("\n".join(lines))
        self.failures.setVisible(bool(lines))
        self.log_button.setVisible(bool(lines))

    def open_log(self):
        log = core.DATA_DIR / "error.log"
        if log.is_file() and hasattr(os, "startfile"):
            os.startfile(log)
        else:
            QMessageBox.information(self, t("失敗の記録"), t("記録の場所：\n{path}", path=log))

    def setting(self, key, value):
        self.store.data[key] = value
        self.store.save()
        self.refresh()

    def set_style(self, style):
        self.setting("style", style)
        if style == "goal" and not self.store.data["goal"]:
            self.edit_goal()

    def show_goal(self):
        goal = self.store.data["goal"]
        self.goal_label.setText(t("目標の数：{n}", n=goal) if goal else t("目標の数：未設定"))

    def edit_goal(self):
        box = QInputDialog(self)
        box.setInputMode(QInputDialog.InputMode.IntInput)
        box.setWindowTitle(t("目標を入力"))
        box.setLabelText(t("目標の数（0で未設定）"))
        box.setIntRange(0, 9999999)
        box.setIntValue(self.store.data["goal"] or (self.store.shown() // 100 + 1) * 100)
        box.setOkButtonText(t("決定"))
        box.setCancelButtonText(t("キャンセル"))
        if box.exec():
            self.setting("goal", box.intValue())
            self.show_goal()

    def edit(self, who):
        box = QInputDialog(self)
        box.setInputMode(QInputDialog.InputMode.IntInput)
        box.setWindowTitle(t("数を直す"))
        box.setLabelText(t("正しい数を入力"))
        box.setIntRange(0, 10_000_000)
        box.setIntValue(self.store.value(who))
        box.setOkButtonText(t("決定"))
        box.setCancelButtonText(t("キャンセル"))
        if box.exec():
            self.store.set_value(who, box.intValue())
            self.refresh()

    def import_old(self):
        files = self.store.data["files"] or {}
        old = self.replay_names("old")
        if not old:
            return
        question = t("{n}件を数えて今の数に足す？\n手で入力した数に含まれる試合があると二重になるので注意。", n=len(old))
        if ask(self, t("過去のリプレイ"), question):
            for name in old:
                files[name] = "queued"
            self.store.save()
            self.refresh()
            self.watcher.wake.set()

    def check_update(self, manual):
        if self.updating:
            return
        self.updating = True
        self.update_button.setEnabled(False)
        if manual:
            self.set_update("確認中…")
        threading.Thread(target=self.look_for_update, args=(manual,), daemon=True).start()

    def look_for_update(self, manual):
        try:
            found = updater.check()
            if found:
                self.update_events.put(("found", found))
            else:
                self.update_events.put(("none", "今のバージョン {v}（最新だよ）" if manual else None))
        except Exception:
            # ネットにつながらない時などは、起動時なら黙ってそのまま使えるようにする
            self.update_events.put(("none", "確認できなかった。ネットの接続を見てから、もう一度押してね。" if manual else None))

    def update_done(self, key=None, **values):
        self.updating = False
        self.update_button.setEnabled(True)
        self.set_update(key, **values)

    def show_update_screen(self, version):
        self.lock_page(True)
        self.update_screen.downloading(version)
        self.place_update_screen()
        self.update_screen.show()
        self.update_screen.raise_()
        self.update_screen.setFocus()

    def hide_update_screen(self):
        self.update_screen.hide()
        self.lock_page(self.news is not None)

    def lock_page(self, locked):
        """覆っている間は、キーボードでも下のボタンを押せないようにする"""
        for widget in (self.pages, *self.tabs.buttons()):
            widget.setEnabled(not locked)

    def place_update_screen(self):
        self.update_screen.setGeometry(1, 48, self.width() - 2, self.height() - 49)
        if getattr(self, "news", None):
            self.news.setGeometry(self.update_screen.geometry())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "update_screen"):
            self.place_update_screen()

    def run_installer(self, path):
        try:
            subprocess.Popen([str(path), "/SILENT"])
        except OSError as error:
            self.update_events.put(("failed", str(error)))
            return
        self.close()

    def get_update(self, found):
        try:
            report = lambda percent: self.update_events.put(("progress", percent))
            self.update_events.put(("ready", updater.download(found[1], found[2], report)))
        except Exception as error:
            self.update_events.put(("failed", str(error)))

    def handle_update(self):
        kind, value = self.update_events.get()
        if kind == "found":
            if ask(self, t("更新"), t("新しい版 {new} があるよ。今すぐ更新する？", new=value[0])):
                self.set_update("更新ファイルをダウンロード中…")
                self.show_update_screen(value[0])
                threading.Thread(target=self.get_update, args=(value,), daemon=True).start()
            else:
                self.update_done("新しい版 {new} があるよ（今のバージョン {v}）", new=value[0], v=VERSION)
        elif kind == "progress":
            self.update_screen.progress(value if value >= 0 else None)
        elif kind == "ready":
            self.update_screen.installing()
            QTimer.singleShot(1500, lambda: self.run_installer(value))  # 説明を読める間をおく
        elif kind == "none":
            self.update_done(value, **({"v": VERSION} if value else {}))
        else:
            self.hide_update_screen()
            self.update_done()
            QMessageBox.warning(self, t("更新できなかった"), value)

    def poll(self):
        while not self.update_events.empty():
            self.handle_update()
        while not self.replay_events.empty():
            event = self.replay_events.get()
            if event[0] == "playing":
                self.playing = event[1]
                self.show_status()
                continue
            if event[0] == "status":
                self.set_status(event[1], **(event[2] if len(event) > 2 else {}))
                self.refresh_replays()
                continue
            if event[0] == "unsupported":
                self.store.data["files"][event[1]] = "skip"
                self.store.save()
                self.watcher.busy.discard(event[1])
                self.set_status("対応していない形式のリプレイを1件飛ばした")
                self.refresh()
                continue
            if event[0] == "failed":
                self.set_status("読み取りに失敗した（下の記録を確認）")
                self.refresh()
                continue
            _, name, result, is_new = event
            try:
                ended = (core.DEMOS_DIR / name).stat().st_mtime  # 書き終わった時刻＝試合が終わった時刻
            except OSError:
                ended = None
            if self.store.apply_match(name, result, is_new, ended):
                self.set_status("added", a=result["selfOpened"], b=result["selfBroken"],
                                c=result["teamOpened"], d=result["teamBroken"])
            else:
                self.set_status("対象外のモードか、加算済みの試合だった")
            self.watcher.busy.discard(name)
            self.refresh()

    def closeEvent(self, e):
        self.store.save()
        self.overlay.close()
        QApplication.quit()
        e.accept()


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(QIcon(str(core.APP_DIR / "icon.ico")))
    load_fonts()
    store = core.Store(core.DATA_FILE)
    i18n.use(store.data["lang"])
    apply_theme(store.data["theme"])
    try:
        core.start_server(store, core.PORT)
    except OSError:
        QMessageBox.critical(None, t("起動できない"), t("もう起動してるか、他のソフトが同じ番号を使ってるみたい。\n古い版を閉じてから開き直してね。"))
        return
    window = Main(store)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
