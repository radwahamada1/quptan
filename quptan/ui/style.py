"""Shared look: warm off-white, black/white, purple accent."""
BG = '#FBF8F3'
CARD = '#FFFFFF'
INK = '#1F1A24'
MUTED = '#7A7280'
LINE = '#ECE6DE'
ACCENT = '#7C5CD6'
ACCENT_SOFT = '#EFEAFB'
DANGER = '#C2453D'

QSS = f"""
* {{ font-family: 'Segoe UI Variable Text', 'Segoe UI', sans-serif; color: {INK}; }}
QDialog {{ background: {BG}; }}
QWidget#card {{ background: {BG}; border: 1px solid {LINE}; border-radius: 18px; }}
QLabel#title {{ font-size: 15px; font-weight: 600; }}
QLabel#status {{ color: {MUTED}; font-size: 12px; }}
QLabel#muted {{ color: {MUTED}; font-size: 12px; }}
QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
  background: {CARD}; border: 1px solid {LINE}; border-radius: 12px; padding: 7px 10px; font-size: 13px;
  selection-background-color: {ACCENT}; selection-color: white; }}
QLineEdit:focus, QTextEdit:focus, QComboBox:focus, QPlainTextEdit:focus {{ border: 1px solid {ACCENT}; }}
QPushButton {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 12px; padding: 7px 14px; font-size: 13px; }}
QPushButton:hover {{ border-color: {ACCENT}; }}
QPushButton#primary {{ background: {ACCENT}; color: white; border: none; font-weight: 600; }}
QPushButton#primary:hover {{ background: #6A4BC4; }}
QPushButton#danger {{ color: {DANGER}; }}
QToolButton {{ background: transparent; border: none; border-radius: 10px; padding: 5px; font-size: 15px; }}
QToolButton:hover {{ background: {ACCENT_SOFT}; }}
QToolButton:checked {{ background: {ACCENT_SOFT}; color: {ACCENT}; }}
QToolButton#mic:checked {{ background: {ACCENT}; color: white; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #D9D1C7; border-radius: 4px; min-height: 24px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QCheckBox {{ font-size: 13px; spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 5px; border: 1px solid #CFC6BB; background: white; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; padding: 8px 12px; margin-right: 2px; border-radius: 10px; color: {MUTED}; font-size: 13px; }}
QTabBar::tab:selected {{ background: {ACCENT_SOFT}; color: {ACCENT}; font-weight: 600; }}
QSlider::groove:horizontal {{ height: 4px; background: {LINE}; border-radius: 2px; }}
QSlider::handle:horizontal {{ width: 16px; height: 16px; margin: -6px 0; border-radius: 8px; background: {ACCENT}; }}
QListWidget {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 12px; font-size: 13px; }}
QMenu {{ background: {BG}; border: 1px solid {LINE}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 7px; font-size: 13px; }}
QMenu::item:selected {{ background: {ACCENT_SOFT}; color: {ACCENT}; }}
QMenu::separator {{ height: 1px; background: {LINE}; margin: 4px 8px; }}
"""
