"""مدير الأعمال - نسخة ويندوز (PySide6)."""
import sys
from datetime import date
from PySide6.QtCore import Qt
from PySide6.QtWidgets import *
from db import DB

CURRENCIES = {"YER": ("ر.ي", 0), "SAR": ("ر.س", 2), "USD": ("$", 2), "EGP": ("ج.م", 2)}

def button(text, fn):
    b = QPushButton(text)
    b.clicked.connect(lambda: guard(fn))
    return b

def guard(fn):
    try:
        fn()
    except Exception as e:
        QMessageBox.warning(None, "تنبيه", str(e))

def confirm():
    return QMessageBox.question(None, "تأكيد", "هل أنت متأكد من الحذف؟") == QMessageBox.Yes

def money_box(value=0):
    s = QDoubleSpinBox()
    s.setMaximum(1e12)
    s.setValue(value)
    return s

def form(title, fields):
    d = QDialog()
    d.setWindowTitle(title)
    f = QFormLayout(d)
    for label, w in fields:
        f.addRow(label, w)
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.accepted.connect(d.accept)
    bb.rejected.connect(d.reject)
    f.addRow(bb)
    ok = d.exec() == QDialog.Accepted
    for _, w in fields:
        w.setParent(None)
    return ok

class Table(QTableWidget):
    def __init__(self, headers):
        super().__init__(0, len(headers))
        self.setHorizontalHeaderLabels(headers)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.ids = []

    def fill(self, data):
        """data: قائمة من (المعرف، [الخلايا])"""
        self.ids = [i for i, _ in data]
        self.setRowCount(len(data))
        for r, (_, cells) in enumerate(data):
            for c, v in enumerate(cells):
                self.setItem(r, c, QTableWidgetItem(str(v)))
        self.clearSelection()
        self.setCurrentCell(-1, -1)

    def selected(self):
        r = self.currentRow()
        if r < 0:
            raise ValueError("اختر صفاً من الجدول أولاً")
        return self.ids[r]

def page(*items):
    w = QWidget()
    v = QVBoxLayout(w)
    for it in items:
        if isinstance(it, list):
            h = QHBoxLayout()
            for x in it:
                h.addWidget(x)
            v.addLayout(h)
        else:
            v.addWidget(it)
    return w

class App(QTabWidget):
    def __init__(self, db):
        super().__init__()
        self.db = db
        self.cart = {}
        self.resize(1100, 700)

        self.summary = QLabel()
        self.summary.setStyleSheet("font-size:18px; padding:16px")
        self.low = Table(["منتج منخفض المخزون", "الكمية"])
        self.addTab(page(self.summary, self.low), "الرئيسية")

        self.products = Table(["الاسم", "التصنيف", "الشراء", "البيع", "الكمية", "الرمز"])
        self.search = QLineEdit(placeholderText="بحث بالاسم أو الرمز...")
        self.search.textChanged.connect(self.refresh)
        self.addTab(page(self.search, self.products, [
            button("إضافة", lambda: self.edit_product(None)),
            button("تعديل", lambda: self.edit_product(self.products.selected())),
            button("حذف", lambda: self.remove("products", self.products))]), "المخزون")

        self.pick, self.customer = QComboBox(), QComboBox()
        self.qty = QSpinBox(minimum=1, maximum=1000000)
        self.discount = money_box()
        self.discount.valueChanged.connect(self.draw_cart)
        self.cart_table = Table(["المنتج", "الكمية", "السعر", "الإجمالي"])
        self.total = QLabel()
        self.total.setStyleSheet("font-size:22px; font-weight:bold")
        self.addTab(page([self.pick, self.qty, button("أضف للسلة", self.add_to_cart)],
                         self.cart_table, button("إزالة من السلة", self.remove_from_cart),
                         [QLabel("الزبون:"), self.customer, QLabel("الخصم:"), self.discount],
                         self.total, button("إتمام البيع", self.checkout)), "نقطة البيع")

        self.invoices = Table(["الرقم", "الزبون", "الإجمالي", "الربح", "التاريخ"])
        self.addTab(page(self.invoices, [
            button("التفاصيل", self.invoice_details),
            button("حذف وإرجاع للمخزون", self.remove_invoice)]), "الفواتير")

        self.contacts = Table(["الاسم", "النوع", "الهاتف", "الرصيد"])
        self.addTab(page(self.contacts, [
            button("إضافة حساب", self.add_contact),
            button("تسجيل دين", lambda: self.debt("debt")),
            button("تسجيل دفعة", lambda: self.debt("payment")),
            button("كشف الحساب", self.statement),
            button("حذف", lambda: self.remove("contacts", self.contacts))]), "الديون")

        self.finance = Table(["النوع", "التصنيف", "المبلغ", "البيان", "التاريخ"])
        self.addTab(page(self.finance, [
            button("إيراد", lambda: self.add_finance("income")),
            button("مصروف", lambda: self.add_finance("expense")),
            button("حذف قيد يدوي", self.remove_finance)]), "المالية")

        self.name = QLineEdit(db.setting("business_name"))
        self.currency = QComboBox()
        self.currency.addItems(CURRENCIES)
        self.currency.setCurrentText(db.setting("currency"))
        settings = page(QLabel("اسم النشاط"), self.name, QLabel("العملة"), self.currency,
                        button("حفظ الإعدادات", self.save_settings),
                        button("تصدير نسخة احتياطية", self.backup),
                        button("استعادة نسخة احتياطية", self.restore))
        settings.layout().addStretch()
        self.addTab(settings, "الإعدادات")
        self.refresh()

    def money(self, v):
        symbol, digits = CURRENCIES.get(self.db.setting("currency"), CURRENCIES["YER"])
        return f"{v:,.{digits}f} {symbol}"

    def refresh(self, *_):
        db, m = self.db, self.money
        self.setWindowTitle(f"مدير الأعمال - {db.setting('business_name')}")
        today = date.today().isoformat() + "%"
        s = lambda sql, *a: m(db.one(sql, *a))
        self.summary.setText("\n".join([
            "مبيعات اليوم: " + s("SELECT COALESCE(SUM(total_amount),0) FROM invoices WHERE created_at LIKE ?", today),
            "ربح اليوم: " + s("SELECT COALESCE(SUM(total_profit),0) FROM invoices WHERE created_at LIKE ?", today),
            "رصيد الصندوق: " + s("SELECT COALESCE(SUM(CASE type WHEN 'income' THEN amount ELSE -amount END),0) FROM financial_transactions"),
            "ديون العملاء: " + s("SELECT COALESCE(SUM(balance),0) FROM contacts WHERE type='customer'"),
            "ديون الموردين: " + s("SELECT COALESCE(SUM(balance),0) FROM contacts WHERE type='supplier'")]))
        self.low.fill([(r["id"], [r["name"], r["quantity"]]) for r in
                       db.rows("SELECT * FROM products WHERE quantity<=low_stock_threshold")])
        q = f"%{self.search.text()}%"
        self.products.fill([(r["id"], [r["name"], r["category"], m(r["purchase_price"]),
                             m(r["selling_price"]), r["quantity"], r["sku"]]) for r in
                            db.rows("SELECT * FROM products WHERE name LIKE ? OR sku LIKE ? ORDER BY name", q, q)])
        self.pick.clear()
        for r in db.rows("SELECT * FROM products WHERE quantity>0 ORDER BY name"):
            self.pick.addItem(f"{r['name']} ({r['quantity']})", r["id"])
        self.customer.clear()
        self.customer.addItem("بيع نقدي", None)
        for r in db.rows("SELECT * FROM contacts WHERE type='customer' ORDER BY name"):
            self.customer.addItem(f"آجل: {r['name']}", r["id"])
        self.invoices.fill([(r["id"], [r["invoice_number"], r["customer_name"], m(r["total_amount"]),
                             m(r["total_profit"]), r["created_at"][:16].replace("T", " ")])
                            for r in db.rows("SELECT * FROM invoices ORDER BY created_at DESC")])
        self.contacts.fill([(r["id"], [r["name"], "عميل" if r["type"] == "customer" else "مورد",
                             r["phone"], m(r["balance"])]) for r in
                            db.rows("SELECT * FROM contacts ORDER BY balance DESC, name")])
        self.finance.fill([(r["id"], ["إيراد" if r["type"] == "income" else "مصروف", r["category"],
                            m(r["amount"]), r["description"], r["created_at"][:10]])
                           for r in db.rows("SELECT * FROM financial_transactions ORDER BY created_at DESC")])
        self.draw_cart()

    def remove(self, table, widget):
        row_id = widget.selected()
        if confirm():
            self.db.delete(table, row_id)
            if table == "products":
                self.cart.pop(row_id, None)
            self.refresh()

    def edit_product(self, pid):
        r = self.db.rows("SELECT * FROM products WHERE id=?", pid)
        r = r[0] if r else {}
        get = lambda k, d: r[k] if r else d
        texts = {k: QLineEdit(get(k, d)) for k, d in (("name", ""), ("category", "عام"), ("unit", "قطعة"), ("sku", ""))}
        prices = {k: money_box(get(k, 0)) for k in ("purchase_price", "selling_price")}
        counts = {k: QSpinBox(maximum=100000000, value=get(k, d)) for k, d in (("quantity", 0), ("low_stock_threshold", 5))}
        fields = {**texts, **prices, **counts}
        labels = {"name": "الاسم", "category": "التصنيف", "unit": "الوحدة", "sku": "الرمز",
                  "purchase_price": "سعر الشراء", "selling_price": "سعر البيع",
                  "quantity": "الكمية", "low_stock_threshold": "حد التنبيه"}
        if form("منتج", [(labels[k], w) for k, w in fields.items()]):
            values = {k: w.text().strip() if k in texts else w.value() for k, w in fields.items()}
            if not values["name"]:
                raise ValueError("اسم المنتج مطلوب")
            self.db.save("products", pid, **values)
            self.refresh()

    def add_to_cart(self):
        pid = self.pick.currentData()
        if pid is None:
            raise ValueError("لا توجد منتجات متوفرة")
        qty = self.cart.get(pid, 0) + self.qty.value()
        if qty > self.db.one("SELECT quantity FROM products WHERE id=?", pid):
            raise ValueError("الكمية غير متوفرة")
        self.cart[pid] = qty
        self.draw_cart()

    def remove_from_cart(self):
        self.cart.pop(self.cart_table.selected())
        self.draw_cart()

    def draw_cart(self, *_):
        data, total = [], 0
        for pid, qty in self.cart.items():
            p = self.db.rows("SELECT * FROM products WHERE id=?", pid)[0]
            total += p["selling_price"] * qty
            data.append((pid, [p["name"], qty, self.money(p["selling_price"]), self.money(p["selling_price"] * qty)]))
        self.cart_table.fill(data)
        self.total.setText("المطلوب: " + self.money(max(0, total - self.discount.value())))

    def checkout(self):
        number = self.db.create_invoice(self.cart, self.discount.value(), self.customer.currentData())
        self.cart = {}
        self.discount.setValue(0)
        self.refresh()
        QMessageBox.information(self, "تم", f"تم حفظ الفاتورة {number}")

    def invoice_details(self):
        iid = self.invoices.selected()
        lines = [f"{x['product_name']} × {x['quantity']} = {self.money(x['subtotal'])}"
                 for x in self.db.rows("SELECT * FROM invoice_items WHERE invoice_id=?", iid)]
        discount = self.db.one("SELECT discount FROM invoices WHERE id=?", iid)
        QMessageBox.information(self, "الفاتورة", "\n".join(lines + [f"الخصم: {self.money(discount)}"]))

    def remove_invoice(self):
        iid = self.invoices.selected()
        if confirm():
            self.db.delete_invoice(iid)
            self.cart = {}
            self.refresh()

    def add_contact(self):
        name, phone, kind, opening = QLineEdit(), QLineEdit(), QComboBox(), money_box()
        kind.addItem("عميل", "customer")
        kind.addItem("مورد", "supplier")
        if form("حساب جديد", [("الاسم", name), ("الهاتف", phone), ("النوع", kind), ("رصيد افتتاحي", opening)]):
            if not name.text().strip():
                raise ValueError("الاسم مطلوب")
            cid = self.db.save("contacts", name=name.text().strip(), phone=phone.text(), type=kind.currentData())
            if opening.value() > 0:
                self.db.add_debt(cid, "debt", opening.value(), "رصيد افتتاحي")
            self.refresh()

    def debt(self, kind):
        cid = self.contacts.selected()
        amount, note = money_box(), QLineEdit()
        if form("دين" if kind == "debt" else "دفعة", [("المبلغ", amount), ("ملاحظة", note)]):
            self.db.add_debt(cid, kind, amount.value(), note.text())
            self.refresh()

    def statement(self):
        rows = self.db.rows("SELECT * FROM debt_transactions WHERE contact_id=? ORDER BY created_at, id",
                            self.contacts.selected())
        d = QDialog(self)
        d.resize(700, 400)
        t = Table(["التاريخ", "النوع", "المبلغ", "ملاحظة"])
        t.fill([(r["id"], [r["created_at"][:10], "دين" if r["type"] == "debt" else "دفعة",
                           self.money(r["amount"]), r["note"]]) for r in rows])
        QVBoxLayout(d).addWidget(t)
        d.exec()

    def add_finance(self, kind):
        category, amount, note = QLineEdit(), money_box(), QLineEdit()
        if form("قيد مالي", [("التصنيف", category), ("المبلغ", amount), ("البيان", note)]):
            if amount.value() <= 0:
                raise ValueError("المبلغ يجب أن يكون أكبر من صفر")
            self.db.save("financial_transactions", type=kind, category=category.text() or "عام",
                         amount=amount.value(), description=note.text())
            self.refresh()

    def remove_finance(self):
        rid = self.finance.selected()
        if self.db.one("SELECT reference_type FROM financial_transactions WHERE id=?", rid) != "manual":
            raise ValueError("هذا القيد مرتبط بفاتورة أو دفعة ولا يحذف من هنا")
        self.remove("financial_transactions", self.finance)

    def save_settings(self):
        with self.db.c:
            for k, v in (("business_name", self.name.text()), ("currency", self.currency.currentText())):
                self.db.c.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (k, v))
        self.refresh()

    def backup(self):
        path, _ = QFileDialog.getSaveFileName(self, "حفظ", f"backup_{date.today()}.json", "JSON (*.json)")
        if path:
            self.db.export_json(path)

    def restore(self):
        path, _ = QFileDialog.getOpenFileName(self, "استعادة", "", "JSON (*.json)")
        if path and QMessageBox.question(self, "تأكيد", "سيتم استبدال كل البيانات الحالية. متابعة؟") == QMessageBox.Yes:
            self.db.import_json(path)
            self.cart = {}
            self.name.setText(self.db.setting("business_name"))
            self.currency.setCurrentText(self.db.setting("currency"))
            self.refresh()

if __name__ == "__main__":
    from auth import run
    run()
