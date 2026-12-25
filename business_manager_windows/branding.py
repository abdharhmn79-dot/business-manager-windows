"""شعار البرنامج: شعار افتراضي أو صورة يختارها المدير."""
from PySide6.QtCore import Qt, QByteArray, QBuffer, QIODevice
from PySide6.QtGui import QPixmap, QPainter, QColor, QFont

def default_logo(size=256):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#0d9488"))
    p.drawRoundedRect(0, 0, size, size, size * .22, size * .22)
    p.setBrush(QColor("white"))
    for i, h in enumerate((.25, .42, .60)):
        p.drawRoundedRect(int(size * (.2 + .22 * i)), int(size * (.8 - h)), int(size * .16), int(size * h), 8, 8)
    p.end()
    return pm

def logo(db):
    pm = QPixmap()
    data = db.setting("logo")
    if data and pm.loadFromData(QByteArray.fromBase64(data.encode())):
        return pm
    return default_logo()

def encode(path):
    pm = QPixmap(path)
    if pm.isNull():
        raise ValueError("تعذر قراءة الصورة")
    pm = pm.scaled(300, 300, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    raw = QByteArray()
    buf = QBuffer(raw)
    buf.open(QIODevice.WriteOnly)
    pm.save(buf, "PNG")
    return bytes(raw.toBase64()).decode()
