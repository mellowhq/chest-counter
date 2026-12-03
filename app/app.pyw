"""宝箱カウンター：画面（PySide6）"""
import queue
import subprocess
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontMetricsF, QIcon, QPainter, QPainterPath, QPen, QTransform
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFrame, QHBoxLayout, QInputDialog, QLabel,
                               QLineEdit, QMessageBox, QPushButton, QScrollArea, QSlider, QStackedWidget,
                               QVBoxLayout, QWidget)

import core
import updater
from version import VERSION

INK, PAPER, LINE, ACCENT = "#1d1c1a", "#f6f5f2", "#dedbd4", "#e8b23a"

STYLE = f"""
QWidget {{ color: {INK}; font-family: "Yu Gothic UI", "Meiryo"; font-size: 13px; }}
QScrollArea, QWidget#view, QWidget#body, QWidget#column {{ background: transparent; border: 0; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #c9c5bc; border-radius: 2px; min-height: 30px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QLabel#sub {{ color: #5f5b53; font-size: 12px; }}
QLabel#head {{ font-weight: bold; }}
QFrame#rule {{ background: {LINE}; max-height: 1px; min-height: 1px; border: 0; }}
QPushButton {{ background: #fff; border: 1px solid #c9c5bc; border-radius: 6px; padding: 8px 14px; }}
QPushButton:hover {{ background: #efede8; }}
QPushButton#plus {{ background: {ACCENT}; border: 0; font-size: 18px; font-weight: bold; }}
QPushButton#plus:hover {{ background: #f2c154; }}
QPushButton#minus {{ font-size: 18px; }}
QPushButton#tab {{ background: transparent; border: 0; border-bottom: 3px solid transparent; border-radius: 0; padding: 8px 4px; color: #5f5b53; font-size: 14px; }}
QPushButton#tab:checked {{ color: {INK}; border-bottom-color: {ACCENT}; font-weight: bold; }}
QPushButton#key {{ border-bottom: 3px solid #c9c5bc; }}
QPushButton#seg:checked, QPushButton#dark {{ background: {INK}; color: #fff; border-color: {INK}; }}
QSlider::groove:horizontal {{ height: 4px; background: #d3cfc6; border-radius: 2px; }}
QSlider::handle:horizontal {{ width: 14px; margin: -6px 0; background: {INK}; border-radius: 7px; }}
QLineEdit {{ background: #fff; border: 1px solid #c9c5bc; border-radius: 6px; padding: 8px; }}
QDialog, QMessageBox, QInputDialog {{ background: {PAPER}; }}
"""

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
        p.setPen(QPen(QColor(INK if focus else "#c9c5bc"), 2 if focus else 1))
        p.setBrush(QColor("#efede8" if self.underMouse() else "#ffffff"))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 6, 6)

        f = QFont(self.font())
        f.setPixelSize(14)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(INK))
        area = QRectF(self.rect()).adjusted(14, 0, -118, 0)
        p.drawText(area, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text_label)

        right = self.width() - 14
        track = QRectF(right - 50, (self.height() - 26) / 2, 50, 26)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(ACCENT if on else "#8f8b83"))
        p.drawRoundedRect(track, 13, 13)
        p.setBrush(QColor(INK if on else "#ffffff"))
        p.drawEllipse(QRectF(track.right() - 23 if on else track.left() + 3, track.top() + 3, 20, 20))

        p.setPen(QColor(INK if on else "#5f5b53"))
        state = QRectF(track.left() - 50, 0, 40, self.height())
        p.drawText(state, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, "オン" if on else "オフ")


class TitleBar(QWidget):
    def __init__(self, window):
        super().__init__()
        self.setFixedHeight(46)
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 0, 16, 0)
        row.setSpacing(8)
        self.lights = [Light("#ff5f57", "x", "閉じる", window.close),
                       Light("#febc2e", "-", "最小化", window.showMinimized),
                       Light("#28c840", "+", "最大化", window.toggle_max)]
        for light in self.lights:
            row.addWidget(light)
        row.addStretch()
        title = QLabel("宝箱カウンター", objectName="head")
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
        self.refresh()

    def refresh(self):
        s = self.store.data["size"] / 32
        style = self.store.data["style"]
        number = str(self.store.shown())
        num = font("num", round((68 if style == "text" else 46) * s))
        label = font("jp", round({"plate": 17, "text": 22, "split": 12}[style] * s))
        nm, lm = QFontMetricsF(num), QFontMetricsF(label)
        pad, gap = 20 * s, 14 * s
        if style == "split":
            sub = f"自分 {self.store.value('self')} ／ 味方 {self.store.value('team')}"
            width = max(nm.horizontalAdvance(number), lm.horizontalAdvance(sub)) + pad * 2
            height = nm.height() + lm.height() + 16 * s
            self.items = [(number, num, "#ffd75e", pad, 4 * s + nm.ascent()),
                          (sub, label, "#ffffff", pad, 8 * s + nm.height() + lm.ascent())]
        else:
            width = lm.horizontalAdvance("宝箱") + gap + nm.horizontalAdvance(number) + pad * 2
            height = nm.height() + 10 * s
            base = 3 * s + nm.ascent()
            self.items = [("宝箱", label, "#ffffff", pad, height / 2 + (lm.ascent() - lm.descent()) / 2),
                          (number, num, "#ffffff", pad + lm.horizontalAdvance("宝箱") + gap, base)]
        self.scale = s
        self.setFixedSize(int(width + 8 * s), int(height + 6 * s))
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
        self.offset = e.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, e):
        if self.offset is not None:
            self.move(e.globalPosition().toPoint() - self.offset)

    def mouseReleaseEvent(self, _):
        self.offset = None
        self.store.data.update(x=self.x(), y=self.y())
        self.store.save()


class Main(QWidget):
    def __init__(self, store):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.store = store
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("宝箱カウンター")
        self.events, self.replay_events = queue.Queue(), queue.Queue()
        self.update_events = queue.Queue()
        self.updating = False
        self.hotkeys = core.Hotkeys(self.events)
        self.watcher = core.Watcher(store, core.DEMOS_DIR, self.replay_events)
        self.capturing, self.key_buttons = None, {}
        self.overlay = Overlay(store)
        self.build()
        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(520, min(660, screen.height() - 40))
        self.overlay.show()
        self.apply_hotkeys()
        self.refresh()
        self.watcher.start()
        self.timer = QTimer(self, timeout=self.poll)
        self.timer.start(50)
        self.check_update(manual=False)
        self.top_timer = QTimer(self, timeout=self.overlay.raise_)
        self.top_timer.start(2000)

    def build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(1, 1, 1, 12)
        outer.setSpacing(0)
        outer.addWidget(TitleBar(self))
        tabs = QHBoxLayout()
        tabs.setContentsMargins(28, 6, 28, 0)
        tabs.setSpacing(20)
        self.pages = QStackedWidget()
        self.pages.setObjectName("view")
        self.tabs = QButtonGroup(self)
        for index, text in enumerate(("カウンター", "設定")):
            tab = QPushButton(text, objectName="tab")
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
            b = QPushButton(text, objectName=name)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            b.clicked.connect(lambda _=False: action())
            return b

        def section(title=None):
            col.addSpacing(4)
            col.addWidget(QFrame(objectName="rule"))
            if title:
                col.addWidget(QLabel(title, objectName="head"))

        top = QHBoxLayout()
        left = QVBoxLayout()
        left.setSpacing(0)
        left.addWidget(QLabel("累計", objectName="sub"))
        self.total = QLabel()
        self.total.setFont(font("num", 72))
        self.total.setStyleSheet(f"font-family: '{FONTS['num']}'; font-size: 72px")
        left.addWidget(self.total)
        self.detail = QLabel(objectName="sub")
        left.addWidget(self.detail)
        top.addLayout(left)
        top.addStretch()
        for text, action, name, width in (("−1", "self_minus", "minus", 58), ("＋1", "self_plus", "plus", 84)):
            b = button(text, lambda a=action: self.add(a), name)
            b.setFixedSize(width, 48)
            top.addWidget(b, alignment=Qt.AlignmentFlag.AlignBottom)
        col.addLayout(top)
        row(button("自分の数を直す", lambda: self.edit("self")), button("味方の数を直す", lambda: self.edit("team")), None)

        section("リプレイ自動集計")
        self.status = QLabel("試合が終わるのを待ってる", objectName="sub")
        self.status.setWordWrap(True)
        col.addWidget(self.status)
        row(button("残っている過去のリプレイも数える", self.import_old), None)
        col.addStretch()

        col = page()
        col.addWidget(QLabel("数え方", objectName="head"))
        for key, text in (("include_team", "味方の分を累計に含める"), ("include_broken", "壊した宝箱も数える（リプレイ集計分）")):
            box = Toggle(text, self.store.data[key])
            box.toggled.connect(lambda on, k=key: self.setting(k, on))
            col.addWidget(box)

        section("ショートカットキー")
        for action, text in core.ACTIONS:
            key = button("", lambda a=action: self.capture(a), "key")
            key.setFixedWidth(150)
            clear = button("解除", lambda a=action: self.set_key(a, None))
            self.key_buttons[action] = key
            row(QLabel(text), None, key, clear)

        section("オーバーレイ")
        group = QButtonGroup(self)
        segments = []
        for style, text in (("plate", "プレート"), ("text", "文字だけ"), ("split", "内訳")):
            b = button(text, lambda s=style: self.setting("style", s), "seg")
            b.setCheckable(True)
            b.setChecked(self.store.data["style"] == style)
            group.addButton(b)
            segments.append(b)
        row(*segments, None)
        slider = QSlider(Qt.Orientation.Horizontal, minimum=18, maximum=72, value=self.store.data["size"])
        slider.valueChanged.connect(lambda v: self.setting("size", v))
        row(QLabel("大きさ"), slider)

        section("OBSのブラウザソースに貼るURL")
        url = QLineEdit(f"http://127.0.0.1:{core.PORT}/", readOnly=True)
        row(url, button("コピー", lambda: QApplication.clipboard().setText(url.text()), "dark"))
        section("アプリの更新")
        self.update_status = QLabel(f"今のバージョン {VERSION}", objectName="sub")
        self.update_status.setWordWrap(True)
        self.update_button = button("更新を確認", lambda: self.check_update(manual=True))
        update_row = QHBoxLayout()
        update_row.addWidget(self.update_status, 1)
        update_row.addWidget(self.update_button)
        col.addLayout(update_row)
        col.addWidget(QLabel("非公式ツール。Epic Games とは関係ありません。", objectName="sub"))
        col.addStretch()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        radius = 0 if self.isMaximized() else 12
        p.setPen(QPen(QColor("#b9b5ac"), 1))
        p.setBrush(QColor(PAPER))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
        p.setPen(QPen(QColor(LINE), 1))
        p.drawLine(1, 47, self.width() - 1, 47)

    def show_page(self, index):
        if self.capturing:  # キー入力待ちのまま画面を移ったら取りやめる
            self.releaseKeyboard()
            self.capturing = None
            self.apply_hotkeys()
            self.refresh()
        self.pages.setCurrentIndex(index)
        self.tabs.button(index).setChecked(True)

    def toggle_max(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def refresh(self):
        self.total.setText(str(self.store.shown()))
        self.detail.setText(f"自分 {self.store.value('self')}　味方 {self.store.value('team')}　今日（自分） {self.store.today()}")
        for action, b in self.key_buttons.items():
            key = self.store.data["keys"].get(action)
            b.setText("キーを押して…" if action == self.capturing else (key["name"] if key else "未設定"))
        self.overlay.refresh()

    def add(self, action):
        self.store.add(action)
        self.refresh()

    def setting(self, key, value):
        self.store.data[key] = value
        self.store.save()
        self.refresh()

    def edit(self, who):
        number, ok = QInputDialog.getInt(self, "数を直す", "正しい数を入力", self.store.value(who), 0, 10_000_000)
        if ok:
            self.store.set_value(who, number)
            self.refresh()

    def import_old(self):
        files = self.store.data["files"] or {}
        old = [name for name, state in files.items() if state == "old"]
        if not old:
            QMessageBox.information(self, "過去のリプレイ", "まだ数えていない過去のリプレイはないよ。")
            return
        question = f"{len(old)}件を数えて今の数に足す？\n手で入力した数に含まれる試合があると二重になるので注意。"
        if QMessageBox.question(self, "過去のリプレイ", question) == QMessageBox.StandardButton.Yes:
            for name in old:
                files[name] = "queued"
            self.store.save()
            self.watcher.wake.set()

    def capture(self, action):
        self.capturing = action
        self.hotkeys.stop()
        self.setFocus()
        self.grabKeyboard()
        self.refresh()

    def keyPressEvent(self, e):
        if not self.capturing or e.key() in (Qt.Key.Key_Shift, Qt.Key.Key_Control, Qt.Key.Key_Alt, Qt.Key.Key_Meta):
            return
        if e.key() == Qt.Key.Key_Escape:
            self.releaseKeyboard()
            self.capturing = None
            self.apply_hotkeys()
            self.refresh()
            return
        mod, names = 0, []
        for flag, bit, name in ((Qt.KeyboardModifier.ControlModifier, 2, "Ctrl"), (Qt.KeyboardModifier.AltModifier, 1, "Alt"),
                                (Qt.KeyboardModifier.ShiftModifier, 4, "Shift")):
            if e.modifiers() & flag:
                mod |= bit
                names.append(name)
        names.append(core_key_name(e.key()))
        self.set_key(self.capturing, {"vk": e.nativeVirtualKey(), "mod": mod, "name": "+".join(names)})

    def set_key(self, action, key):
        self.releaseKeyboard()
        keys = self.store.data["keys"]
        if key:
            for other, old in keys.items():
                if old and (old["vk"], old["mod"]) == (key["vk"], key["mod"]):
                    keys[other] = None
        keys[action] = key
        self.capturing = None
        self.store.save()
        self.apply_hotkeys()
        self.refresh()

    def apply_hotkeys(self):
        failed = self.hotkeys.start(self.store.data["keys"])
        if failed:
            QMessageBox.warning(self, "キーを登録できなかった", "他のソフトが使用中かも：\n" + "\n".join(failed))

    def check_update(self, manual):
        if self.updating:
            return
        self.updating = True
        self.update_button.setEnabled(False)
        if manual:
            self.update_status.setText("確認中…")
        threading.Thread(target=self.look_for_update, args=(manual,), daemon=True).start()

    def look_for_update(self, manual):
        try:
            found = updater.check()
            if found:
                self.update_events.put(("found", found))
            else:
                self.update_events.put(("none", f"今のバージョン {VERSION}（最新だよ）" if manual else None))
        except Exception:
            # ネットにつながらない時などは、起動時なら黙ってそのまま使えるようにする
            self.update_events.put(("none", "確認できなかった。ネットの接続を見てから、もう一度押してね。" if manual else None))

    def update_done(self, text=None):
        self.updating = False
        self.update_button.setEnabled(True)
        self.update_status.setText(text or f"今のバージョン {VERSION}")

    def get_update(self, found):
        try:
            self.update_events.put(("ready", updater.download(found[1], found[2])))
        except Exception as error:
            self.update_events.put(("failed", str(error)))

    def handle_update(self):
        kind, value = self.update_events.get()
        if kind == "found":
            if QMessageBox.question(self, "更新", f"新しい版 {value[0]} があるよ。今すぐ更新する？") == QMessageBox.StandardButton.Yes:
                self.update_status.setText("更新ファイルをダウンロード中…")
                threading.Thread(target=self.get_update, args=(value,), daemon=True).start()
            else:
                self.update_done(f"新しい版 {value[0]} があるよ（今のバージョン {VERSION}）")
        elif kind == "ready":
            subprocess.Popen([str(value), "/SILENT"])
            self.close()
        elif kind == "none":
            self.update_done(value)
        else:
            self.update_done()
            QMessageBox.warning(self, "更新できなかった", value)

    def poll(self):
        if not self.update_events.empty():
            self.handle_update()
        while not self.events.empty():
            self.add(self.events.get())
        while not self.replay_events.empty():
            event = self.replay_events.get()
            if event[0] == "status":
                self.status.setText(event[1])
                continue
            _, name, result, replace_pending = event
            if self.store.apply_match(name, result, replace_pending):
                self.status.setText(f"反映した：自分 開けた{result['selfOpened']}・壊した{result['selfBroken']}、"
                                    f"味方 開けた{result['teamOpened']}・壊した{result['teamBroken']}")
            else:
                self.status.setText("対象外のモードか、加算済みの試合だった")
            self.watcher.busy.discard(name)
            self.refresh()

    def closeEvent(self, e):
        self.hotkeys.stop()
        self.store.save()
        self.overlay.close()
        QApplication.quit()
        e.accept()


def core_key_name(key):
    from PySide6.QtGui import QKeySequence
    return QKeySequence(key).toString()


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(QIcon(str(core.APP_DIR / "icon.ico")))
    load_fonts()
    store = core.Store(core.DATA_FILE)
    try:
        core.start_server(store, core.PORT)
    except OSError:
        QMessageBox.critical(None, "起動できない", "もう起動してるか、他のソフトが同じ番号を使ってるみたい。\n古い版を閉じてから開き直してね。")
        return
    window = Main(store)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
