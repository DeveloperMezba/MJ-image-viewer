import sys
import os
import gc
import ctypes
import io
import re
import math
import hmac
import struct
import zlib
import hashlib
import secrets
import tempfile
import threading
import warnings
from pathlib import Path
from PIL import Image, ImageEnhance, ImageOps, ImageFile, UnidentifiedImageError
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidTag
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QTimer, QSettings, QRectF, QPointF
from PyQt6.QtGui import (
    QImage, QPixmap, QPainter, QPainterPath, QPen, QBrush, QColor, QFont, QPolygonF,
    QAction, QKeySequence, QIcon
)
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QFileDialog, QMessageBox, QGraphicsView, QGraphicsScene,
    QGraphicsPixmapItem, QDialog, QComboBox, QSlider, QInputDialog, QLineEdit,
    QCheckBox, QDialogButtonBox, QListWidget, QProgressBar, QToolButton
)

VERSION = '2.1.0'
EXTENSIONS = ('.mj', '.png', '.jpg', '.jpeg', '.webp', '.bmp', '.gif')
OUTPUT_EXTENSIONS = EXTENSIONS
IMAGE_FILTER = 'Images (*.mj *.png *.jpg *.jpeg *.webp *.bmp *.gif)'
EXPORT_FILTER = 'MJ image (*.mj);;PNG (*.png);;JPEG (*.jpg);;WebP (*.webp);;BMP (*.bmp);;GIF (*.gif)'
MAX_PIXELS = 40_000_000
MAX_BYTES = 160 * 1024 * 1024
LEGACY_MAGIC = b'MJFORMAT'
MAGIC = b'MJ2FMT\r\n'
PREFIX = struct.Struct('>8sBBBBIII16s12s')
HEADER_SIZE = PREFIX.size + 32
XOR_TABLE = bytes(value ^ 0x5A for value in range(256))
UNDO_LIMIT = 5
UNDO_BYTES = 200 * 1024 * 1024   # undo snapshots never hold more than ~200 MB
PREVIEW_MAX = 3072               # longest side of the on-screen preview bitmap
RECENT_LIMIT = 10
Image.MAX_IMAGE_PIXELS = MAX_PIXELS
ImageFile.LOAD_TRUNCATED_IMAGES = False
warnings.filterwarnings('error', category=Image.DecompressionBombWarning)


# ======================================================================
#  THEMES
# ======================================================================
THEMES = {
    'dark': dict(
        bg='#0f1217', panel='#161a21', panel2='#1d222b', hover='#272d39',
        line='#2a303b', line2='#3a4252', fg='#e7eaf0', dim='#8d96a7',
        accent='#22a455', accent_h='#2dbb64', view='#0b0d10', error='#ef6b6b'),
    'light': dict(
        bg='#f3f5f8', panel='#ffffff', panel2='#eef1f5', hover='#e1e6ed',
        line='#dde2ea', line2='#b9c1cd', fg='#1c2430', dim='#667085',
        accent='#1a7f37', accent_h='#17692f', view='#dfe3e9', error='#c0392b'),
}

STYLE_TEMPLATE = """
QWidget {
    color: @fg;
    font-family: 'Segoe UI', 'Inter', 'Roboto', 'Noto Sans', 'Helvetica Neue', sans-serif;
    font-size: 13px;
}
QMainWindow, QDialog { background-color: @bg; }
QDialog { border: 1px solid @line; }
QToolTip {
    background-color: @panel2; color: @fg; border: 1px solid @line2;
    padding: 4px 8px; border-radius: 4px;
}
QGraphicsView { border: none; }

/* ===== BUTTONS ===== */
QPushButton {
    background-color: @panel2; color: @fg; border: 1px solid @line;
    border-radius: 8px; padding: 6px 16px; font-weight: 500;
    min-height: 30px; min-width: 72px;
}
QPushButton:hover { background-color: @hover; border-color: @accent; }
QPushButton:pressed { background-color: @accent; border-color: @accent; color: #ffffff; }
QPushButton:focus { border: 1px solid @accent; }
QPushButton:disabled { background-color: @bg; color: @dim; border-color: @line; }

/* ===== TOOLBAR ===== */
QToolBar {
    background-color: @panel; border: none; border-bottom: 1px solid @line;
    spacing: 2px; padding: 4px 8px;
}
QToolBar::separator { background-color: @line; width: 1px; margin: 6px 6px; }
QToolButton {
    background-color: transparent; color: @fg; border: 1px solid transparent;
    border-radius: 8px; padding: 5px 9px; margin: 1px;
}
QToolButton:hover { background-color: @hover; }
QToolButton:pressed { background-color: @accent; color: #ffffff; }
QToolButton:disabled { color: @dim; }

/* ===== INPUTS ===== */
QLineEdit, QSpinBox {
    background-color: @panel; color: @fg; border: 1px solid @line2;
    border-radius: 8px; padding: 6px 10px;
    selection-background-color: @accent; selection-color: #ffffff;
}
QLineEdit:focus, QSpinBox:focus { border-color: @accent; }
QLineEdit:disabled, QSpinBox:disabled {
    background-color: @bg; color: @dim; border-color: @line;
}
QComboBox {
    background-color: @panel; color: @fg; border: 1px solid @line2;
    border-radius: 8px; padding: 4px 10px; min-height: 30px;
}
QComboBox:hover, QComboBox:focus { border-color: @accent; }
QComboBox:disabled { background-color: @bg; color: @dim; border-color: @line; }
QComboBox::drop-down { border: none; width: 26px; }
QComboBox::down-arrow { image: url(@arrow); width: 12px; height: 12px; }
QComboBox QAbstractItemView {
    background-color: @panel; color: @fg; border: 1px solid @line2;
    selection-background-color: @accent; selection-color: #ffffff; padding: 4px;
    outline: none;
}
QCheckBox { spacing: 8px; }
QCheckBox::indicator {
    width: 18px; height: 18px; border: 1px solid @line2;
    border-radius: 5px; background-color: @panel;
}
QCheckBox::indicator:hover { border-color: @accent; }
QCheckBox::indicator:checked { background-color: @accent; border-color: @accent; image: url(@check); }
QCheckBox::indicator:disabled { background-color: @bg; border-color: @line; }
QCheckBox:disabled { color: @dim; }

/* ===== SLIDERS ===== */
QSlider::groove:horizontal { height: 4px; background: @line2; border-radius: 2px; }
QSlider::sub-page:horizontal { background: @accent; border-radius: 2px; }
QSlider::add-page:horizontal { background: @line2; border-radius: 2px; }
QSlider::handle:horizontal {
    background: @accent; width: 16px; height: 16px; margin: -6px 0; border-radius: 8px;
}
QSlider::handle:horizontal:hover { background: @accent_h; }

/* ===== LISTS / PROGRESS ===== */
QListWidget {
    background-color: @panel; color: @fg; border: 1px solid @line;
    border-radius: 8px; padding: 6px; outline: none;
}
QListWidget::item { padding: 6px 10px; border-radius: 6px; }
QListWidget::item:selected { background-color: @accent; color: #ffffff; }
QListWidget::item:hover:!selected { background-color: @hover; }
QProgressBar {
    background-color: @panel; border: 1px solid @line; border-radius: 8px;
    text-align: center; color: @fg; min-height: 20px;
}
QProgressBar::chunk { background-color: @accent; border-radius: 7px; }

/* ===== MENUS ===== */
QMenuBar { background-color: @panel; color: @fg; border-bottom: 1px solid @line; padding: 2px 6px; }
QMenuBar::item { padding: 6px 12px; border-radius: 6px; background: transparent; }
QMenuBar::item:selected { background-color: @hover; }
QMenu {
    background-color: @panel; color: @fg; border: 1px solid @line2;
    border-radius: 8px; padding: 6px;
}
QMenu::item { padding: 6px 28px 6px 10px; border-radius: 6px; margin: 1px 0; }
QMenu::item:selected { background-color: @accent; color: #ffffff; }
QMenu::item:disabled { color: @dim; }
QMenu::separator { height: 1px; background: @line; margin: 4px 8px; }
QMenu::icon { margin-left: 6px; }

/* ===== STATUS BAR ===== */
QStatusBar { background-color: @panel; color: @dim; border-top: 1px solid @line; }
QStatusBar::item { border: none; }
QStatusBar QLabel { color: @dim; padding: 0 10px; }

/* ===== SCROLLBARS ===== */
QScrollBar:vertical { background: transparent; width: 12px; margin: 0; }
QScrollBar:horizontal { background: transparent; height: 12px; margin: 0; }
QScrollBar::handle:vertical { background: @line2; border-radius: 4px; min-height: 28px; margin: 2px; }
QScrollBar::handle:horizontal { background: @line2; border-radius: 4px; min-width: 28px; margin: 2px; }
QScrollBar::handle:hover { background: @dim; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; background: none; border: none; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }

QDialogButtonBox { padding: 6px; }
QDialogButtonBox QPushButton { min-width: 76px; }
"""


def asset_dir():
    path = Path(tempfile.gettempdir()) / 'mj_viewer_assets'
    path.mkdir(parents=True, exist_ok=True)
    return path


def ensure_assets(name):
    """Write the small PNGs (check mark, combo arrow) the stylesheet refers to."""
    colors = THEMES[name]
    folder = asset_dir()
    check = folder / f'check_{name}.png'
    arrow = folder / f'arrow_{name}.png'
    pm = QPixmap(36, 36)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(2, 2)
    pen = QPen(QColor('#ffffff'), 2.2)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.drawPolyline(QPolygonF([QPointF(4.5, 9.5), QPointF(7.5, 12.5), QPointF(13.5, 5.5)]))
    p.end()
    pm.save(str(check), 'PNG')
    pm = QPixmap(36, 36)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(2, 2)
    pen = QPen(QColor(colors['dim']), 2.0)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.drawPolyline(QPolygonF([QPointF(4, 6.5), QPointF(9, 11.5), QPointF(14, 6.5)]))
    p.end()
    pm.save(str(arrow), 'PNG')
    return check.as_posix(), arrow.as_posix()


def build_style(name):
    colors = dict(THEMES[name])
    colors['check'], colors['arrow'] = ensure_assets(name)
    style = STYLE_TEMPLATE
    for key in sorted(colors, key=len, reverse=True):
        style = style.replace('@' + key, colors[key])
    return style


# ======================================================================
#  ICONS (drawn in code so they follow the theme colour; no external files)
# ======================================================================
def _poly(p, *points):
    p.drawPolyline(QPolygonF([QPointF(x, y) for x, y in points]))


def _icon_open(p, c):
    path = QPainterPath()
    path.moveTo(3, 7); path.lineTo(9, 7); path.lineTo(11, 9.5); path.lineTo(21, 9.5)
    path.lineTo(21, 19); path.lineTo(3, 19); path.closeSubpath()
    p.drawPath(path)


def _icon_folder(p, c):
    for x, y in ((4, 4), (13, 4), (4, 13), (13, 13)):
        p.drawRoundedRect(QRectF(x, y, 7, 7), 1.5, 1.5)


def _icon_prev(p, c):
    _poly(p, (15, 5), (8, 12), (15, 19))


def _icon_next(p, c):
    _poly(p, (9, 5), (16, 12), (9, 19))


def _icon_rotate(p, c):
    p.drawArc(QRectF(4, 4, 16, 16), 30 * 16, 290 * 16)
    _poly(p, (19.5, 3), (19.5, 8.2), (14.3, 8.2))


def _icon_rotate_left(p, c):
    p.translate(24, 0)
    p.scale(-1, 1)
    _icon_rotate(p, c)


def _icon_undo(p, c):
    _poly(p, (9, 4), (4, 9), (9, 14))
    path = QPainterPath()
    path.moveTo(4, 9); path.lineTo(15, 9)
    path.arcTo(QRectF(10, 9, 10, 10), 90, -180)
    path.lineTo(11, 19)
    p.drawPath(path)


def _icon_edit(p, c):
    for x, knob in ((6, 15), (12, 8), (18, 13)):
        p.drawLine(QPointF(x, 4), QPointF(x, 20))
        p.setBrush(QBrush(c))
        p.drawEllipse(QPointF(x, knob), 2.4, 2.4)
        p.setBrush(Qt.BrushStyle.NoBrush)


def _icon_save(p, c):
    p.drawRoundedRect(QRectF(4, 4, 16, 16), 2, 2)
    p.drawRect(QRectF(8, 4, 8, 5))
    p.drawRect(QRectF(7, 13, 10, 7))


def _icon_saveas(p, c):
    p.drawRoundedRect(QRectF(3, 4, 14, 14), 2, 2)
    p.drawRect(QRectF(6.5, 4, 7, 4))
    p.drawLine(QPointF(17, 15), QPointF(22, 15))
    p.drawLine(QPointF(19.5, 12.5), QPointF(19.5, 17.5))


def _icon_fit(p, c):
    _poly(p, (4, 9), (4, 4), (9, 4)); _poly(p, (15, 4), (20, 4), (20, 9))
    _poly(p, (20, 15), (20, 20), (15, 20)); _poly(p, (9, 20), (4, 20), (4, 15))


def _icon_zoom_in(p, c):
    p.drawEllipse(QPointF(10, 10), 6, 6)
    p.drawLine(QPointF(14.5, 14.5), QPointF(20, 20))
    p.drawLine(QPointF(7.5, 10), QPointF(12.5, 10))
    p.drawLine(QPointF(10, 7.5), QPointF(10, 12.5))


def _icon_zoom_out(p, c):
    p.drawEllipse(QPointF(10, 10), 6, 6)
    p.drawLine(QPointF(14.5, 14.5), QPointF(20, 20))
    p.drawLine(QPointF(7.5, 10), QPointF(12.5, 10))


def _icon_actual(p, c):
    p.drawRoundedRect(QRectF(2.5, 5.5, 19, 13), 2.5, 2.5)
    font = QFont()
    font.setPixelSize(9)
    font.setBold(True)
    p.setFont(font)
    p.drawText(QRectF(2.5, 5.5, 19, 13), Qt.AlignmentFlag.AlignCenter, '1:1')


def _icon_play(p, c):
    p.setBrush(QBrush(c))
    p.drawPolygon(QPolygonF([QPointF(8, 5), QPointF(19, 12), QPointF(8, 19)]))


def _icon_convert(p, c):
    p.drawLine(QPointF(4, 8), QPointF(19, 8)); _poly(p, (15, 4), (19, 8), (15, 12))
    p.drawLine(QPointF(20, 16), QPointF(5, 16)); _poly(p, (9, 12), (5, 16), (9, 20))


def _icon_info(p, c):
    p.drawEllipse(QPointF(12, 12), 9, 9)
    p.drawLine(QPointF(12, 11), QPointF(12, 17))
    p.drawPoint(QPointF(12, 7.6))


def _icon_theme(p, c):
    p.drawEllipse(QPointF(12, 12), 8.5, 8.5)
    p.setBrush(QBrush(c))
    p.drawPie(QRectF(3.5, 3.5, 17, 17), 90 * 16, 180 * 16)


def _icon_copy(p, c):
    p.drawRoundedRect(QRectF(8, 8, 12, 12), 2, 2)
    path = QPainterPath()
    path.moveTo(16, 8); path.lineTo(16, 5); path.lineTo(5, 5); path.lineTo(5, 16); path.lineTo(8, 16)
    p.drawPath(path)


ICON_PAINTERS = {
    'open': _icon_open, 'folder': _icon_folder, 'prev': _icon_prev, 'next': _icon_next,
    'rotate': _icon_rotate, 'rotate_left': _icon_rotate_left, 'undo': _icon_undo,
    'edit': _icon_edit, 'save': _icon_save, 'saveas': _icon_saveas, 'fit': _icon_fit,
    'zoom_in': _icon_zoom_in, 'zoom_out': _icon_zoom_out, 'actual': _icon_actual,
    'play': _icon_play, 'convert': _icon_convert, 'info': _icon_info,
    'theme': _icon_theme, 'copy': _icon_copy, 'fullscreen': _icon_fit,
}


def make_icon(name, color, size=48):
    painter_fn = ICON_PAINTERS[name]
    normal = QPixmap(size, size)
    normal.fill(Qt.GlobalColor.transparent)
    disabled = QPixmap(size, size)
    disabled.fill(Qt.GlobalColor.transparent)
    icon = QIcon()
    for target, tint, mode in ((normal, QColor(color), QIcon.Mode.Normal),
                               (disabled, QColor(color), QIcon.Mode.Disabled)):
        p = QPainter(target)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if mode == QIcon.Mode.Disabled:
            p.setOpacity(0.35)
        p.scale(size / 24, size / 24)
        pen = QPen(tint, 1.9)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        painter_fn(p, tint)
        p.end()
        icon.addPixmap(target, mode)
    return icon


def app_icon():
    size = 128
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QBrush(QColor('#1f9d4d')))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(QRectF(6, 6, 116, 116), 26, 26)
    p.setPen(QPen(QColor('#ffffff')))
    font = QFont()
    font.setPixelSize(54)
    font.setBold(True)
    p.setFont(font)
    p.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, 'MJ')
    p.end()
    return QIcon(pm)


class MJError(ValueError):
    pass


class PasswordRequired(MJError):
    pass


class WrongPassword(MJError):
    pass


def check_size(width, height):
    if not (0 < width <= 16383 and 0 < height <= 16383):
        raise MJError('Dimensions exceed the supported 16383-pixel side limit.')
    if width * height > MAX_PIXELS:
        raise MJError('Image exceeds the 40-megapixel safety limit.')


def read_bounded(path):
    with open(path, 'rb') as stream:
        if os.fstat(stream.fileno()).st_size > MAX_BYTES:
            raise MJError('Input exceeds the 160 MiB file limit.')
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise MJError('Input exceeds the file limit.')
    return data


def fingerprint(path):
    try:
        st = os.stat(path)
        return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns)
    except FileNotFoundError:
        return None


def atomic_blob(path, data, overwrite=False, expected=None, backup=True):
    path = Path(os.path.abspath(path))
    if path.is_symlink():
        raise MJError('Refusing to overwrite a symbolic link. Choose another path.')
    if not path.parent.is_dir():
        raise MJError('The destination folder does not exist.')
    if overwrite and fingerprint(path) != expected:
        raise MJError('Destination changed since confirmation; save again.')
    backup_path = None
    if overwrite and expected is not None and backup:
        backup_path = str(path) + '.bak-' + secrets.token_hex(6)
        atomic_blob(backup_path, read_bounded(path), backup=False)
    fd, temp = tempfile.mkstemp(prefix='.mj-', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        # mkstemp creates 0600 files; keep the original permissions on overwrite,
        # otherwise use normal umask-based permissions.
        try:
            if overwrite and path.exists():
                os.chmod(temp, os.stat(path).st_mode & 0o7777)
            else:
                mask = os.umask(0)
                os.umask(mask)
                os.chmod(temp, 0o666 & ~mask)
        except OSError:
            pass
        if overwrite:
            if fingerprint(path) != expected:
                raise MJError('Destination changed during save; replacement cancelled.')
            os.replace(temp, path)
        else:
            try:
                os.link(temp, path)
            except FileExistsError:
                raise
            except OSError:
                # Filesystems without hard links (FAT/exFAT, some network shares):
                # fall back to an exclusive create, which still never overwrites.
                handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0), 0o666)
                try:
                    with os.fdopen(handle, 'wb') as stream:
                        stream.write(data)
                        stream.flush()
                        os.fsync(stream.fileno())
                except BaseException:
                    try:
                        os.unlink(path)
                    except OSError:
                        pass
                    raise
        if os.name == 'posix':
            try:
                directory = os.open(path.parent, os.O_RDONLY)
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
            except OSError:
                pass
    finally:
        try:
            os.unlink(temp)
        except FileNotFoundError:
            pass
    return backup_path


def derive_key(password, salt):
    if not password:
        raise PasswordRequired('This MJ image needs a password.')
    return Scrypt(salt=salt, length=32, n=2**15, r=8, p=1).derive(password.encode('utf-8'))


def normalize(image):
    alpha = 'A' in image.getbands() or 'transparency' in image.info
    target = 'RGBA' if alpha else 'RGB'
    result = image if image.mode == target else image.convert(target)
    result.info.clear()
    return result


def webp_bytes(image):
    output = io.BytesIO()
    image.save(output, format='WEBP', lossless=True, quality=100, method=4, exact=True)
    return output.getvalue()


def open_webp(data, width, height, channels=None):
    if data[:4] != b'RIFF' or data[8:12] != b'WEBP':
        raise MJError('MJ payload is not WebP.')
    if len(data) < 12 or int.from_bytes(data[4:8], 'little') + 8 != len(data):
        raise MJError('Invalid WebP length or trailing data.')
    with Image.open(io.BytesIO(data)) as image:
        if image.format != 'WEBP' or image.size != (width, height):
            raise MJError('Payload dimensions do not match the MJ header.')
        if getattr(image, 'n_frames', 1) != 1:
            raise MJError('Animated MJ payloads are not supported.')
        check_size(*image.size)
        image.load()
        return image.convert('RGBA' if channels == 4 else 'RGB')


def decode_mj_bytes(data, password=None):
    if len(data) > MAX_BYTES:
        raise MJError('MJ file exceeds the size limit.')
    if data[:8] == LEGACY_MAGIC:
        if len(data) < 17:
            raise MJError('Truncated legacy MJ file.')
        _, width, height = struct.unpack('>8sII', data[:16])
        check_size(width, height)
        payload = data[16:].translate(XOR_TABLE)
        if payload[:4] == b'RIFF' and payload[8:12] == b'WEBP':
            image = open_webp(payload, width, height)
            encoding = 'legacy WebP'
        else:
            expected = width * height * 3
            raw = None
            try:
                decoder = zlib.decompressobj()
                candidate = decoder.decompress(payload, expected + 1)
                if (len(candidate) == expected and decoder.eof
                        and not decoder.unused_data and not decoder.unconsumed_tail):
                    raw = candidate
            except zlib.error:
                pass
            if raw is not None:
                encoding = 'legacy zlib RGB'
            elif len(payload) == expected:
                raw = payload
                encoding = 'legacy raw RGB'
            else:
                raise MJError('Damaged or unsupported legacy MJ payload.')
            image = Image.frombytes('RGB', (width, height), raw)
        return image, {'format': encoding, 'encrypted': False, 'frames': 1}
    if len(data) < HEADER_SIZE or data[:8] != MAGIC:
        raise MJError('Not a recognized MJ file.')
    prefix = data[:PREFIX.size]
    magic, version, flags, codec, channels, width, height, length, salt, nonce = PREFIX.unpack(prefix)
    if version != 2 or flags not in (0, 1) or codec != 1 or channels not in (3, 4):
        raise MJError('Unsupported MJ version, flags, codec or color mode.')
    check_size(width, height)
    if not length or length > MAX_BYTES - HEADER_SIZE or len(data) != HEADER_SIZE + length:
        raise MJError('MJ payload length mismatch; file is truncated or has trailing data.')
    digest = data[PREFIX.size:HEADER_SIZE]
    payload = data[HEADER_SIZE:]
    if not hmac.compare_digest(digest, hashlib.sha256(prefix + payload).digest()):
        raise MJError('MJ integrity check failed. Restore a backup; do not overwrite this file.')
    if flags == 1:
        if length < 16:
            raise MJError('Truncated encrypted payload.')
        key = derive_key(password, salt)
        try:
            payload = AESGCM(key).decrypt(nonce, payload, prefix)
        except InvalidTag as exc:
            raise WrongPassword('Wrong password or tampered encrypted MJ file.') from exc
    elif salt != bytes(16) or nonce != bytes(12):
        raise MJError('Invalid unencrypted MJ header.')
    image = open_webp(payload, width, height, channels)
    return image, {'format': 'MJ2 / lossless WebP', 'encrypted': bool(flags), 'frames': 1}


def encode_mj_bytes(image, password=None, legacy=False):
    check_size(*image.size)
    image = normalize(image)
    if legacy:
        if password:
            raise MJError('Legacy MJ cannot use password encryption.')
        payload = webp_bytes(image.convert('RGB'))
        result = struct.pack('>8sII', LEGACY_MAGIC, *image.size) + payload.translate(XOR_TABLE)
    else:
        payload = webp_bytes(image)
        encrypted = bool(password)
        salt = secrets.token_bytes(16) if encrypted else bytes(16)
        nonce = secrets.token_bytes(12) if encrypted else bytes(12)
        length = len(payload) + (16 if encrypted else 0)
        prefix = PREFIX.pack(MAGIC, 2, int(encrypted), 1, len(image.getbands()),
                             *image.size, length, salt, nonce)
        if encrypted:
            payload = AESGCM(derive_key(password, salt)).encrypt(nonce, payload, prefix)
        result = prefix + hashlib.sha256(prefix + payload).digest() + payload
    if len(result) > MAX_BYTES:
        raise MJError('Encoded file exceeds the 160 MiB limit.')
    return result


def load_image(path, password=None):
    if not path:
        raise MJError('No file path provided.')
    with open(path, 'rb') as stream:
        if os.fstat(stream.fileno()).st_size > MAX_BYTES:
            raise MJError('Input exceeds the 160 MiB file limit.')
        magic = stream.read(8)
    if magic in (MAGIC, LEGACY_MAGIC) or Path(path).suffix.lower() == '.mj':
        return decode_mj_bytes(read_bounded(path), password)
    try:
        source = Image.open(path)
        check_size(*source.size)
        frames = getattr(source, 'n_frames', 1)
        fmt = source.format or 'Image'
        source.seek(0)
        source.load()
        if source.getexif().get(0x0112, 1) not in (0, 1):
            image = ImageOps.exif_transpose(source)
        else:
            image = source
        image = normalize(image)
        if image is source and frames > 1:
            image = source.copy()
        if image is not source:
            source.close()
    except UnidentifiedImageError as exc:
        raise MJError('This file is not a supported or readable image.') from exc
    except (OSError, SyntaxError, ValueError) as exc:
        if isinstance(exc, MJError):
            raise
        raise MJError('The image is damaged or incomplete: ' + str(exc)) from exc
    return image, {'format': fmt, 'encrypted': False, 'frames': frames}


def load_for_view(path, password=None):
    """Runs in the worker thread: decode AND build the screen bitmap, so the UI never stalls."""
    image, info = load_image(path, password)
    return image, info, preview_qimage(image)


def flatten(image):
    rgba = image.convert('RGBA')
    background = Image.new('RGBA', image.size, 'white')
    return Image.alpha_composite(background, rgba).convert('RGB')


def encode_output(image, path, password=None, legacy=False):
    if not path:
        raise MJError('No output path provided.')
    ext = Path(path).suffix.lower()
    if ext == '.mj':
        return encode_mj_bytes(image, password, legacy)
    fmt = {'.jpg': 'JPEG', '.jpeg': 'JPEG', '.png': 'PNG', '.webp': 'WEBP',
           '.bmp': 'BMP', '.gif': 'GIF'}.get(ext)
    if not fmt:
        raise MJError('Unsupported output extension.')
    if password:
        raise MJError('Only MJ2 output supports password protection.')
    image = normalize(image)
    if fmt in ('JPEG', 'BMP', 'GIF'):
        image = flatten(image)
    output = io.BytesIO()
    kwargs = {'quality': 95} if fmt == 'JPEG' else {}
    if fmt == 'WEBP':
        kwargs = {'lossless': True, 'exact': True, 'method': 4}
    image.save(output, format=fmt, **kwargs)
    data = output.getvalue()
    if len(data) > MAX_BYTES:
        raise MJError('Output exceeds the 160 MiB limit.')
    return data


def scaled_copy(image, maximum):
    width, height = image.size
    scale = min(1.0, maximum[0] / width, maximum[1] / height)
    if scale >= 1.0:
        return image.copy()
    size = (max(1, round(width * scale)), max(1, round(height * scale)))
    return image.resize(size, Image.Resampling.LANCZOS, reducing_gap=2.0)


def preview_qimage(image, maximum=(PREVIEW_MAX, PREVIEW_MAX)):
    width, height = image.size
    scale = min(1.0, maximum[0] / width, maximum[1] / height)
    preview = image if scale >= 1.0 else scaled_copy(image, maximum)
    if preview.mode not in ('RGB', 'RGBA'):
        preview = preview.convert('RGBA')
    rgba = preview.mode == 'RGBA'
    data = preview.tobytes()
    qimage = QImage(data, preview.width, preview.height, preview.width * (4 if rgba else 3),
                    QImage.Format.Format_RGBA8888 if rgba else QImage.Format.Format_RGB888)
    qimage.keepalive = data   # QImage does not own the buffer; no second copy needed
    return qimage


def display_pixmap(image, maximum=(PREVIEW_MAX, PREVIEW_MAX)):
    return QPixmap.fromImage(preview_qimage(image, maximum))


_LIBC = None


def release_memory():
    """Give freed image buffers back to the OS (Python/glibc keep them otherwise)."""
    global _LIBC
    gc.collect()
    if sys.platform.startswith('linux'):
        try:
            if _LIBC is None:
                _LIBC = ctypes.CDLL('libc.so.6')
            _LIBC.malloc_trim(0)
        except Exception:
            pass


def image_bytes(image):
    return image.width * image.height * len(image.getbands())


class Worker(QThread):
    result = pyqtSignal(object)
    failed = pyqtSignal(str, str)

    def __init__(self, function, parent=None):
        super().__init__(parent)
        self.function = function

    def run(self):
        try:
            self.result.emit(self.function())
        except Exception as exc:
            self.failed.emit(type(exc).__name__, str(exc))
        finally:
            self.function = None


class ImageView(QGraphicsView):
    viewChanged = pyqtSignal()
    filesDropped = pyqtSignal(list)
    doubleClicked = pyqtSignal()

    def __init__(self, scene, parent=None):
        super().__init__(scene, parent)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.setAcceptDrops(True)
        self.fit_mode = True
        self.setBackgroundBrush(Qt.GlobalColor.black)
        self.hint = QLabel('Drop an image or folder here\nor press Ctrl+O to open', self.viewport())
        self.hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hint.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hint.setStyleSheet('font-size: 18px; background: transparent;')

    def set_background(self, color, hint_color):
        self.setBackgroundBrush(QBrush(QColor(color)))
        self.hint.setStyleSheet(f'font-size: 18px; background: transparent; color: {hint_color};')

    def fit_image(self):
        bounds = self.scene().itemsBoundingRect()
        if bounds.isEmpty():
            return
        self.resetTransform()
        self.setSceneRect(bounds)
        self.fitInView(bounds, Qt.AspectRatioMode.KeepAspectRatio)
        self.centerOn(bounds.center())
        self.fit_mode = True
        self.viewChanged.emit()

    def set_scale(self, target):
        """Absolute zoom (1.0 = one scene pixel per screen pixel)."""
        if self.scene().itemsBoundingRect().isEmpty():
            return
        target = min(64.0, max(0.001, target))
        self.resetTransform()
        self.scale(target, target)
        self.centerOn(self.scene().itemsBoundingRect().center())
        self.fit_mode = False
        self.viewChanged.emit()

    def zoom(self, factor):
        scale = abs(self.transform().m11())
        target = min(64.0, max(0.001, scale * factor))
        if scale:
            self.scale(target / scale, target / scale)
        self.fit_mode = False
        self.viewChanged.emit()

    def wheelEvent(self, event):
        delta = event.angleDelta().y() or event.pixelDelta().y()
        if delta and not self.scene().itemsBoundingRect().isEmpty():
            self.zoom(1.15 if delta > 0 else 1 / 1.15)
            event.accept()
        else:
            super().wheelEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.doubleClicked.emit()
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.hint.setGeometry(self.viewport().rect())
        if self.fit_mode:
            QTimer.singleShot(0, self.refit_if_needed)

    def refit_if_needed(self):
        if self.fit_mode:
            self.fit_image()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
            event.acceptProposedAction()
            if paths:
                self.filesDropped.emit(paths)
        else:
            super().dropEvent(event)


def apply_edits(image, operations, brightness, contrast, preview=False):
    for operation in operations:
        kind, value = operation
        if kind == 'rotate':
            image = image.transpose(Image.Transpose.ROTATE_270)
        elif kind == 'mirror':
            image = ImageOps.mirror(image)
        elif kind == 'flip':
            image = ImageOps.flip(image)
        elif kind == 'crop':
            width, height = image.size
            if width / height > value:
                crop_width = max(1, int(height * value))
                left = (width - crop_width) // 2
                image = image.crop((left, 0, left + crop_width, height))
            else:
                crop_height = max(1, int(width / value))
                top = (height - crop_height) // 2
                image = image.crop((0, top, width, top + crop_height))
        elif kind in ('gray', 'invert'):
            alpha_band = image.getchannel('A') if image.mode == 'RGBA' else None
            color = image.convert('RGB')
            color = ImageOps.grayscale(color).convert('RGB') if kind == 'gray' else ImageOps.invert(color)
            if alpha_band is not None:
                color.putalpha(alpha_band)
            image = color
        elif kind == 'resize':
            target_width, source_width = value
            width = max(1, round(image.width * target_width / source_width)) if preview else target_width
            height = max(1, round(image.height * width / image.width))
            check_size(width, height)
            image = image.resize((width, height), Image.Resampling.LANCZOS)
    if brightness == 100 and contrast == 100:
        return image if image.mode in ('RGB', 'RGBA') else image.convert('RGB')
    alpha = image.getchannel('A') if image.mode == 'RGBA' else None
    rgb = image.convert('RGB')
    if brightness != 100:
        rgb = ImageEnhance.Brightness(rgb).enhance(brightness / 100)
    if contrast != 100:
        rgb = ImageEnhance.Contrast(rgb).enhance(contrast / 100)
    if alpha is not None:
        rgb.putalpha(alpha)
    return rgb


class Editor(QDialog):
    def __init__(self, image, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Edit Image — Changes stay in memory until saved')
        self.resize(860, 650)
        self.operations = []
        self.original_size = image.size
        self.preview_source = scaled_copy(image, (650, 430))
        layout = QVBoxLayout(self)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(330)
        layout.addWidget(self.preview, 1)
        row = QHBoxLayout()
        for label, kind in [('Rotate right', 'rotate'), ('Mirror', 'mirror'), ('Flip', 'flip'),
                            ('Grayscale', 'gray'), ('Invert', 'invert')]:
            button = QPushButton(label)
            button.clicked.connect(lambda checked=False, k=kind: self.add_operation(k, None))
            row.addWidget(button)
        undo = QPushButton('Undo transform')
        undo.clicked.connect(self.undo)
        row.addWidget(undo)
        layout.addLayout(row)
        row = QHBoxLayout()
        self.ratio = QComboBox()
        for title, value in [('1:1', 1.0), ('16:9', 16/9), ('4:3', 4/3), ('3:4', 3/4), ('9:16', 9/16)]:
            self.ratio.addItem(title, value)
        row.addWidget(self.ratio)
        crop = QPushButton('Center crop')
        crop.clicked.connect(lambda: self.add_operation('crop', self.ratio.currentData()))
        row.addWidget(crop)
        resize = QPushButton('Resize width…')
        resize.clicked.connect(self.resize_image)
        row.addWidget(resize)
        reset = QPushButton('Reset all')
        reset.clicked.connect(self.reset)
        row.addWidget(reset)
        layout.addLayout(row)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.refresh)
        self.brightness = QSlider(Qt.Orientation.Horizontal)
        self.contrast = QSlider(Qt.Orientation.Horizontal)
        for label, slider in [('Brightness', self.brightness), ('Contrast', self.contrast)]:
            caption = QLabel(f'{label}: 100%')
            layout.addWidget(caption)
            slider.setRange(0, 200)
            slider.setValue(100)
            slider.valueChanged.connect(lambda value, c=caption, t=label: c.setText(f'{t}: {value}%'))
            slider.valueChanged.connect(lambda _: self.timer.start(75))
            layout.addWidget(slider)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.refresh()

    def has_changes(self):
        return bool(self.operations) or self.brightness.value() != 100 or self.contrast.value() != 100

    def dimensions(self):
        width, height = self.original_size
        for kind, value in self.operations:
            if kind == 'rotate':
                width, height = height, width
            elif kind == 'crop':
                if width / height > value:
                    width = max(1, int(height * value))
                else:
                    height = max(1, int(width / value))
            elif kind == 'resize':
                target, _ = value
                height = max(1, round(height * target / width))
                width = target
        return width, height

    def resize_image(self):
        width, height = self.dimensions()
        maximum = min(16383, int(16383 * width / height),
                      int(math.sqrt(MAX_PIXELS * width / height)))
        value, ok = QInputDialog.getInt(self, 'Resize', 'New width (aspect ratio preserved):',
                                        min(width, maximum), 1, max(1, maximum))
        if ok:
            try:
                check_size(value, max(1, round(height * value / width)))
                self.add_operation('resize', (value, width))
            except MJError as exc:
                QMessageBox.warning(self, 'Resize', str(exc))

    def add_operation(self, kind, value):
        if len(self.operations) >= 100:
            QMessageBox.information(self, 'Editor', 'Apply these edits before adding more transforms.')
            return
        self.operations.append((kind, value))
        self.refresh()

    def undo(self):
        if self.operations:
            self.operations.pop()
            self.refresh()

    def reset(self):
        self.operations.clear()
        self.brightness.setValue(100)
        self.contrast.setValue(100)
        self.refresh()

    def refresh(self):
        operations = [op for op in self.operations if op[0] != 'resize']
        image = apply_edits(self.preview_source, operations,
                            self.brightness.value(), self.contrast.value(), True)
        self.preview.setPixmap(display_pixmap(image, (650, 430)))
        self.setWindowTitle('Edit Image — {} × {} — Preview'.format(*self.dimensions()))


class MJOptions(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('MJ Output Options')
        self.setMinimumWidth(440)
        layout = QVBoxLayout(self)
        self.legacy = QCheckBox('Legacy MJ (RGB only; no integrity or encryption)')
        self.protect = QCheckBox('Password-encrypt with AES-256-GCM')
        layout.addWidget(self.legacy)
        layout.addWidget(self.protect)
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText('New password (at least 12 characters)')
        self.confirm = QLineEdit()
        self.confirm.setEchoMode(QLineEdit.EchoMode.Password)
        self.confirm.setPlaceholderText('Repeat password')
        layout.addWidget(self.password)
        layout.addWidget(self.confirm)
        note = QLabel('MJ2 detects corruption. Password encryption also detects tampering.\n'
                      'There is no password recovery. Legacy readers cannot open MJ2.\n'
                      'Backups retain the original file and its original protection.')
        note.setWordWrap(True)
        layout.addWidget(note)
        self.legacy.toggled.connect(self.update_fields)
        self.protect.toggled.connect(self.update_fields)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.validate)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.update_fields()

    def update_fields(self, *_):
        if self.legacy.isChecked():
            self.protect.setChecked(False)
        self.protect.setEnabled(not self.legacy.isChecked())
        enabled = self.protect.isChecked()
        self.password.setEnabled(enabled)
        self.confirm.setEnabled(enabled)

    def validate(self):
        if self.protect.isChecked():
            if len(self.password.text()) < 12 or self.password.text() != self.confirm.text():
                QMessageBox.warning(self, 'Password', 'Use at least 12 characters and match both entries.')
                return
        self.accept()

    def values(self):
        return (self.password.text() if self.protect.isChecked() else None, self.legacy.isChecked())


class BatchWorker(QThread):
    progress = pyqtSignal(int, str)
    completed = pyqtSignal(int, int, bool)

    def __init__(self, files, folder, extension, password, legacy, parent=None):
        super().__init__(parent)
        self.files = files
        self.folder = folder
        self.extension = extension
        self.password = password
        self.legacy = legacy
        self.cancelled = threading.Event()

    def run(self):
        successes = 0
        failures = 0
        try:
            for index, path in enumerate(self.files):
                if self.cancelled.is_set():
                    break
                try:
                    image, info = load_image(path)
                    if info['frames'] > 1:
                        raise MJError('Animated input skipped to avoid losing frames.')
                    data = encode_output(image, 'image' + self.extension, self.password, self.legacy)
                    if self.cancelled.is_set():
                        break
                    for attempt in range(1000):
                        suffix = '' if attempt == 0 else '_' + str(attempt)
                        output = Path(self.folder) / (Path(path).stem + '_converted' + suffix + self.extension)
                        try:
                            atomic_blob(output, data, backup=False)
                            break
                        except FileExistsError:
                            continue
                    else:
                        raise MJError('Could not find an unused output name.')
                    successes += 1
                    message = 'Saved: ' + output.name
                except Exception as exc:
                    failures += 1
                    message = Path(path).name + ': ' + str(exc)
                self.progress.emit(index + 1, message)
        finally:
            self.password = None
            self.completed.emit(successes, failures, self.cancelled.is_set())


class Converter(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Batch Conversion — Originals are never replaced')
        self.resize(650, 500)
        self.files = []
        self.worker = None
        self.running = False
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel('Encrypted inputs and animated images are skipped.\n'
                                'JPEG/BMP/GIF flatten transparency onto white. Metadata is removed.'))
        self.choose = QPushButton('Choose images…')
        self.choose.clicked.connect(self.browse)
        layout.addWidget(self.choose)
        self.log = QListWidget()
        layout.addWidget(self.log)
        self.target = QComboBox()
        self.target.addItems(['.mj', '.png', '.jpg', '.webp', '.bmp', '.gif'])
        layout.addWidget(self.target)
        self.progress = QProgressBar()
        layout.addWidget(self.progress)
        self.start_button = QPushButton('Choose destination and convert')
        self.start_button.clicked.connect(self.start)
        layout.addWidget(self.start_button)
        self.cancel = QPushButton('Cancel after current operation')
        self.cancel.setEnabled(False)
        self.cancel.clicked.connect(self.cancel_work)
        layout.addWidget(self.cancel)

    def browse(self):
        files, _ = QFileDialog.getOpenFileNames(self, 'Choose inputs', '', IMAGE_FILTER)
        if files:
            self.files = files
            self.log.clear()
            self.log.addItems(files)

    def start(self):
        if not self.files:
            QMessageBox.information(self, 'Batch conversion', 'Choose images first.')
            return
        folder = QFileDialog.getExistingDirectory(self, 'Output folder')
        if not folder:
            return
        password, legacy = None, False
        if self.target.currentText() == '.mj':
            options = MJOptions(self)
            if not options.exec():
                return
            password, legacy = options.values()
        self.running = True
        self.choose.setEnabled(False)
        self.target.setEnabled(False)
        self.start_button.setEnabled(False)
        self.cancel.setEnabled(True)
        self.progress.setRange(0, len(self.files))
        self.progress.setValue(0)
        self.log.clear()
        self.worker = BatchWorker(list(self.files), folder, self.target.currentText(), password, legacy, self)
        self.worker.progress.connect(self.on_progress)
        self.worker.completed.connect(self.on_completed)
        self.worker.finished.connect(self.on_finished)
        self.worker.start()

    def on_progress(self, value, message):
        self.progress.setValue(value)
        self.log.addItem(message)
        self.log.scrollToBottom()

    def on_completed(self, successes, failures, cancelled):
        self.log.addItem(f'Done: {successes} saved; {failures} skipped/failed; cancelled: {cancelled}.')

    def on_finished(self):
        self.running = False
        self.choose.setEnabled(True)
        self.target.setEnabled(True)
        self.start_button.setEnabled(True)
        self.cancel.setEnabled(False)
        self.worker.deleteLater()
        self.worker = None

    def cancel_work(self):
        if self.worker:
            self.worker.cancelled.set()
            self.cancel.setEnabled(False)

    def reject(self):
        if self.running:
            self.cancel_work()
            return
        super().reject()

    def closeEvent(self, event):
        if self.running:
            self.cancel_work()
            event.ignore()
        else:
            event.accept()




def natural_key(path):
    name = Path(path).name
    return [int(token) if token.isdigit() else token.lower() for token in re.split(r'(\d+)', name)]


def human_size(count):
    value = float(count)
    for unit in ('B', 'KB', 'MB', 'GB'):
        if value < 1024 or unit == 'GB':
            return f'{value:.0f} {unit}' if unit == 'B' else f'{value:.1f} {unit}'
        value /= 1024


class MJApp(QMainWindow):
    TOOLBAR_ICON_ONLY = ('Prev', 'Next', 'Rotate', 'Rotate left', 'Undo', 'Zoom +', 'Zoom −', 'Actual size',
                         'Slideshow')

    def __init__(self, initial_file=None):
        super().__init__()
        self.image = None
        self.path = None
        self.info = {}
        self.source_stamp = None
        self.dirty = False
        self.undo_stack = []
        self.files = []
        self.index = -1
        self.busy = False
        self.worker = None
        self.failure_context = None
        self.pending_job = None
        self.preview_pixmap = None
        self.full_active = False
        self.full_worker = None
        self.zoom_mode = Qt.TransformationMode.SmoothTransformation
        self.trim_timer = QTimer(self)
        self.trim_timer.setSingleShot(True)
        self.trim_timer.setInterval(500)
        self.trim_timer.timeout.connect(release_memory)
        self.full_timer = QTimer(self)
        self.full_timer.setSingleShot(True)
        self.full_timer.setInterval(120)
        self.full_timer.timeout.connect(self.build_full)
        self.settings = QSettings('MJViewer', 'ImageViewer')
        self.use_dark_theme = self.settings.value('dark', True, type=bool)
        self.app = QApplication.instance()
        self.slideshow = QTimer(self)
        self.slideshow.setInterval(3000)
        self.slideshow.timeout.connect(self.next_slide)
        self.setWindowTitle('MJ Image Viewer ' + VERSION)
        self.setWindowIcon(app_icon())
        self.resize(1150, 780)
        self.setAcceptDrops(True)
        self.scene = QGraphicsScene(self)
        self.item = QGraphicsPixmapItem()
        self.item.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        self.scene.addItem(self.item)
        self.view = ImageView(self.scene, self)
        self.view.viewChanged.connect(self.update_zoom_label)
        self.view.filesDropped.connect(self.handle_drop)
        self.view.doubleClicked.connect(self.toggle_zoom)
        self.setCentralWidget(self.view)
        self.toolbar = self.addToolBar('Image')
        self.toolbar.setMovable(False)
        self.acts = {}
        self.icon_names = {}
        self.build_actions()
        self.build_menus_and_toolbar()
        self.lbl_index = QLabel('')
        self.lbl_dims = QLabel('')
        self.lbl_zoom = QLabel('')
        for label in (self.lbl_index, self.lbl_dims, self.lbl_zoom):
            self.statusBar().addPermanentWidget(label)
        self.apply_theme()
        self.statusBar().showMessage('Open an image or drop a file/folder here.')
        self.update_actions()
        if initial_file:
            QTimer.singleShot(0, lambda: self.open_path(initial_file))

    # ---------------------------------------------------------------- actions
    def add_action(self, title, callback, shortcut=None, icon=None):
        action = QAction(title, self)
        action.triggered.connect(lambda checked=False: callback())
        if shortcut:
            if isinstance(shortcut, (list, tuple)):
                action.setShortcuts([QKeySequence(s) for s in shortcut])
            else:
                action.setShortcut(QKeySequence(shortcut))
        action.setToolTip(title + (f'  ({action.shortcut().toString()})' if shortcut else ''))
        self.acts[title] = action
        if icon:
            self.icon_names[title] = icon
        return action

    def build_actions(self):
        a = self.add_action
        a('Open', self.open_dialog, 'Ctrl+O', 'open')
        a('Folder', self.folder_dialog, 'Ctrl+Shift+O', 'folder')
        a('Prev', lambda: self.navigate(-1), 'Left', 'prev')
        a('Next', lambda: self.navigate(1), ['Right', 'Space'], 'next')
        a('First', lambda: self.go_to(0), 'Home')
        a('Last', lambda: self.go_to(len(self.files) - 1), 'End')
        a('Edit', self.edit_image, 'Ctrl+E', 'edit')
        a('Rotate', lambda: self.rotate_image(True), 'R', 'rotate')
        a('Rotate left', lambda: self.rotate_image(False), 'Shift+R', 'rotate_left')
        a('Undo', self.undo, 'Ctrl+Z', 'undo')
        a('Save', self.save, 'Ctrl+S', 'save')
        a('Save as', lambda: self.save(True), 'Ctrl+Shift+S', 'saveas')
        a('Copy image', self.copy_image, 'Ctrl+C', 'copy')
        a('Fit', self.view.fit_image, 'F', 'fit')
        a('Zoom +', lambda: self.view.zoom(1.2), ['+', '=', 'Ctrl++'], 'zoom_in')
        a('Zoom −', lambda: self.view.zoom(1 / 1.2), ['-', 'Ctrl+-'], 'zoom_out')
        a('Actual size', self.actual_size, '1', 'actual')
        a('Slideshow', self.toggle_slideshow, 'F5', 'play')
        a('Batch convert', self.convert, 'Ctrl+B', 'convert')
        a('Details', self.details, 'Ctrl+I', 'info')
        a('Fullscreen', self.toggle_fullscreen, 'F11', 'fullscreen')
        a('Toggle Light/Dark', self.toggle_theme, 'Ctrl+T', 'theme')
        a('Quit', self.close, 'Ctrl+Q')

    def build_menus_and_toolbar(self):
        acts = self.acts
        file_menu = self.menuBar().addMenu('File')
        for title in ('Open', 'Folder'):
            file_menu.addAction(acts[title])
        self.recent_menu = file_menu.addMenu('Open recent')
        file_menu.addSeparator()
        for title in ('Save', 'Save as', 'Copy image'):
            file_menu.addAction(acts[title])
        file_menu.addSeparator()
        file_menu.addAction(acts['Quit'])
        edit_menu = self.menuBar().addMenu('Edit')
        for title in ('Undo', 'Edit', 'Rotate', 'Rotate left'):
            edit_menu.addAction(acts[title])
        view_menu = self.menuBar().addMenu('View')
        for title in ('Prev', 'Next', 'First', 'Last'):
            view_menu.addAction(acts[title])
        view_menu.addSeparator()
        for title in ('Zoom +', 'Zoom −', 'Fit', 'Actual size'):
            view_menu.addAction(acts[title])
        view_menu.addSeparator()
        view_menu.addAction(acts['Slideshow'])
        tools = self.menuBar().addMenu('Tools')
        for title in ('Batch convert', 'Details', 'Fullscreen', 'Toggle Light/Dark'):
            tools.addAction(acts[title])
        layout = ['Open', 'Folder', None, 'Prev', 'Next', None, 'Rotate left', 'Rotate', 'Edit', 'Undo', None,
                  'Save', 'Save as', None, 'Zoom −', 'Zoom +', 'Fit', 'Actual size', None, 'Slideshow']
        for title in layout:
            if title is None:
                self.toolbar.addSeparator()
                continue
            self.toolbar.addAction(acts[title])
            button = self.toolbar.widgetForAction(acts[title])
            if isinstance(button, QToolButton):
                style = (Qt.ToolButtonStyle.ToolButtonIconOnly if title in self.TOOLBAR_ICON_ONLY
                         else Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
                button.setToolButtonStyle(style)
        self.rebuild_recent()

    def refresh_icons(self):
        color = THEMES['dark' if self.use_dark_theme else 'light']['fg']
        for title, name in self.icon_names.items():
            self.acts[title].setIcon(make_icon(name, color))

    def update_actions(self):
        has_image = self.image is not None
        for title, action in self.acts.items():
            action.setEnabled(not self.busy)
        for title in ('Edit', 'Rotate', 'Rotate left', 'Save', 'Save as', 'Fit', 'Zoom +', 'Zoom −',
                      'Actual size', 'Details', 'Copy image'):
            self.acts[title].setEnabled(not self.busy and has_image)
        self.acts['Undo'].setEnabled(not self.busy and bool(self.undo_stack))
        self.acts['Prev'].setEnabled(not self.busy and self.index > 0)
        self.acts['Next'].setEnabled(not self.busy and 0 <= self.index < len(self.files) - 1)
        self.acts['First'].setEnabled(not self.busy and self.index > 0)
        self.acts['Last'].setEnabled(not self.busy and 0 <= self.index < len(self.files) - 1)
        self.acts['Slideshow'].setEnabled(len(self.files) > 1 and (not self.busy or self.slideshow.isActive()))
        self.acts['Quit'].setEnabled(True)
        self.acts['Toggle Light/Dark'].setEnabled(True)
        self.acts['Fullscreen'].setEnabled(True)

    # ------------------------------------------------------------------ jobs
    def run_job(self, function, callback, failure_context=None):
        if self.busy:
            return False
        self.busy = True
        self.failure_context = failure_context
        self.update_actions()
        self.statusBar().showMessage('Working…')
        self.worker = Worker(function, self)
        self.worker.result.connect(callback)
        self.worker.failed.connect(self.job_failed)
        self.worker.finished.connect(self.job_finished)
        self.worker.start()
        return True

    def after_idle(self, function):
        """Run now if idle, otherwise as soon as the current job has fully finished."""
        if self.busy:
            self.pending_job = function
        else:
            function()

    def job_failed(self, kind, message):
        self.slideshow.stop()
        context = self.failure_context
        if kind in ('PasswordRequired', 'WrongPassword') and context:
            prompt = 'Enter decryption password:' if kind == 'PasswordRequired' else 'Wrong password. Try again:'
            password, ok = QInputDialog.getText(self, 'Password Required', prompt, QLineEdit.EchoMode.Password)
            if ok and password:
                path = context[0]
                self.after_idle(lambda: self.run_job(lambda: load_for_view(path, password),
                                                     lambda result: self.set_image(result, *context), context))
            return
        QMessageBox.warning(self, 'Operation Failed', message)

    def job_finished(self):
        self.busy = False
        self.failure_context = None
        self.update_actions()
        if self.statusBar().currentMessage() == 'Working…':
            self.statusBar().clearMessage()
        worker, self.worker = self.worker, None
        if worker is not None:
            worker.deleteLater()
        self.trim_timer.start()
        job, self.pending_job = self.pending_job, None
        if job:
            job()

    # ----------------------------------------------------------------- theme
    def apply_theme(self):
        name = 'dark' if self.use_dark_theme else 'light'
        self.app.setStyleSheet(build_style(name))
        colors = THEMES[name]
        self.view.set_background(colors['view'], colors['dim'])
        self.refresh_icons()

    def toggle_theme(self):
        self.use_dark_theme = not self.use_dark_theme
        self.settings.setValue('dark', self.use_dark_theme)
        self.apply_theme()

    # --------------------------------------------------------------- display
    def show_image(self, qimage=None):
        if qimage is None:
            qimage = preview_qimage(self.image)
        self.preview_pixmap = QPixmap.fromImage(qimage)
        self.full_active = False
        self.full_timer.stop()
        self.item.setPixmap(self.preview_pixmap)
        # The scene always has the image's real size, so view scale == real zoom.
        self.item.setScale(self.image.width / self.preview_pixmap.width())
        self.view.hint.setVisible(False)
        self.view.fit_image()
        self.update_title()
        self.update_status()
        self.update_actions()

    def set_image(self, result, path=None, files=None, index=None):
        self.image, self.info = result[0], result[1]
        qimage = result[2] if len(result) > 2 else None
        if path is not None:
            self.path = path
        if files is not None:
            self.files, self.index = files, index
        self.undo_stack.clear()
        self.dirty = False
        self.source_stamp = fingerprint(self.path) if self.path else None
        self.show_image(qimage)
        if self.path:
            self.add_recent(self.path)

    def update_title(self):
        name = Path(self.path).name if self.path else 'Untitled'
        dirty = ' *' if self.dirty else ''
        self.setWindowTitle(f'{name}{dirty} — MJ Image Viewer {VERSION}')

    def update_status(self):
        if self.image is None:
            self.lbl_index.setText('')
            self.lbl_dims.setText('')
            self.lbl_zoom.setText('')
            return
        if self.files and 0 <= self.index < len(self.files):
            self.lbl_index.setText(f'{self.index + 1} / {len(self.files)}')
        else:
            self.lbl_index.setText('')
        extra = '  •  encrypted' if self.info.get('encrypted') else ''
        self.lbl_dims.setText(f'{self.image.width} × {self.image.height}{extra}')
        self.update_zoom_label()

    def real_zoom(self):
        if self.image is None or self.item.pixmap().isNull():
            return None
        return abs(self.view.transform().m11())

    def preview_ratio(self):
        if self.preview_pixmap is None or self.image is None:
            return 1.0
        return self.preview_pixmap.width() / self.image.width

    def update_zoom_label(self):
        zoom = self.real_zoom()
        if zoom is None:
            self.lbl_zoom.setText('')
            return
        self.lbl_zoom.setText(f'{zoom * 100:.0f}%')
        # Smooth when shrinking, crisp (and faster) when magnifying.
        mode = (Qt.TransformationMode.SmoothTransformation if zoom < 1.0
                else Qt.TransformationMode.FastTransformation)
        if mode != self.zoom_mode:
            self.zoom_mode = mode
            self.item.setTransformationMode(mode)
        ratio = self.preview_ratio()
        if ratio < 0.999:
            if zoom > ratio * 1.05 and not self.full_active:
                self.full_timer.start()
            elif zoom < ratio * 0.95 and self.full_active:
                self.drop_full()

    def build_full(self):
        """Zoomed past the preview's resolution: build a sharp full-size bitmap (only while needed)."""
        image = self.image
        zoom = self.real_zoom()
        if (image is None or zoom is None or self.full_active
                or (self.full_worker is not None and self.full_worker.isRunning())
                or zoom <= self.preview_ratio() * 1.05):
            return

        def done(result):
            built, qimage = result
            zoom_now = self.real_zoom()
            if built is not self.image or self.full_active or zoom_now is None \
                    or zoom_now <= self.preview_ratio() * 0.95:
                return
            self.item.setPixmap(QPixmap.fromImage(qimage))
            self.item.setScale(1.0)
            self.full_active = True

        def cleared():
            self.full_worker = None

        worker = Worker(lambda: (image, preview_qimage(image, (10 ** 6, 10 ** 6))), self)
        worker.result.connect(done)
        worker.failed.connect(lambda *_: None)
        worker.finished.connect(cleared)
        worker.finished.connect(worker.deleteLater)
        self.full_worker = worker
        worker.start()

    def drop_full(self):
        if self.full_active and self.preview_pixmap is not None:
            self.item.setPixmap(self.preview_pixmap)
            self.item.setScale(1.0 / self.preview_ratio())
            self.full_active = False
            self.trim_timer.start()

    def actual_size(self):
        if self.image is not None:
            self.view.set_scale(1.0)

    def toggle_zoom(self):
        if self.image is None:
            return
        if self.view.fit_mode:
            self.actual_size()
        else:
            self.view.fit_image()

    # ------------------------------------------------------- opening images
    def confirm_discard(self):
        if not self.dirty:
            return True
        self.slideshow.stop()
        box = QMessageBox.question(self, 'Unsaved Changes',
                                   'You have unsaved changes. Discard them and continue?',
                                   QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                                   QMessageBox.StandardButton.Cancel)
        return box == QMessageBox.StandardButton.Discard

    def scan_folder(self, abs_path, force=False):
        if not force and abs_path in self.files:
            return self.files, self.files.index(abs_path)
        try:
            found = sorted((str(p.absolute()) for p in Path(abs_path).parent.iterdir()
                            if p.is_file() and p.suffix.lower() in EXTENSIONS), key=natural_key)
        except OSError:
            found = []
        if abs_path not in found:
            return [abs_path], 0
        return found, found.index(abs_path)

    def open_dialog(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Open Image', '', IMAGE_FILTER)
        if path:
            self.open_path(path)

    def folder_dialog(self):
        folder = QFileDialog.getExistingDirectory(self, 'Open Folder')
        if folder:
            self.open_folder(folder)

    def open_folder(self, folder):
        try:
            files = sorted((str(p.absolute()) for p in Path(folder).iterdir()
                            if p.is_file() and p.suffix.lower() in EXTENSIONS), key=natural_key)
        except OSError as exc:
            QMessageBox.warning(self, 'Open Folder', f'Cannot read this folder: {exc}')
            return
        if not files:
            QMessageBox.information(self, 'Open Folder', 'No supported images were found in this folder.')
            return
        self.open_path(files[0])

    def open_path(self, path):
        if not path or self.busy:
            return
        if not self.confirm_discard():
            return
        abs_path = str(Path(path).absolute())
        files, index = self.scan_folder(abs_path)
        context = (abs_path, files, index)
        # State (path / file list / index) is committed only after the load succeeds.
        self.run_job(lambda: load_for_view(abs_path), lambda result: self.set_image(result, *context), context)

    def go_to(self, index):
        if self.busy or not self.files:
            return
        index = max(0, min(len(self.files) - 1, index))
        if index != self.index:
            self.open_path(self.files[index])

    def navigate(self, offset):
        self.go_to(self.index + offset)

    def next_slide(self):
        if self.busy:
            return
        if self.dirty or len(self.files) < 2:
            self.slideshow.stop()
            return
        self.open_path(self.files[(self.index + 1) % len(self.files)])

    def toggle_slideshow(self):
        if self.slideshow.isActive():
            self.slideshow.stop()
            self.statusBar().showMessage('Slideshow stopped.', 3000)
        elif len(self.files) > 1:
            self.slideshow.start()
            self.statusBar().showMessage('Slideshow running…', 3000)

    # ---------------------------------------------------------------- recent
    def recent_list(self):
        value = self.settings.value('recent', [])
        if isinstance(value, str):
            value = [value]
        return [str(v) for v in (value or [])]

    def add_recent(self, path):
        recent = [p for p in self.recent_list() if p != path]
        recent.insert(0, path)
        self.settings.setValue('recent', recent[:RECENT_LIMIT])
        self.rebuild_recent()

    def rebuild_recent(self):
        self.recent_menu.clear()
        recent = [p for p in self.recent_list() if os.path.exists(p)]
        for path in recent:
            action = self.recent_menu.addAction(Path(path).name)
            action.setToolTip(path)
            action.triggered.connect(lambda checked=False, p=path: self.open_path(p))
        if recent:
            self.recent_menu.addSeparator()
            self.recent_menu.addAction('Clear list').triggered.connect(self.clear_recent)
        self.recent_menu.setEnabled(bool(recent))

    def clear_recent(self):
        self.settings.setValue('recent', [])
        self.rebuild_recent()

    # --------------------------------------------------------------- editing
    def push_undo(self, entry):
        """entry = ('image', snapshot, was_dirty) or ('rotate', inverse_method, was_dirty).
        Rotations are undone by rotating back, so they cost no memory at all."""
        self.undo_stack.append(entry)
        total = sum(image_bytes(e[1]) for e in self.undo_stack if e[0] == 'image')
        while len(self.undo_stack) > 1 and (len(self.undo_stack) > UNDO_LIMIT or total > UNDO_BYTES):
            old = self.undo_stack.pop(0)
            if old[0] == 'image':
                total -= image_bytes(old[1])

    def apply_change(self, make_image, undo_entry=None):
        """Compute the new image and its screen bitmap off the UI thread, then swap it in."""
        entry = undo_entry or ('image', self.image, self.dirty)
        entry = (entry[0], entry[1], self.dirty)

        def job():
            image = make_image()
            return image, preview_qimage(image)

        def done(result):
            self.push_undo(entry)
            self.image, qimage = result
            self.dirty = True
            self.show_image(qimage)

        self.run_job(job, done)

    def edit_image(self):
        if self.image is None or self.busy:
            return
        source = self.image
        dialog = Editor(source, self)
        if dialog.exec() and dialog.has_changes():
            operations = list(dialog.operations)
            brightness, contrast = dialog.brightness.value(), dialog.contrast.value()
            self.apply_change(lambda: apply_edits(source, operations, brightness, contrast))

    def rotate_image(self, clockwise=True):
        if self.image is None or self.busy:
            return
        source = self.image
        method = Image.Transpose.ROTATE_270 if clockwise else Image.Transpose.ROTATE_90
        inverse = Image.Transpose.ROTATE_90 if clockwise else Image.Transpose.ROTATE_270
        self.apply_change(lambda: source.transpose(method), ('rotate', inverse, None))

    def undo(self):
        if not self.undo_stack or self.busy:
            return
        kind, payload, dirty = self.undo_stack[-1]
        current = self.image

        def job():
            image = payload if kind == 'image' else current.transpose(payload)
            return image, preview_qimage(image)

        def done(result):
            self.undo_stack.pop()
            self.image, qimage = result
            self.dirty = dirty
            self.show_image(qimage)

        self.run_job(job, done)

    def copy_image(self):
        if self.image is None:
            return
        qimage = preview_qimage(self.image, (10 ** 6, 10 ** 6))
        QApplication.clipboard().setImage(qimage)
        del qimage
        self.trim_timer.start()
        self.statusBar().showMessage('Image copied to clipboard.', 3000)

    # ---------------------------------------------------------------- saving
    def save(self, save_as=False):
        if self.image is None or self.busy:
            return
        path = self.path
        if save_as or not path or Path(path).suffix.lower() != '.mj':
            path, selected = QFileDialog.getSaveFileName(self, 'Save Image', path or '', EXPORT_FILTER)
            if not path:
                return
            if Path(path).suffix.lower() not in OUTPUT_EXTENSIONS:
                match = re.search(r'\*(\.\w+)', selected or '')
                path += match.group(1) if match else '.mj'
        password, legacy = None, False
        if Path(path).suffix.lower() == '.mj':
            options = MJOptions(self)
            if not options.exec():
                return
            password, legacy = options.values()
        exists = os.path.lexists(path)
        expected = (self.source_stamp if path == self.path else fingerprint(path)) if exists else None
        image = self.image

        def do_save():
            data = encode_output(image, path, password, legacy)
            return atomic_blob(path, data, overwrite=exists, expected=expected)

        def on_saved(backup):
            self.path = path
            self.files, self.index = self.scan_folder(str(Path(path).absolute()), force=True)
            self.source_stamp = fingerprint(path)
            self.dirty = False
            self.undo_stack.clear()
            self.update_title()
            self.update_status()
            self.update_actions()
            self.add_recent(path)
            message = f'Saved to {Path(path).name}'
            if backup:
                message += ' (backup of the previous file created)'
            self.statusBar().showMessage(message, 5000)

        self.run_job(do_save, on_saved)

    def convert(self):
        Converter(self).exec()

    def details(self):
        if not self.info or self.image is None:
            return
        lines = []
        if self.path:
            lines.append(f'File: {Path(self.path).name}')
            lines.append(f'Folder: {Path(self.path).parent}')
            try:
                lines.append(f'Size on disk: {human_size(os.stat(self.path).st_size)}')
            except OSError:
                pass
        lines += [f"Format: {self.info.get('format')}",
                  f"Encrypted: {self.info.get('encrypted')}",
                  f"Frames: {self.info.get('frames')}",
                  f'Dimensions: {self.image.width} × {self.image.height} '
                  f'({self.image.width * self.image.height / 1e6:.1f} MP)',
                  f'Color mode: {self.image.mode}',
                  f'Unsaved changes: {"yes" if self.dirty else "no"}']
        QMessageBox.information(self, 'Image Details', '\n'.join(lines))

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and self.isFullScreen():
            self.showNormal()
            return
        super().keyPressEvent(event)

    # ------------------------------------------------------------ drag & drop
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        event.acceptProposedAction()
        self.handle_drop(paths)

    def handle_drop(self, paths):
        if not paths:
            return
        path = paths[0]
        if Path(path).is_dir():
            self.open_folder(path)
        elif Path(path).suffix.lower() in EXTENSIONS:
            self.open_path(path)
        else:
            self.statusBar().showMessage('Unsupported file type.', 4000)

    def closeEvent(self, event):
        if self.dirty:
            reply = QMessageBox.question(self, 'Unsaved Changes',
                                         'You have unsaved changes. Do you want to quit without saving?',
                                         QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if reply == QMessageBox.StandardButton.No:
                event.ignore()
                return
        self.slideshow.stop()
        for thread in (self.worker, self.full_worker):
            if thread is not None and thread.isRunning():
                thread.wait(30000)
        event.accept()


if __name__ == '__main__':
    app = QApplication(sys.argv)
    app.setApplicationName('MJ Image Viewer')
    app.setWindowIcon(app_icon())
    initial = sys.argv[1] if len(sys.argv) > 1 else None
    window = MJApp(initial)
    window.show()
    sys.exit(app.exec())
