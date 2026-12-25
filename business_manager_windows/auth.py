"""تسجيل الدخول والمستخدمون والصلاحيات."""
import hashlib, hmac, os, sys
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QShortcut
from PySide6.QtWidgets import *
import ui
from branding import logo, encode
from db import DB
from main import button, form, guard

ROLES = {"مدير": "manager", "كاشير": "cashier"}
CASHIER_PAGES = (2, 3)  # نقطة البيع والفواتير

def digest(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)

def init_users(db):
    with db.c:
        db.c.execute("CREATE TABLE IF NOT EXISTS users(name TEXT PRIMARY KEY, salt BLOB, hash BLOB, role TEXT)")

def set_user(db, name, password, role):
    name = name.strip()
    if not name or len(password) < 4:
        raise ValueError("اكتب اسماً وكلمة مرور من 4 خانات على الأقل")
    old = db.rows("SELECT role FROM users WHERE name=?", name)
    if old and old[0][0] == "manager" and role != "manager" and db.one("SELECT COUNT(*) FROM users WHERE role='manager'") == 1:
        raise ValueError("يجب أن يبقى مدير واحد على الأقل")
    salt = os.urandom(16)
    with db.c:
        db.c.execute("INSERT OR REPLACE INTO users VALUES(?,?,?,?)", (name, salt, digest(password, salt), role))

def check(db, name, password):
    r = db.rows("SELECT * FROM users WHERE name=?", name.strip())
    if r and hmac.compare_digest(r[0]["hash"], digest(password, r[0]["salt"])):
        return r[0]["name"], r[0]["role"]
    return None

def login(db):
    first = db.one("SELECT COUNT(*) FROM users") == 0
    while True:
        name, password = QLineEdit(), QLineEdit(echoMode=QLineEdit.Password)
        picture = QLabel(alignment=Qt.AlignCenter)
        picture.setPixmap(logo(db).scaled(110, 110, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        title = "إنشاء حساب المدير" if first else "تسجيل الدخول"
        if not form(title, [("", picture), ("اسم المستخدم", name), ("كلمة المرور", password)]):
            return None
        try:
            if first:
                set_user(db, name.text(), password.text(), "manager")
            user = check(db, name.text(), password.text())
            if user:
                return user
            raise ValueError("اسم المستخدم أو كلمة المرور غير صحيحة")
        except ValueError as e:
            QMessageBox.warning(None, "تنبيه", str(e))

class Secured(ui.Shell):
    def __init__(self, db, user):
        super().__init__(db)
        self.db, self.user, self.logged_out = db, user, False
        name, role = user
        side = self.findChild(QListWidget, "side")
        settings = self.app.widget(self.app.count() - 1).layout()
        extra = [button("إدارة المستخدمين", self.users), button("تغيير الشعار", self.change_logo)]
        for i, b in enumerate(extra):
            settings.insertWidget(settings.count() - 1 - i, b)

        box = QVBoxLayout()
        self.picture = QLabel(alignment=Qt.AlignCenter)
        who = QLabel(f"{name}\n{'مدير' if role == 'manager' else 'كاشير'}", alignment=Qt.AlignCenter)
        out = button("تسجيل الخروج", self.logout)
        panel = QWidget()
        panel.setFixedWidth(210)
        panel.setLayout(box)
        for w in (self.picture, side, who, out):
            box.addWidget(w)
        self.layout().insertWidget(0, panel)
        self.show_logo()

        if role != "manager":
            for i in range(side.count()):
                side.item(i).setHidden(i not in CASHIER_PAGES)
            self.app.currentChanged.connect(self.restrict)
            for s in self.app.findChildren(QShortcut):
                s.setEnabled(False)
            for b in self.app.findChildren(QPushButton):
                if b.text() == "حذف وإرجاع للمخزون":
                    b.hide()
            self.app.invoices.setColumnHidden(3, True)  # الربح
            self.app.discount.setEnabled(False)
            side.setCurrentRow(CASHIER_PAGES[0])

    def restrict(self, index):
        if index not in CASHIER_PAGES:
            self.app.setCurrentIndex(CASHIER_PAGES[0])

    def show_logo(self):
        pm = logo(self.db)
        self.picture.setPixmap(pm.scaled(90, 90, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.setWindowIcon(QIcon(pm))

    def change_logo(self):
        path, _ = QFileDialog.getOpenFileName(self, "اختر الشعار", "", "صور (*.png *.jpg *.jpeg)")
        if path:
            self.app.set_setting("logo", encode(path))
            self.show_logo()

    def users(self):
        names = [f"{r['name']} ({r['role']})" for r in self.db.rows("SELECT name, role FROM users")]
        name, password, role, action = QLineEdit(), QLineEdit(echoMode=QLineEdit.Password), QComboBox(), QComboBox()
        role.addItems(ROLES)
        role.setCurrentText("كاشير")
        action.addItems(["إضافة أو تعديل", "حذف"])
        if not form("المستخدمون", [("الحاليون", QLabel("\n".join(names))), ("العملية", action),
                                   ("الاسم", name), ("كلمة المرور", password), ("الدور", role)]):
            return
        if action.currentText() == "حذف":
            if name.text().strip() == self.user[0]:
                raise ValueError("لا يمكنك حذف حسابك الحالي")
            with self.db.c:
                self.db.c.execute("DELETE FROM users WHERE name=?", (name.text().strip(),))
        else:
            if name.text().strip() == self.user[0] and ROLES[role.currentText()] != "manager":
                raise ValueError("لا يمكنك تغيير دور حسابك الحالي")
            set_user(self.db, name.text(), password.text(), ROLES[role.currentText()])

    def logout(self):
        self.logged_out = True
        self.close()

def run():
    qt = QApplication(sys.argv)
    qt.setStyle("Fusion")
    qt.setLayoutDirection(Qt.RightToLeft)
    db = DB()
    init_users(db)
    qt.setStyleSheet(ui.style(db.setting("dark") == "1"))
    qt.setWindowIcon(QIcon(logo(db)))
    while user := login(db):
        win = Secured(db, user)
        win.showMaximized()
        qt.exec()
        if not win.logged_out:
            break
