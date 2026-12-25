"""الهيكل الاحترافي: قائمة جانبية، عناوين، بحث، إشعارات."""
import sys
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import *
import pro
from db import DB
from main import guard

PAGES = [("🏠", "نظرة على نشاطك اليوم"), ("📦", "المنتجات والكميات والأسعار"),
         ("🛒", "بيع سريع بالباركود أو من القائمة"), ("🧾", "سجل المبيعات"),
         ("👥", "حسابات العملاء والموردين"), ("💰", "الإيرادات والمصروفات"),
         ("📊", "تقارير PDF جاهزة للطباعة"), ("⚙️", "تخصيص البرنامج والنسخ الاحتياطي")]
DANGER = ("حذف", "إزالة")
base_style = pro.style

def style(dark):
    soft = "#1e293b" if dark else "#ffffff"
    return base_style(dark) + f"""
    QListWidget#side {{ background:#0b1f2a; border:0; padding:10px; outline:0; }}
    QListWidget#side::item {{ color:#cbd5e1; padding:14px; border-radius:10px; margin:2px; }}
    QListWidget#side::item:hover {{ background:#14333f; }}
    QListWidget#side::item:selected {{ background:#0d9488; color:white; }}
    QLabel {{ background:transparent; }}
    QLabel#title {{ font-size:26px; font-weight:bold; }}
    QLabel#sub {{ color:#64748b; }}
    QPushButton[kind="danger"] {{ background:transparent; color:#f43f5e; border:1px solid #f43f5e; }}
    QPushButton[kind="danger"]:hover {{ background:#f43f5e; color:white; }}
    QPushButton:pressed {{ padding-top:11px; padding-bottom:7px; }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border:2px solid #0d9488; }}
    QHeaderView::section {{ padding:12px; }}
    QLabel#toast {{ background:#065f46; color:white; border-radius:10px; padding:12px 24px; }}
    QDialog {{ background:{soft}; }}
    """

pro.style = style

class Shell(QWidget):
    def __init__(self, db):
        super().__init__()
        self.app = app = pro.Pro(db)
        app.tabBar().hide()
        side = QListWidget(objectName="side")
        side.setFixedWidth(210)
        self.filters = []
        for i, (icon, sub) in enumerate(PAGES):
            name = app.tabText(i)
            side.addItem(f"{icon}   {name}")
            layout = app.widget(i).layout()
            layout.setContentsMargins(28, 22, 28, 22)
            layout.setSpacing(14)
            layout.insertWidget(0, QLabel(name, objectName="title"))
            layout.insertWidget(1, QLabel(sub, objectName="sub"))
            if i in (3, 4, 5):
                table = (app.invoices, app.contacts, app.finance)[i - 3]
                box = QLineEdit(placeholderText="🔍  ابحث في الجدول...")
                box.textChanged.connect(self.apply_filters)
                layout.insertWidget(2, box)
                self.filters.append((box, table))
        for b in app.findChildren(QPushButton):
            b.setCursor(Qt.PointingHandCursor)
            if b.text().startswith(DANGER):
                b.setProperty("kind", "danger")
        for t in app.findChildren(QTableWidget):
            t.verticalHeader().setDefaultSectionSize(42)
            t.setShowGrid(False)
            t.model().dataChanged.connect(lambda *_: QTimer.singleShot(0, self.decorate))
        for card, color in zip(app.cards, ("#0d9488", "#10b981", "#6366f1", "#f59e0b", "#f43f5e")):
            card.setMinimumHeight(105)
            card.setStyleSheet(f"border-top:4px solid {color}")
            shadow = QGraphicsDropShadowEffect(blurRadius=24, xOffset=0, yOffset=4)
            shadow.setColor(QColor(0, 0, 0, 35))
            card.setGraphicsEffect(shadow)
        app.total.setAlignment(Qt.AlignCenter)

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(side)
        row.addWidget(app)
        side.currentRowChanged.connect(app.setCurrentIndex)
        app.currentChanged.connect(side.setCurrentRow)
        app.currentChanged.connect(self.decorate)
        side.setCurrentRow(0)

        self.toast = QLabel(self, objectName="toast")
        self.toast.hide()
        self.timer = QTimer(self, singleShot=True, interval=3000)
        self.timer.timeout.connect(self.toast.hide)
        # رسائل النجاح تظهر كإشعار لا يوقف العمل
        QMessageBox.information = self.notify_or_show(QMessageBox.information)
        self.setWindowTitle(f"مدير الأعمال - {db.setting('business_name')}")
        self.decorate()

    def notify_or_show(self, original):
        def show(parent, title, text, *args):
            if title != "تم":
                return original(parent, title, text, *args)
            self.toast.setText("✅  " + text)
            self.toast.adjustSize()
            self.toast.move((self.width() - self.toast.width()) // 2, self.height() - 80)
            self.toast.show()
            self.toast.raise_()
            self.timer.start()
        return show

    def apply_filters(self, *_):
        for box, table in self.filters:
            q = box.text().strip().lower()
            for r in range(table.rowCount()):
                text = " ".join(table.item(r, c).text() for c in range(table.columnCount()) if table.item(r, c))
                table.setRowHidden(r, q not in text.lower())

    def decorate(self, *_):
        for t in self.app.findChildren(QTableWidget):
            for r in range(t.rowCount()):
                for c in range(t.columnCount()):
                    if t.item(r, c):
                        t.item(r, c).setTextAlignment(Qt.AlignCenter)
        low = {x[0] for x in self.app.db.rows("SELECT id FROM products WHERE quantity<=low_stock_threshold")}
        table = self.app.products
        for r, pid in enumerate(table.ids):
            item = table.item(r, 4)
            if item and pid in low:
                item.setForeground(QColor("#f43f5e"))
                item.setFont(QFont("Segoe UI", -1, QFont.Bold))
        self.apply_filters()

    def closeEvent(self, event):
        guard(self.app.auto_backup)
        event.accept()

def run():
    qt = QApplication(sys.argv)
    qt.setStyle("Fusion")
    qt.setLayoutDirection(Qt.RightToLeft)
    win = Shell(DB())
    win.resize(1280, 800)
    win.showMaximized()
    sys.exit(qt.exec())
