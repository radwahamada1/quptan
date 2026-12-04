"""Chat panel, speech bubble and confirmation card."""
from __future__ import annotations

import html
import re

from PySide6.QtCore import QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QScrollArea, QSizePolicy, QToolButton, QVBoxLayout, QWidget)

from .style import ACCENT, ACCENT_SOFT, LINE, MUTED


class FloatingCard(QWidget):
    """Frameless, translucent top-level window with a rounded card inside."""

    def __init__(self, focusable=True):
        flags = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        super().__init__(None, flags)
        self.setAttribute(Qt.WA_TranslucentBackground)
        if not focusable:
            self.setAttribute(Qt.WA_ShowWithoutActivating)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 14, 14, 18)
        self.card = QWidget(self)
        self.card.setObjectName('card')
        sh = QGraphicsDropShadowEffect(self.card)
        sh.setBlurRadius(28)
        sh.setOffset(0, 6)
        sh.setColor(QColor(40, 25, 60, 60))
        self.card.setGraphicsEffect(sh)
        outer.addWidget(self.card)
        self.body = QVBoxLayout(self.card)
        self.body.setContentsMargins(14, 12, 14, 12)
        self.body.setSpacing(8)

    def place_near(self, anchor: QRect, prefer='left'):
        """Position next to the character's window rect, kept on screen."""
        self.adjustSize()
        scr = (QGuiApplication.screenAt(anchor.center()) or QGuiApplication.primaryScreen()).availableGeometry()
        w, h = self.width(), self.height()
        if prefer == 'above':
            x = anchor.center().x() - w // 2
            y = anchor.top() - h + int(anchor.height() * 0.12)
        else:
            x = anchor.left() - w + int(anchor.width() * 0.14)
            if x < scr.left():
                x = anchor.right() - int(anchor.width() * 0.14)
            y = anchor.top() + int(anchor.height() * 0.08)
        x = max(scr.left() + 4, min(x, scr.right() - w - 4))
        y = max(scr.top() + 4, min(y, scr.bottom() - h - 4))
        self.move(x, y)


def md_to_html(text: str) -> str:
    """Tiny Markdown subset for chat bubbles (bold, italics, code, links, lists)."""
    t = html.escape(text)
    t = re.sub(r'```(?:\w+)?\n?(.*?)```', lambda m: f'<pre style="background:#F3EFE9;padding:6px;border-radius:6px;">{m.group(1)}</pre>', t, flags=re.S)
    t = re.sub(r'`([^`]+)`', r'<code style="background:#F3EFE9;">\1</code>', t)
    t = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', t)
    t = re.sub(r'(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])', r'<i>\1</i>', t)
    t = re.sub(r'(https?://[^\s<]+)', rf'<a style="color:{ACCENT};" href="\1">\1</a>', t)
    t = re.sub(r'^#{1,3}\s*(.+)$', r'<b>\1</b>', t, flags=re.M)
    t = re.sub(r'^\s*[-•]\s+', '• ', t, flags=re.M)
    return t.replace('\n', '<br>')


class Bubble(QFrame):
    def __init__(self, text: str, mine: bool):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lab = QLabel()
        lab.setTextFormat(Qt.RichText)
        lab.setText(md_to_html(text))
        lab.setWordWrap(True)
        lab.setOpenExternalLinks(True)
        lab.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse)
        lab.setMaximumWidth(270)
        lab.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        bg = ACCENT if mine else '#FFFFFF'
        fg = '#FFFFFF' if mine else '#1F1A24'
        border = 'none' if mine else f'1px solid {LINE}'
        lab.setStyleSheet(f'background:{bg}; color:{fg}; border:{border}; border-radius:14px; padding:8px 11px; font-size:13px;')
        if mine:
            lay.addStretch(1)
            lay.addWidget(lab)
        else:
            lay.addWidget(lab)
            lay.addStretch(1)


class ActivityRow(QLabel):
    def __init__(self, text: str):
        super().__init__(text)
        self.setStyleSheet(f'color:{MUTED}; font-size:12px; padding-left:4px;')
        self.setWordWrap(True)

    def finish(self, ok: bool, text: str):
        self.setText(('✓ ' if ok else '✕ ') + text)
        self.setStyleSheet(f'color:{"#4C8C5A" if ok else "#C2453D"}; font-size:12px; padding-left:4px;')


class ChatPanel(FloatingCard):
    submitted = Signal(str)
    micToggled = Signal(bool)
    settingsRequested = Signal()
    closed = Signal()
    taskToggled = Signal(int, bool)
    stopRequested = Signal()

    def __init__(self):
        super().__init__(focusable=True)
        self.setFixedWidth(372)
        head = QHBoxLayout()
        dot = QLabel('●')
        dot.setStyleSheet(f'color:{ACCENT}; font-size:11px;')
        title = QLabel('Quptan')
        title.setObjectName('title')
        self.status = QLabel('Ready')
        self.status.setObjectName('status')
        head.addWidget(dot)
        head.addWidget(title)
        head.addWidget(self.status, 1)
        self.tasks_btn = QToolButton(text='☑')
        self.tasks_btn.setToolTip('To-do list and reminders')
        self.tasks_btn.setCheckable(True)
        self.tasks_btn.toggled.connect(self._toggle_tasks)
        gear = QToolButton(text='⚙')
        gear.setToolTip('Settings')
        gear.clicked.connect(self.settingsRequested.emit)
        close = QToolButton(text='✕')
        close.setToolTip('Close (Esc)')
        close.clicked.connect(self.hide_panel)
        for b in (self.tasks_btn, gear, close):
            head.addWidget(b)
        self.body.addLayout(head)

        # messages
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        inner.setStyleSheet('background:transparent;')
        self.msgs = QVBoxLayout(inner)
        self.msgs.setContentsMargins(2, 2, 6, 2)
        self.msgs.setSpacing(7)
        self.msgs.addStretch(1)
        self.scroll.setWidget(inner)
        self.scroll.setFixedHeight(330)
        self.body.addWidget(self.scroll)

        # tasks view
        self.tasks_view = QScrollArea()
        self.tasks_view.setWidgetResizable(True)
        self.tasks_view.setFixedHeight(330)
        tinner = QWidget()
        tinner.setStyleSheet('background:transparent;')
        self.tasks_lay = QVBoxLayout(tinner)
        self.tasks_lay.setContentsMargins(2, 2, 6, 2)
        self.tasks_lay.setSpacing(4)
        self.tasks_view.setWidget(tinner)
        self.tasks_view.hide()
        self.body.addWidget(self.tasks_view)

        # input
        row = QHBoxLayout()
        self.input = QLineEdit()
        self.input.setPlaceholderText('Ask me anything, or tell me what to do…')
        self.input.returnPressed.connect(self._send)
        self.mic = QToolButton(text='🎙')
        self.mic.setObjectName('mic')
        self.mic.setCheckable(True)
        self.mic.setToolTip('Talk (Ctrl+Alt+K)')
        self.mic.toggled.connect(self.micToggled.emit)
        self.send_btn = QPushButton('Send')
        self.send_btn.setObjectName('primary')
        self.send_btn.clicked.connect(self._send)
        row.addWidget(self.input, 1)
        row.addWidget(self.mic)
        row.addWidget(self.send_btn)
        self.body.addLayout(row)
        self._last_activity: dict[str, ActivityRow] = {}
        self.busy = False

    # ---- messages ----
    def _append(self, w):
        self.msgs.addWidget(w)
        while self.msgs.count() > 120:
            it = self.msgs.takeAt(1)
            if it.widget():
                it.widget().deleteLater()
        QTimer.singleShot(30, lambda: self.scroll.verticalScrollBar().setValue(self.scroll.verticalScrollBar().maximum()))

    def add_user(self, text):
        self._append(Bubble(text, True))

    def add_reply(self, text):
        self._append(Bubble(text, False))

    def add_activity(self, key, text):
        row = ActivityRow('… ' + text)
        self._last_activity[key] = row
        self._append(row)

    def finish_activity(self, key, ok, text):
        row = self._last_activity.pop(key, None)
        if row:
            row.finish(ok, text)
        else:
            r = ActivityRow('')
            r.finish(ok, text)
            self._append(r)

    def set_status(self, text):
        self.status.setText(text)

    def set_busy(self, busy: bool):
        self.busy = busy
        self.send_btn.setText('Stop' if busy else 'Send')

    def _send(self):
        if self.busy and not self.input.text().strip():
            self.stopRequested.emit()
            return
        t = self.input.text().strip()
        if not t:
            return
        self.input.clear()
        self.submitted.emit(t)

    # ---- tasks ----
    def _toggle_tasks(self, on):
        self.scroll.setVisible(not on)
        self.tasks_view.setVisible(on)
        QTimer.singleShot(0, self.adjustSize)

    def show_tasks(self, tasks: list, reminders: list):
        while self.tasks_lay.count():
            it = self.tasks_lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        h = QLabel('To-do')
        h.setObjectName('title')
        self.tasks_lay.addWidget(h)
        if not tasks:
            self.tasks_lay.addWidget(self._muted('Nothing on your list. Tell me what you need to get done.'))
        for t in tasks:
            cb = QCheckBox(t['title'] + (f"   · due {t['due']}" if t.get('due') else ''))
            cb.setChecked(t['status'] == 'done')
            tid = t['id']
            cb.toggled.connect(lambda on, tid=tid: self.taskToggled.emit(tid, on))
            if t.get('priority') == 'high':
                cb.setStyleSheet(f'color:{ACCENT}; font-weight:600;')
            self.tasks_lay.addWidget(cb)
        h2 = QLabel('Reminders')
        h2.setObjectName('title')
        h2.setContentsMargins(0, 10, 0, 0)
        self.tasks_lay.addWidget(h2)
        if not reminders:
            self.tasks_lay.addWidget(self._muted('No reminders. Try "remind me at 5 to call mom".'))
        for r in reminders:
            self.tasks_lay.addWidget(self._muted(f"⏰ {r['due']} — {r['text']}", dark=True))
        self.tasks_lay.addStretch(1)

    @staticmethod
    def _muted(text, dark=False):
        l = QLabel(text)
        l.setWordWrap(True)
        l.setStyleSheet(f'color:{"#1F1A24" if dark else MUTED}; font-size:13px;')
        return l

    # ---- window ----
    def hide_panel(self):
        self.hide()
        self.closed.emit()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.hide_panel()
        else:
            super().keyPressEvent(e)

    def open_focused(self):
        self.show()
        self.raise_()
        self.activateWindow()
        self.input.setFocus()


class SpeechBubble(FloatingCard):
    """Short message above Quptan's head (replies while chat is closed, reminders, nudges)."""
    action = Signal(str)

    def __init__(self):
        super().__init__(focusable=False)
        self.setMaximumWidth(330)
        self.label = QLabel()
        self.label.setWordWrap(True)
        self.label.setTextFormat(Qt.RichText)
        self.label.setStyleSheet('font-size:13px;')
        self.label.setMaximumWidth(290)
        self.body.addWidget(self.label)
        self.btns = QHBoxLayout()
        self.body.addLayout(self.btns)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.hide)

    def show_message(self, text: str, anchor: QRect, buttons: list[tuple[str, str]] | None = None, seconds: float | None = None, title: str = ''):
        while self.btns.count():
            it = self.btns.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        head = f'<span style="color:{ACCENT}; font-weight:600;">{html.escape(title)}</span><br>' if title else ''
        self.label.setText(head + md_to_html(text))
        # word-wrapped labels shrink to their narrowest; give longer messages a comfortable width
        self.label.setMinimumWidth(int(min(290, max(120, len(text) * 6.5))))
        for label, key in buttons or []:
            b = QPushButton(label)
            if key == (buttons or [('', '')])[0][1]:
                b.setObjectName('primary')
            b.clicked.connect(lambda _=False, k=key: (self.hide(), self.action.emit(k)))
            self.btns.addWidget(b)
        if buttons:
            self.btns.addStretch(1)
        self.adjustSize()
        self.place_near(anchor, 'above')
        self.show()
        self.raise_()
        if seconds is None:
            seconds = 0 if buttons else min(16, 4 + len(text) / 18)
        if seconds:
            self.timer.start(int(seconds * 1000))
        else:
            self.timer.stop()

    def mousePressEvent(self, e):
        if not self.btns.count():
            self.hide()


class ConfirmCard(FloatingCard):
    answered = Signal(bool)

    def __init__(self):
        super().__init__(focusable=True)
        self.setFixedWidth(360)
        t = QLabel('Quptan needs your OK')
        t.setObjectName('title')
        self.q = QLabel()
        self.q.setWordWrap(True)
        self.q.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.q.setStyleSheet(f'font-size:13px; background:{ACCENT_SOFT}; border-radius:10px; padding:8px;')
        row = QHBoxLayout()
        no = QPushButton("Don't allow")
        yes = QPushButton('Allow')
        yes.setObjectName('primary')
        no.clicked.connect(lambda: self._answer(False))
        yes.clicked.connect(lambda: self._answer(True))
        row.addStretch(1)
        row.addWidget(no)
        row.addWidget(yes)
        self.body.addWidget(t)
        self.body.addWidget(self.q)
        self.body.addLayout(row)

    def ask(self, question: str, anchor: QRect):
        self.q.setText(question)
        self.adjustSize()
        self.place_near(anchor, 'left')
        self.show()
        self.raise_()
        self.activateWindow()

    def _answer(self, ok):
        self.hide()
        self.answered.emit(ok)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self._answer(False)
        else:
            super().keyPressEvent(e)
