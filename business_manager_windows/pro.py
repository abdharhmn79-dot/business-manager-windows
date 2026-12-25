"""الواجهة الاحترافية والمميزات الإضافية."""
import re, sys
from datetime import date
from html import escape
from pathlib import Path
from urllib.parse import quote
from PySide6.QtCore import Qt, QUrl, QRectF, QMarginsF
from PySide6.QtGui import *
from PySide6.QtWidgets import *
from db import DB, now
from branding import logo
from main import App, button, form, page, money_box, guard

def style(dark):
    bg, card, fg, line = (("#0f172a", "#1e293b", "#e2e8f0", "#334155") if dark
                          else ("#f1f5f9", "#ffffff", "#0f172a", "#e2e8f0"))
    return f"""
    QWidget {{ background:{bg}; color:{fg}; font-family:'Segoe UI'; font-size:14px; }}
    QTabWidget::pane {{ border:0; }}
    QTabBar::tab {{ padding:12px 18px; border-bottom:3px solid transparent; }}
    QTabBar::tab:selected {{ border-bottom:3px solid #0d9488; font-weight:bold; }}
    QPushButton {{ background:#0d9488; color:white; border:0; border-radius:8px; padding:9px 18px; }}
    QPushButton:hover {{ background:#0f766e; }}
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{ background:{card}; border:1px solid {line}; border-radius:8px; padding:7px; }}
    QTableWidget {{ background:{card}; alternate-background-color:{bg}; border:1px solid {line}; border-radius:10px; }}
    QTableWidget::item:selected {{ background:#0d9488; color:white; }}
    QHeaderView::section {{ background:{card}; border:0; border-bottom:2px solid #0d9488; padding:8px; font-weight:bold; }}
    QLabel#card {{ background:{card}; border:1px solid {line}; border-radius:14px; padding:16px; }}
    """

class Chart(QWidget):
    """إيرادات ومصروفات آخر 6 أشهر."""
    def __init__(self):
        super().__init__()
        self.data = []
        self.setMinimumHeight(220)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        top = max([max(i, e) for _, i, e in self.data] + [1])
        slot, h = self.width() / max(len(self.data), 1), self.height() - 50
        for n, (label, inc, exp) in enumerate(self.data):
            x = n * slot
            for k, (value, color) in enumerate(((inc, "#10b981"), (exp, "#f43f5e"))):
                bar = h * value / top
                p.fillRect(QRectF(x + slot * (.2 + .32 * k), 22 + h - bar, slot * .28, bar), QColor(color))
            p.drawText(QRectF(x, h + 28, slot, 20), Qt.AlignCenter, label)
        p.drawText(QRectF(0, 0, self.width(), 18), Qt.AlignCenter, "الإيرادات (أخضر) والمصروفات (أحمر)")

def save_pdf(parent, name, title, headers, rows, footer):
    path, _ = QFileDialog.getSaveFileName(parent, "حفظ PDF", f"{name}.pdf", "PDF (*.pdf)")
    if not path:
        return
    cells = lambda tag, r: "<tr>" + "".join(f"<{tag}>{escape(str(v))}</{tag}>" for v in r) + "</tr>"
    doc = QTextDocument()
    option = doc.defaultTextOption()
    option.setTextDirection(Qt.RightToLeft)
    doc.setDefaultTextOption(option)
    picture = logo(parent.db).scaled(90, 90, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    doc.addResource(QTextDocument.ImageResource, QUrl("logo"), picture.toImage())
    doc.setHtml(f"""<div dir='rtl' style='font-family:Segoe UI'>
      <p align='center'><img src='logo'></p>
      <h1 align='center' style='color:#0d9488'>{escape(parent.db.setting('business_name'))}</h1>
      <h3 align='center'>{escape(title)}</h3>
      <table width='100%' border='1' cellspacing='0' cellpadding='6'>{cells('th', headers)}{''.join(cells('td', r) for r in rows)}</table>
      {''.join(f'<p><b>{escape(x)}</b></p>' for x in footer)}</div>""")
    writer = QPdfWriter(path)
    writer.setPageSize(QPageSize(QPageSize.A4))
    writer.setPageMargins(QMarginsF(12, 12, 12, 12))
    doc.print_(writer)
    QDesktopServices.openUrl(QUrl.fromLocalFile(path))

def whatsapp(phone, text):
    digits = re.sub(r"\D", "", phone).removeprefix("00")
    if not digits:
        raise ValueError("لا يوجد رقم هاتف لهذا الحساب")
    QDesktopServices.openUrl(QUrl(f"https://wa.me/{digits}?text={quote(text)}"))

class Pro(App):
    def __init__(self, db):
        super().__init__(db)
        self.setDocumentMode(True)
        for t in self.findChildren(QTableWidget):
            t.setAlternatingRowColors(True)
            t.verticalHeader().hide()

        self.cards = [QLabel(objectName="card") for _ in range(5)]
        self.chart = Chart()
        dash = page(self.cards, self.chart, self.low)
        self.removeTab(0)
        self.insertTab(0, dash, "الرئيسية")
        self.setCurrentIndex(0)

        self.barcode = QLineEdit(placeholderText="امسح الباركود أو اكتب رمز المنتج ثم Enter")
        self.barcode.returnPressed.connect(lambda: guard(self.scan))
        self.widget(2).layout().insertWidget(0, self.barcode)

        self.add_buttons(3, ("فاتورة PDF", self.invoice_pdf))
        self.add_buttons(4, ("تعديل الحساب", self.edit_contact), ("كشف PDF", self.statement_pdf),
                         ("تذكير واتساب", self.remind))

        self.period = QComboBox()
        today = date.today().isoformat()
        for label, prefix in (("اليوم", today), ("هذا الشهر", today[:7]), ("هذه السنة", today[:4]), ("الكل", "")):
            self.period.addItem(label, prefix + "%")
        reports = page(QLabel("الفترة"), self.period, button("تقرير المبيعات PDF", self.sales_report),
                       button("تقرير المالية PDF", self.finance_report),
                       button("تقرير المخزون PDF", self.stock_report))
        reports.layout().addStretch()
        self.insertTab(6, reports, "التقارير")

        self.add_buttons(self.count() - 1, ("تبديل الوضع الليلي", self.toggle_dark),
                         ("مجلد النسخ التلقائي", self.choose_folder), ("إضافة بيانات تجريبية", self.demo))
        for i in range(self.count()):
            QShortcut(QKeySequence(f"Ctrl+{i + 1}"), self, lambda i=i: self.setCurrentIndex(i))
        QApplication.instance().setStyleSheet(style(db.setting("dark") == "1"))
        self.refresh()

    def add_buttons(self, index, *items):
        row = QHBoxLayout()
        for text, fn in items:
            row.addWidget(button(text, fn))
        layout = self.widget(index).layout()
        layout.insertLayout(layout.count() - (index == self.count() - 1), row)

    def refresh(self, *_):
        super().refresh()
        if not hasattr(self, "chart"):
            return
        for card, line in zip(self.cards, self.summary.text().split("\n")):
            title, value = line.split(": ", 1)
            card.setText(f"{title}<br><span style='font-size:22px;font-weight:bold;color:#0d9488'>{value}</span>")
        t, data = date.today(), []
        for back in range(5, -1, -1):
            y, m = divmod(t.year * 12 + t.month - 1 - back, 12)
            key = f"{y}-{m + 1:02d}"
            total = lambda kind: self.db.one("SELECT COALESCE(SUM(amount),0) FROM financial_transactions WHERE type=? AND created_at LIKE ?", kind, key + "%")
            data.append((key, total("income"), total("expense")))
        self.chart.data = data
        self.chart.update()

    def contact(self):
        return self.db.rows("SELECT * FROM contacts WHERE id=?", self.contacts.selected())[0]

    def edit_contact(self):
        c = self.contact()
        name, phone, notes = (QLineEdit(c[k]) for k in ("name", "phone", "notes"))
        if form("تعديل الحساب", [("الاسم", name), ("الهاتف مع مفتاح الدولة", phone), ("ملاحظات", notes)]):
            if not name.text().strip():
                raise ValueError("الاسم مطلوب")
            self.db.save("contacts", c["id"], name=name.text().strip(), phone=phone.text(), notes=notes.text())
            self.refresh()

    def remind(self):
        c = self.contact()
        side = "عليكم" if c["type"] == "customer" else "لكم"
        whatsapp(c["phone"], f"السلام عليكم {c['name']}،\nالرصيد المستحق {side}: {self.money(c['balance'])}\n{self.db.setting('business_name')}")

    def statement_pdf(self):
        c = self.contact()
        rows = [[r["created_at"][:10], "دين" if r["type"] == "debt" else "دفعة", self.money(r["amount"]), r["note"]]
                for r in self.db.rows("SELECT * FROM debt_transactions WHERE contact_id=? ORDER BY created_at,id", c["id"])]
        save_pdf(self, "statement", f"كشف حساب: {c['name']}", ["التاريخ", "النوع", "المبلغ", "ملاحظة"],
                 rows, [f"الرصيد: {self.money(c['balance'])}"])

    def invoice_pdf(self):
        inv = self.db.rows("SELECT * FROM invoices WHERE id=?", self.invoices.selected())[0]
        rows = [[x["product_name"], x["quantity"], self.money(x["selling_price"]), self.money(x["subtotal"])]
                for x in self.db.rows("SELECT * FROM invoice_items WHERE invoice_id=?", inv["id"])]
        save_pdf(self, inv["invoice_number"], f"فاتورة {inv['invoice_number']} - {inv['customer_name']} - {inv['created_at'][:10]}",
                 ["المنتج", "الكمية", "السعر", "الإجمالي"], rows,
                 [f"الخصم: {self.money(inv['discount'])}", f"المطلوب: {self.money(inv['total_amount'])}"])

    def sales_report(self):
        data = self.db.rows("SELECT * FROM invoices WHERE created_at LIKE ? ORDER BY created_at", self.period.currentData())
        rows = [[r["invoice_number"], r["customer_name"], self.money(r["total_amount"]), self.money(r["total_profit"])] for r in data]
        save_pdf(self, "sales", f"تقرير المبيعات - {self.period.currentText()}", ["الفاتورة", "الزبون", "الإجمالي", "الربح"], rows,
                 [f"المبيعات: {self.money(sum(r['total_amount'] for r in data))}",
                  f"الربح: {self.money(sum(r['total_profit'] for r in data))}"])

    def finance_report(self):
        data = self.db.rows("SELECT * FROM financial_transactions WHERE created_at LIKE ? ORDER BY created_at", self.period.currentData())
        rows = [[r["created_at"][:10], "إيراد" if r["type"] == "income" else "مصروف", r["category"], self.money(r["amount"])] for r in data]
        net = sum(r["amount"] if r["type"] == "income" else -r["amount"] for r in data)
        save_pdf(self, "finance", f"التقرير المالي - {self.period.currentText()}", ["التاريخ", "النوع", "التصنيف", "المبلغ"], rows, [f"الصافي: {self.money(net)}"])

    def stock_report(self):
        data = self.db.rows("SELECT * FROM products ORDER BY name")
        rows = [[r["name"], r["quantity"], self.money(r["purchase_price"]), self.money(r["selling_price"])] for r in data]
        save_pdf(self, "stock", "تقرير المخزون", ["المنتج", "الكمية", "الشراء", "البيع"], rows,
                 [f"قيمة المخزون بسعر الشراء: {self.money(sum(r['quantity'] * r['purchase_price'] for r in data))}"])

    def scan(self):
        code = self.barcode.text().strip()
        found = self.db.rows("SELECT id FROM products WHERE sku=? AND sku<>''", code)
        index = self.pick.findData(found[0][0]) if found else -1
        if index < 0:
            raise ValueError("لا يوجد منتج متوفر بهذا الرمز")
        self.pick.setCurrentIndex(index)
        self.add_to_cart()
        self.barcode.clear()

    def set_setting(self, key, value):
        with self.db.c:
            self.db.c.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (key, value))

    def toggle_dark(self):
        dark = self.db.setting("dark") != "1"
        self.set_setting("dark", "1" if dark else "0")
        QApplication.instance().setStyleSheet(style(dark))

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "اختر مجلداً (مثل مجلد Google Drive)")
        if folder:
            self.set_setting("backup_dir", folder)
            self.auto_backup()

    def auto_backup(self):
        folder = self.db.setting("backup_dir")
        if folder and Path(folder).is_dir():
            self.db.export_json(Path(folder) / f"backup_{date.today()}.json")

    def closeEvent(self, event):
        guard(self.auto_backup)
        event.accept()

    def demo(self):
        if self.db.one("SELECT COUNT(*) FROM products"):
            raise ValueError("البيانات التجريبية تضاف إلى مخزون فارغ فقط")
        ids = [self.db.save("products", name=n, purchase_price=b, selling_price=s, quantity=q, sku=k)
               for n, b, s, q, k in (("أرز بسمتي 5 كجم", 4500, 5400, 28, "FD-001"),
                                     ("زيت طبخ 1.8 لتر", 2100, 2600, 4, "FD-002"),
                                     ("شاحن سريع 33W", 3200, 4800, 12, "EL-101"))]
        cid = self.db.save("contacts", name="أحمد محمد (تجريبي)", type="customer")
        self.db.create_invoice({ids[0]: 2, ids[2]: 1})
        self.db.create_invoice({ids[1]: 1}, customer_id=cid)
        self.refresh()

def run():
    qt = QApplication(sys.argv)
    qt.setStyle("Fusion")
    qt.setLayoutDirection(Qt.RightToLeft)
    win = Pro(DB())
    win.showMaximized()
    sys.exit(qt.exec())
