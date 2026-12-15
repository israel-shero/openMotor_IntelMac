"""
Standalone generic editor help and keyboard accessibility (UX-05).

Inventory of the existing behaviour this complements (verified on
``dev`` before adding anything): across ``uilib`` there are **zero**
uses of ``setToolTip``, ``setWhatsThis``, ``setAccessibleDescription``,
``setTabOrder``, ``QShortcut``/``setShortcut``, or label buddies
(``setBuddy``), and the only accessible names in the tree are the
three set by the UX-03 error widget. Ordinary controls are therefore
undiscoverable beyond their visible text: no hover help, no extended
"What This Is" help, no assistive-technology descriptions beyond a
widget's own label, implicit tab order only, and menus without
displayed shortcuts. (Upstream references: reilleya/openMotor#124,
#125.)

This module demonstrates the generic remedy on synthetic widgets
only — no motor-parameter explanations or scientific settings:

- :class:`HelpEntry` describes one ordinary control/action: a short
  purpose (tooltip/status tip), a longer detail (What This Is /
  accessible description — how to operate it, including keys), and an
  optional shortcut display string.
- :func:`describeControl` binds an entry to any widget (tooltip,
  WhatsThis, accessible name + description); :func:`describeAction`
  does the same for menu/tool actions and installs the shortcut so
  menus display it; :func:`addShortcut` registers a standalone
  shortcut with validation.
- :func:`labelFor` creates a ``QLabel`` buddied to its field, so the
  label text drives both click-to-focus and assistive technology.
- :func:`setTabChain` installs an explicit keyboard traversal order.
- :class:`HelpCatalogWidget` lists every entry (name + shortcut) with
  its short/detail help — a discoverable help page a caller can show
  from a Help menu; selection emits the entry name.

Nothing here is wired into the application editors (follow-up).
"""

from dataclasses import dataclass

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QAction, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

__all__ = [
    "HelpCatalogWidget",
    "HelpEntry",
    "HelpError",
    "addShortcut",
    "describeAction",
    "describeControl",
    "labelFor",
    "setTabChain",
]


class HelpError(ValueError):
    """Invalid help entry, control, action, shortcut, or tab chain."""


@dataclass(frozen=True)
class HelpEntry:
    """Help text for one ordinary control or action.

    ``short`` is the one-line purpose (tooltip/status tip); ``detail``
    is the longer operational help (What This Is / accessible
    description) and falls back to ``short`` when empty; ``shortcut``
    is an optional key-sequence display string such as ``"Ctrl+S"``.
    """

    name: str
    short: str
    detail: str = ""
    shortcut: str = ""

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name.strip():
            raise HelpError("Help entry name must be non-empty text")
        if not isinstance(self.short, str) or not self.short.strip():
            raise HelpError("Help entry short help must be non-empty text")
        if not isinstance(self.detail, str):
            raise HelpError("Help entry detail must be text")
        if not isinstance(self.shortcut, str):
            raise HelpError("Help entry shortcut must be text")

    def detailText(self):
        return self.detail if self.detail else self.short


def _checkEntry(entry):
    if not isinstance(entry, HelpEntry):
        raise HelpError(
            "entry must be a HelpEntry, got {}".format(type(entry).__name__))
    return entry


def _parseShortcut(sequence):
    if not isinstance(sequence, str):
        raise HelpError("Key sequence must be text, got {}".format(
            type(sequence).__name__))
    parsed = QKeySequence(sequence)
    # Qt parses unknown key names into a placeholder sequence whose
    # canonical string form is empty; treat that as invalid too.
    if parsed.isEmpty() or not parsed.toString():
        raise HelpError("Invalid key sequence: {!r}".format(sequence))
    return parsed


def describeControl(widget, entry):
    """Bind help ``entry`` to ``widget``; returns the widget for chaining.

    Sets the tooltip (short help), What This Is and accessible
    description (detail help), and the accessible name (entry name).
    """
    _checkEntry(entry)
    if not isinstance(widget, QWidget):
        raise HelpError(
            "widget must be a QWidget, got {}".format(type(widget).__name__))
    detail = entry.detailText()
    widget.setToolTip(entry.short)
    widget.setWhatsThis(detail)
    widget.setAccessibleName(entry.name)
    widget.setAccessibleDescription(detail)
    return widget


def describeAction(action, entry):
    """Bind help ``entry`` to a ``QAction``; returns the action.

    Sets tool/status tips and What This Is help, and installs the
    entry's shortcut (if any) so menus display it.
    """
    _checkEntry(entry)
    if not isinstance(action, QAction):
        raise HelpError(
            "action must be a QAction, got {}".format(type(action).__name__))
    action.setToolTip(entry.short)
    action.setStatusTip(entry.short)
    action.setWhatsThis(entry.detailText())
    if entry.shortcut:
        action.setShortcut(_parseShortcut(entry.shortcut))
    return action


def labelFor(text, widget, parent=None):
    """Create a ``QLabel`` with ``text`` buddied to ``widget``.

    The buddy association makes the label activate/focus the field on
    click and supplies its accessible name to assistive technology.
    """
    if not isinstance(text, str) or not text.strip():
        raise HelpError("Label text must be non-empty text")
    if not isinstance(widget, QWidget):
        raise HelpError(
            "widget must be a QWidget, got {}".format(type(widget).__name__))
    label = QLabel(text, parent)
    label.setBuddy(widget)
    label.setAccessibleName(text)
    return label


def addShortcut(parent, sequence, callback):
    """Register ``callback`` for ``sequence`` under ``parent``; returns it."""
    if not callable(callback):
        raise HelpError("callback must be callable")
    shortcut = QShortcut(_parseShortcut(sequence), parent)
    shortcut.activated.connect(callback)
    return shortcut


def setTabChain(widgets):
    """Install explicit Tab traversal order over ``widgets``; returns the list."""
    chain = list(widgets)
    for widget in chain:
        if not isinstance(widget, QWidget):
            raise HelpError(
                "tab chain members must be QWidgets, got {}".format(
                    type(widget).__name__))
    for previous, nxt in zip(chain, chain[1:]):
        QWidget.setTabOrder(previous, nxt)
    return chain


class HelpCatalogWidget(QWidget):
    """Discoverable listing of help entries with detail pane.

    Rows show ``name`` plus shortcut when present. Selecting a row
    shows short + detail help (and shortcut) in the detail label and
    emits :signal:`entrySelected` with the entry name — the hook a
    caller uses to focus or highlight the real control.
    """

    entrySelected = pyqtSignal(str)

    def __init__(self, entries, parent=None):
        super().__init__(parent)
        entries = list(entries)
        if not entries:
            raise HelpError("Help catalog needs at least one entry")
        seen = set()
        for entry in entries:
            _checkEntry(entry)
            if entry.name in seen:
                raise HelpError(
                    "Duplicate help entry name: {!r}".format(entry.name))
            seen.add(entry.name)
        self._entries = entries
        self._byName = {entry.name: entry for entry in entries}

        self._list = QListWidget()
        self._list.currentItemChanged.connect(self._onCurrentChanged)
        for entry in entries:
            label = entry.name
            if entry.shortcut:
                label += " ({})".format(entry.shortcut)
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, entry.name)
            self._list.addItem(item)

        self._detailLabel = QLabel("")
        self._detailLabel.setWordWrap(True)
        self._detailLabel.setAccessibleName("Entry help")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        row.addWidget(self._list)
        row.addWidget(self._detailLabel)
        layout.addLayout(row)
        if entries:
            self._list.setCurrentRow(0)

    def listWidget(self):
        return self._list

    def detailLabel(self):
        return self._detailLabel

    def entries(self):
        return list(self._entries)

    def selectedEntry(self):
        item = self._list.currentItem()
        if item is None:
            return None
        return self._byName[item.data(Qt.ItemDataRole.UserRole)]

    def selectEntry(self, name):
        """Select the row for ``name``; False when no such entry exists."""
        if name not in self._byName:
            return False
        for row in range(self._list.count()):
            if self._list.item(row).data(Qt.ItemDataRole.UserRole) == name:
                self._list.setCurrentRow(row)
                return True
        return False

    def _onCurrentChanged(self, current, _previous):
        if current is None:
            return
        entry = self._byName[current.data(Qt.ItemDataRole.UserRole)]
        text = entry.short
        detail = entry.detailText()
        if detail != entry.short:
            text += "\n\n{}".format(detail)
        if entry.shortcut:
            text += "\n\nShortcut: {}".format(entry.shortcut)
        self._detailLabel.setText(text)
        self.entrySelected.emit(entry.name)
