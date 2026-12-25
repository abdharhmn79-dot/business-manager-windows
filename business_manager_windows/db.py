"""قاعدة البيانات ومنطق العمل (نفس جداول تطبيق أندرويد)."""
import json, os, sqlite3
from datetime import datetime
from pathlib import Path

TABLES = ["settings", "products", "contacts", "invoices", "invoice_items",
          "debt_transactions", "financial_transactions"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
 category TEXT NOT NULL DEFAULT 'عام', purchase_price REAL NOT NULL DEFAULT 0,
 selling_price REAL NOT NULL DEFAULT 0, quantity INTEGER NOT NULL DEFAULT 0,
 low_stock_threshold INTEGER NOT NULL DEFAULT 5, unit TEXT NOT NULL DEFAULT 'قطعة',
 sku TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS contacts(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
 phone TEXT NOT NULL DEFAULT '', type TEXT NOT NULL CHECK(type IN ('customer','supplier')),
 notes TEXT NOT NULL DEFAULT '', balance REAL NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS invoices(id INTEGER PRIMARY KEY AUTOINCREMENT,
 invoice_number TEXT NOT NULL UNIQUE, payment_type TEXT NOT NULL CHECK(payment_type IN ('cash','credit')),
 customer_id INTEGER REFERENCES contacts(id) ON DELETE SET NULL,
 customer_name TEXT NOT NULL DEFAULT '', total_amount REAL NOT NULL DEFAULT 0,
 total_cost REAL NOT NULL DEFAULT 0, total_profit REAL NOT NULL DEFAULT 0,
 discount REAL NOT NULL DEFAULT 0, notes TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS invoice_items(id INTEGER PRIMARY KEY AUTOINCREMENT,
 invoice_id INTEGER NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
 product_id INTEGER REFERENCES products(id) ON DELETE SET NULL, product_name TEXT NOT NULL,
 quantity INTEGER NOT NULL, purchase_price REAL NOT NULL, selling_price REAL NOT NULL,
 subtotal REAL NOT NULL, profit REAL NOT NULL);
CREATE TABLE IF NOT EXISTS debt_transactions(id INTEGER PRIMARY KEY AUTOINCREMENT,
 contact_id INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
 type TEXT NOT NULL CHECK(type IN ('debt','payment')), amount REAL NOT NULL,
 note TEXT NOT NULL DEFAULT '', invoice_id INTEGER REFERENCES invoices(id) ON DELETE SET NULL,
 created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS financial_transactions(id INTEGER PRIMARY KEY AUTOINCREMENT,
 type TEXT NOT NULL CHECK(type IN ('income','expense')), category TEXT NOT NULL,
 amount REAL NOT NULL, description TEXT NOT NULL DEFAULT '',
 reference_type TEXT NOT NULL DEFAULT 'manual', reference_id INTEGER, created_at TEXT NOT NULL);
"""

def now():
    return datetime.now().isoformat(timespec="milliseconds")

class DB:
    def __init__(self, path=None):
        if path is None:
            folder = Path(os.getenv("APPDATA", Path.home())) / "BusinessManager"
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / "business_manager.db"
        self.c = sqlite3.connect(path)
        self.c.row_factory = sqlite3.Row
        self.c.execute("PRAGMA foreign_keys=ON")
        self.c.executescript(SCHEMA)
        with self.c:
            for k, v in (("currency", "YER"), ("business_name", "متجري التجاري")):
                self.c.execute("INSERT OR IGNORE INTO settings VALUES(?,?)", (k, v))

    def rows(self, sql, *a):
        return self.c.execute(sql, a).fetchall()

    def one(self, sql, *a):
        return self.c.execute(sql, a).fetchone()[0]

    def setting(self, key):
        r = self.rows("SELECT value FROM settings WHERE key=?", key)
        return r[0][0] if r else ""

    def _insert(self, table, **v):
        sql = f"INSERT INTO {table}({','.join(v)}) VALUES({','.join('?' * len(v))})"
        return self.c.execute(sql, list(v.values())).lastrowid

    def save(self, table, row_id=None, **v):
        with self.c:
            if table == "products":
                v["updated_at"] = now()
            if row_id is None:
                return self._insert(table, created_at=now(), **v)
            sets = ",".join(f"{k}=?" for k in v)
            self.c.execute(f"UPDATE {table} SET {sets} WHERE id=?", [*v.values(), row_id])
            return row_id

    def delete(self, table, row_id):
        with self.c:
            self.c.execute(f"DELETE FROM {table} WHERE id=?", (row_id,))

    def _rebalance(self, cid):
        self.c.execute("""UPDATE contacts SET balance=MAX(0,(SELECT COALESCE(SUM(
            CASE type WHEN 'debt' THEN amount ELSE -amount END),0)
            FROM debt_transactions WHERE contact_id=?)) WHERE id=?""", (cid, cid))

    def add_debt(self, cid, kind, amount, note=""):
        if amount <= 0:
            raise ValueError("المبلغ يجب أن يكون أكبر من صفر")
        with self.c:
            c = self.c.execute("SELECT * FROM contacts WHERE id=?", (cid,)).fetchone()
            tx = self._insert("debt_transactions", contact_id=cid, type=kind,
                              amount=amount, note=note, created_at=now())
            delta = amount if kind == "debt" else -amount
            self.c.execute("UPDATE contacts SET balance=MAX(0,balance+?) WHERE id=?", (delta, cid))
            if kind == "payment":
                cust = c["type"] == "customer"
                self._insert("financial_transactions", type="income" if cust else "expense",
                             category="تحصيل دين" if cust else "سداد مورد", amount=amount,
                             description=f"{c['name']} {note}".strip(),
                             reference_type="debt_payment", reference_id=tx, created_at=now())

    def create_invoice(self, items, discount=0.0, customer_id=None):
        """items: {product_id: quantity}. وجود customer_id يعني بيعاً آجلاً."""
        if not items:
            raise ValueError("أضف منتجاً واحداً على الأقل")
        with self.c:
            lines = []
            for pid, qty in items.items():
                p = self.c.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
                if p is None or p["quantity"] < qty:
                    raise ValueError("الكمية المطلوبة غير متوفرة")
                self.c.execute("UPDATE products SET quantity=quantity-?, updated_at=? WHERE id=?",
                               (qty, now(), pid))
                sub = p["selling_price"] * qty
                lines.append(dict(product_id=pid, product_name=p["name"], quantity=qty,
                                  purchase_price=p["purchase_price"], selling_price=p["selling_price"],
                                  subtotal=sub, profit=sub - p["purchase_price"] * qty))
            gross = sum(x["subtotal"] for x in lines)
            cost = gross - sum(x["profit"] for x in lines)
            discount = min(max(discount, 0), gross)
            total = gross - discount
            nxt = self.one("SELECT COALESCE(MAX(id),0)+1 FROM invoices")
            number = f"INV-{datetime.now():%Y%m%d}-{nxt:04d}"
            name = self.one("SELECT name FROM contacts WHERE id=?", customer_id) if customer_id else "عميل نقدي"
            iid = self._insert("invoices", invoice_number=number,
                               payment_type="credit" if customer_id else "cash",
                               customer_id=customer_id, customer_name=name, total_amount=total,
                               total_cost=cost, total_profit=total - cost, discount=discount, created_at=now())
            for x in lines:
                self._insert("invoice_items", invoice_id=iid, **x)
            if customer_id:
                self._insert("debt_transactions", contact_id=customer_id, type="debt", amount=total,
                             note=f"فاتورة بيع آجلة رقم {number}", invoice_id=iid, created_at=now())
                self.c.execute("UPDATE contacts SET balance=balance+? WHERE id=?", (total, customer_id))
            else:
                self._insert("financial_transactions", type="income", category="مبيعات نقدية",
                             amount=total, description=f"فاتورة {number}", reference_type="invoice",
                             reference_id=iid, created_at=now())
        return number

    def delete_invoice(self, iid):
        with self.c:
            inv = self.c.execute("SELECT * FROM invoices WHERE id=?", (iid,)).fetchone()
            for x in self.rows("SELECT * FROM invoice_items WHERE invoice_id=?", iid):
                self.c.execute("UPDATE products SET quantity=quantity+? WHERE id=?",
                               (x["quantity"], x["product_id"]))
            self.c.execute("DELETE FROM debt_transactions WHERE invoice_id=?", (iid,))
            if inv["customer_id"]:
                self._rebalance(inv["customer_id"])
            self.c.execute("DELETE FROM financial_transactions WHERE reference_type='invoice' AND reference_id=?", (iid,))
            self.c.execute("DELETE FROM invoices WHERE id=?", (iid,))

    def export_json(self, path):
        data = {"app": "business_manager_app", "version": 1, "exported_at": now()}
        data.update({t: [dict(r) for r in self.rows(f"SELECT * FROM {t}")] for t in TABLES})
        Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def import_json(self, path):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if data.get("app") != "business_manager_app" or any(not isinstance(data.get(t), list) for t in TABLES):
            raise ValueError("ملف النسخة الاحتياطية غير صالح أو ناقص")
        with self.c:
            for t in reversed(TABLES):
                self.c.execute(f"DELETE FROM {t}")
            for t in TABLES:
                cols = {r["name"] for r in self.rows(f"PRAGMA table_info({t})")}
                for row in data[t]:
                    self._insert(t, **{k: v for k, v in row.items() if k in cols})
