"""Qt helpers for live retranslation of widgets created with :func:`tr`.

Widgets created through :func:`trw` remember their English source string and
are retranslated in place by :func:`retranslate_root` when the UI language
changes in Settings.
"""

from __future__ import annotations

import json

from PySide6.QtCore import QObject, Qt
from PySide6.QtGui import QAction, QFont
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QComboBox,
    QGroupBox,
    QLabel,
    QLineEdit,
    QStyle,
    QTableWidget,
    QWidget,
)

from .i18n import (
    font_families_for_language,
    get_language,
    is_rtl,
    previous_language,
    reverse_lookup,
    tr as _tr,
)

_PROP_KEY = "i18nKey"
_PROP_PROP = "i18nProp"
_PROP_FMT = "i18nFmt"


def T(text: str, **kwargs) -> str:
    return _tr(text, **kwargs)


def _apply(widget: QObject, key: str, prop: str, kwargs: dict) -> None:
    text = _tr(key, **kwargs)
    if isinstance(widget, QAction):
        if prop == "tooltip":
            widget.setToolTip(text)
        else:
            widget.setText(text)
    elif prop == "title" and isinstance(widget, QGroupBox):
        widget.setTitle(text)
    elif prop == "placeholder" and isinstance(widget, QLineEdit):
        widget.setPlaceholderText(text)
    elif prop == "tooltip":
        widget.setToolTip(text)
    elif prop == "windowTitle":
        widget.setWindowTitle(text)
    elif isinstance(widget, (QLabel, QAbstractButton)):
        widget.setText(text)
    else:
        try:
            widget.setProperty(prop, text)
        except Exception:
            pass


def trw(widget, key: str, *, prop: str = "text", **kwargs):
    """Register *widget* for translation and apply the active language now."""
    widget.setProperty(_PROP_KEY, key)
    widget.setProperty(_PROP_PROP, prop)
    widget.setProperty(_PROP_FMT, json.dumps(kwargs) if kwargs else "")
    _apply(widget, key, prop, kwargs)
    return widget


def _iter_objects(root: QObject) -> list[QObject]:
    targets: list[QObject] = [root]
    if isinstance(root, QWidget):
        targets.extend(root.findChildren(QObject))
    elif isinstance(root, QApplication):
        targets.extend(root.allWidgets())
    return targets


def _retranslate_widgets_heuristic(root: QObject) -> None:
    """Retranslate plain widgets that were built with tr(...) instead of trw()."""
    old = previous_language()
    lang = get_language()
    if not old or old == lang:
        return
    lookup = reverse_lookup(old)
    if not lookup:
        return

    def swap(text: str) -> str:
        key = lookup.get(text)
        if not key:
            return text
        translated = _tr(key)
        return translated if translated else text

    for obj in _iter_objects(root):
        if isinstance(obj, QGroupBox):
            title = obj.title()
            new_title = swap(title)
            if new_title != title:
                obj.setTitle(new_title)
        elif isinstance(obj, QLabel):
            text = obj.text()
            new_text = swap(text)
            if new_text != text:
                obj.setText(new_text)
        elif isinstance(obj, QAbstractButton):
            text = obj.text()
            new_text = swap(text)
            if new_text != text:
                obj.setText(new_text)
        elif isinstance(obj, QLineEdit):
            ph = obj.placeholderText()
            new_ph = swap(ph)
            if new_ph != ph:
                obj.setPlaceholderText(new_ph)
        if isinstance(obj, QWidget):
            tip = obj.toolTip()
            new_tip = swap(tip)
            if new_tip != tip:
                obj.setToolTip(new_tip)
            wt = obj.windowTitle()
            new_wt = swap(wt)
            if new_wt != wt:
                obj.setWindowTitle(new_wt)
        if isinstance(obj, QComboBox):
            for index in range(obj.count()):
                text = obj.itemText(index)
                new_text = swap(text)
                if new_text != text:
                    obj.setItemText(index, new_text)
        if isinstance(obj, QTableWidget):
            for col in range(obj.columnCount()):
                item = obj.horizontalHeaderItem(col)
                if item is not None:
                    text = item.text()
                    new_text = swap(text)
                    if new_text != text:
                        item.setText(new_text)
        if isinstance(obj, QAction):
            text = obj.text()
            new_text = swap(text)
            if new_text != text:
                obj.setText(new_text)
            tip = obj.toolTip()
            new_tip = swap(tip)
            if new_tip != tip:
                obj.setToolTip(new_tip)


def _apply_direction(root: QObject | None, direction: Qt.LayoutDirection) -> None:
    """Propagate layout direction and mirror QLabel alignments.

    QLabel keeps its physical alignment (AlignLeft stays on the left) when the
    layout direction changes, whereas the surrounding layouts do mirror.  In
    RTL languages that left titles and card captions on the wrong side, so
    apply QStyle.visualAlignment to every label (storing the original alignment
    so switching back to LTR restores it).
    """
    if not isinstance(root, QObject):
        return
    widgets: list[QObject] = [root] if isinstance(root, QWidget) else []
    if isinstance(root, QApplication):
        widgets.extend(root.allWidgets())
    elif isinstance(root, QWidget):
        widgets.extend(root.findChildren(QWidget))
    for obj in widgets:
        if not isinstance(obj, QWidget):
            continue
        try:
            keep_ltr = bool(obj.property("havocKeepLtr"))
            parent = obj.parentWidget() if isinstance(obj, QWidget) else None
            while parent is not None and not keep_ltr:
                keep_ltr = bool(parent.property("havocKeepLtr"))
                parent = parent.parentWidget()
            if keep_ltr:
                obj.setLayoutDirection(Qt.LeftToRight)
            else:
                obj.setLayoutDirection(direction)
        except Exception:
            pass
        if isinstance(obj, QLabel):
            raw = obj.property("havocBaseAlignment")
            if raw is None:
                raw = int(obj.alignment().value)
                obj.setProperty("havocBaseAlignment", raw)
            try:
                base = Qt.Alignment(raw)
                aligned = QStyle.visualAlignment(direction, base)
                if obj.alignment() != aligned:
                    obj.setAlignment(aligned)
            except Exception:
                pass
        try:
            obj.updateGeometry()
        except Exception:
            pass


def apply_language_ui(app, root: QObject | None = None) -> None:
    """Apply layout direction (RTL for Arabic/Hebrew) and script fonts."""
    lang = get_language()
    direction = Qt.RightToLeft if is_rtl(lang) else Qt.LeftToRight
    if app is not None:
        try:
            app.setLayoutDirection(direction)
        except Exception:
            pass
        try:
            font = QFont(app.font())
            font.setFamilies(font_families_for_language(lang))
            app.setFont(font)
        except Exception:
            pass
    if isinstance(root, QWidget):
        try:
            root.setLayoutDirection(direction)
        except Exception:
            pass
        try:
            font = QFont(root.font())
            font.setFamilies(font_families_for_language(lang))
            root.setFont(font)
        except Exception:
            pass
    if app is not None:
        _apply_direction(app, direction)
    if isinstance(root, QObject):
        _apply_direction(root, direction)
    if app is not None:
        _retranslate_widgets_heuristic(app)
    if isinstance(root, QObject):
        _retranslate_widgets_heuristic(root)


def retranslate_root(root: QObject) -> None:
    """Update every registered widget below (and including) *root*."""
    targets = _iter_objects(root)
    for obj in targets:
        key = obj.property(_PROP_KEY)
        if not isinstance(key, str) or not key:
            continue
        prop = obj.property(_PROP_PROP) or "text"
        raw_fmt = obj.property(_PROP_FMT) or ""
        kwargs = {}
        if isinstance(raw_fmt, str) and raw_fmt:
            try:
                kwargs = json.loads(raw_fmt)
            except ValueError:
                kwargs = {}
        _apply(obj, key, str(prop), kwargs)
    _retranslate_widgets_heuristic(root)


__all__ = ["T", "apply_language_ui", "retranslate_root", "trw"]
