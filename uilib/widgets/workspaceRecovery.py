"""
Standalone generic workspace recovery and inert-record browsing (UX-06).

Inventory of the existing app behaviour this complements (verified on
``dev`` before adding anything):

- ``PreferencesManager`` persists motor-domain preferences as YAML via
  ``uilib.fileIO`` (direct ``open(path, 'w')`` writes — not atomic),
  with migration chains and a corrupt-file path that backs the file up
  and starts fresh. Recent motor files are kept as a capped MRU list
  in ``recent_files.yaml``; load failure resets to an empty list. Both
  are coupled to motor configurations/application objects and have no
  unit-test coverage.
- There is no layout persistence anywhere (no ``saveState`` /
  ``restoreState`` use), and no generic way to browse inert records.

This module demonstrates the generic counterparts on synthetic inert
data only — no motor configurations or simulation results are touched,
and nothing here is wired into the application:

- :func:`atomicWriteText` / :func:`atomicWriteJson` write via a
  temporary file in the same directory plus ``os.replace``, so a
  failed write leaves the previous file intact.
- :func:`loadPreferences` recovers generic preference values over
  caller-supplied defaults: a missing file yields the defaults, a
  corrupt/non-object file is backed up to ``<path>.bak`` and yields
  the defaults (the same recovery semantics ``PreferencesManager``
  applies, without its motor coupling).
- :func:`saveLayout` / :func:`loadLayout` persist generic layout
  mappings (e.g. window geometry, selection) with the same
  missing/corrupt recovery.
- :class:`RecentRecords` is a capped most-recently-used list of inert
  records keyed by string, persisted as JSON; corrupt files recover
  to an empty list.
- :class:`InertRecordBrowser` displays record titles and emits a copy
  of the selected inert record; it round-trips its selection through
  :meth:`InertRecordBrowser.saveLayout` / ``restoreLayout``.
"""

import copy
import json
import os
import tempfile
from collections.abc import Mapping

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QListWidget, QListWidgetItem, QVBoxLayout, QWidget

__all__ = [
    "DEFAULT_MAX_RECENT",
    "InertRecordBrowser",
    "RecentRecords",
    "WorkspaceError",
    "atomicWriteJson",
    "atomicWriteText",
    "loadLayout",
    "loadPreferences",
    "saveLayout",
    "savePreferences",
]

# Parity with FileManager.MAX_RECENT_FILES in uilib/fileManager.py.
DEFAULT_MAX_RECENT = 5


class WorkspaceError(ValueError):
    """Invalid workspace data, or a persistence/recovery failure."""


def _checkMapping(value, what):
    if not isinstance(value, Mapping):
        raise WorkspaceError(
            "{} must be a mapping, got {}".format(what, type(value).__name__))
    return value


def _checkText(value, what):
    if not isinstance(value, str):
        raise WorkspaceError(
            "{} must be text, got {}".format(what, type(value).__name__))
    return value


def _pathString(path):
    try:
        result = os.fspath(path)
    except TypeError as exc:
        raise WorkspaceError("Path must be a filesystem path: {}".format(exc)) from exc
    if not isinstance(result, str):
        raise WorkspaceError("Path must be text, got {}".format(type(result).__name__))
    return result


# ---- atomic writes ----------------------------------------------------------


def atomicWriteText(path, text):
    """Write ``text`` to ``path`` atomically (temp file + ``os.replace``).

    On failure the previous file (if any) is left intact, the temporary
    file is removed, and :class:`WorkspaceError` is raised.
    """
    target = _pathString(path)
    _checkText(text, "Text to write")
    directory = os.path.dirname(target) or "."
    tmpPath = None
    try:
        with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=directory,
                prefix=".tmp-", suffix=".partial", delete=False) as tmp:
            tmpPath = tmp.name
            tmp.write(text)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmpPath, target)
    except OSError as exc:
        if tmpPath is not None:
            try:
                os.unlink(tmpPath)
            except OSError:
                pass
        raise WorkspaceError("Unable to write {}: {}".format(target, exc)) from exc


def atomicWriteJson(path, data):
    """Serialize ``data`` as JSON and write it with :func:`atomicWriteText`.

    Serialization happens before any file is touched, so
    non-serializable data raises :class:`WorkspaceError` with the
    existing file unchanged.
    """
    try:
        text = json.dumps(data, sort_keys=True, ensure_ascii=False, indent=2) + "\n"
    except (TypeError, ValueError) as exc:
        raise WorkspaceError("Data cannot be serialized as JSON: {}".format(exc)) from exc
    atomicWriteText(path, text)


# ---- recovery reads -----------------------------------------------------------


def _backupCorrupt(pathString):
    try:
        os.replace(pathString, pathString + ".bak")
    except OSError as exc:
        raise WorkspaceError(
            "Unable to back up corrupt file {}: {}".format(pathString, exc)) from exc


def _readJsonObject(pathString):
    """Return the JSON object at ``pathString``, or None to recover.

    Missing files and corrupt/non-object files (backed up to
    ``<path>.bak``) both return None; callers substitute defaults.
    Other I/O errors raise :class:`WorkspaceError`.
    """
    try:
        with open(pathString, "rb") as fh:
            raw = fh.read()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise WorkspaceError("Unable to read {}: {}".format(pathString, exc)) from exc
    try:
        data = json.loads(raw.decode("utf-8"))
    except ValueError:
        _backupCorrupt(pathString)
        return None
    if not isinstance(data, Mapping):
        _backupCorrupt(pathString)
        return None
    return dict(data)


# ---- generic preferences -------------------------------------------------------


def loadPreferences(path, defaults):
    """Load preference values from ``path``, recovered over ``defaults``.

    Stored keys win over defaults; keys present only in the file are
    preserved, and keys only in ``defaults`` fill in — so newer/older
    files load safely. A missing or corrupt file yields a deep copy of
    ``defaults`` (corrupt files are backed up to ``<path>.bak``).
    """
    _checkMapping(defaults, "Defaults")
    data = _readJsonObject(_pathString(path))
    result = copy.deepcopy(dict(defaults))
    if data is not None:
        result.update(data)
    return result


def savePreferences(path, values):
    """Persist generic preference ``values`` to ``path`` atomically."""
    _checkMapping(values, "Preference values")
    atomicWriteJson(path, dict(values))


# ---- generic layout persistence --------------------------------------------------


def saveLayout(path, layout):
    """Persist a generic layout mapping to ``path`` atomically."""
    _checkMapping(layout, "Layout")
    atomicWriteJson(path, dict(layout))


def loadLayout(path, default=None):
    """Load a layout mapping from ``path``.

    Missing or corrupt files (backed up to ``<path>.bak``) yield a deep
    copy of ``default``, or ``{}`` when no default is given — layout
    recovery must never block startup.
    """
    if default is not None:
        _checkMapping(default, "Default layout")
    data = _readJsonObject(_pathString(path))
    if data is None:
        return copy.deepcopy(dict(default)) if default is not None else {}
    return data


# ---- most-recently-used inert records --------------------------------------------


class RecentRecords:
    """Capped MRU list of inert records addressed by string keys.

    ``touch`` moves an entry to the front (most recent) and trims the
    list to ``maxItems``. Records are deep-copied in and out so callers
    can never mutate stored state. Persistence is a JSON object
    ``{"records": [{"key": ..., "record": ...}, ...]}``,
    most-recent-first.
    """

    def __init__(self, maxItems=DEFAULT_MAX_RECENT):
        if isinstance(maxItems, bool) or not isinstance(maxItems, int) or maxItems < 0:
            raise WorkspaceError(
                "maxItems must be a non-negative integer, got {!r}".format(maxItems))
        self._maxItems = maxItems
        self._items = []  # list of (key, record), most-recent-first

    def __len__(self):
        return len(self._items)

    def keys(self):
        return [key for key, _ in self._items]

    def records(self):
        return [copy.deepcopy(record) for _, record in self._items]

    def get(self, key):
        for storedKey, record in self._items:
            if storedKey == key:
                return copy.deepcopy(record)
        return None

    def touch(self, key, record):
        _checkText(key, "Record key")
        _checkMapping(record, "Record")
        self._items = [(k, r) for k, r in self._items if k != key]
        self._items.insert(0, (key, copy.deepcopy(dict(record))))
        del self._items[self._maxItems:]

    def remove(self, key):
        before = len(self._items)
        self._items = [(k, r) for k, r in self._items if k != key]
        return len(self._items) != before

    def clear(self):
        self._items = []

    def save(self, path):
        payload = {"records": [
            {"key": key, "record": record} for key, record in self._items]}
        atomicWriteJson(path, payload)

    @classmethod
    def loadFrom(cls, path, maxItems=DEFAULT_MAX_RECENT):
        """Load MRU records from ``path``; missing/corrupt files recover empty.

        Individual malformed entries are skipped; valid entries keep
        their stored (most-recent-first) order.
        """
        result = cls(maxItems=maxItems)
        data = _readJsonObject(_pathString(path))
        if data is None:
            return result
        entries = data.get("records", [])
        if not isinstance(entries, list):
            return result
        for entry in entries:
            if not isinstance(entry, Mapping):
                continue
            key = entry.get("key")
            record = entry.get("record")
            if not isinstance(key, str) or not isinstance(record, Mapping):
                continue
            if key in result.keys():
                continue
            result._items.append((key, copy.deepcopy(dict(record))))
        del result._items[result._maxItems:]
        return result


# ---- inert record browser widget ---------------------------------------------------


class InertRecordBrowser(QWidget):
    """List-based browser over inert records (display only).

    Rows show each record's ``"title"`` value when it is non-empty
    text, otherwise its key. Selecting a row emits
    :signal:`recordSelected` with a deep copy of the record; stored
    records are never exposed by reference. The selection round-trips
    through :meth:`saveLayout` / :meth:`restoreLayout`. This widget
    never opens, parses, or processes record contents beyond the
    title/key display.
    """

    recordSelected = pyqtSignal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._recordsByKey = {}
        self._list = QListWidget()
        self._list.currentItemChanged.connect(self._onCurrentChanged)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._list)

    def listWidget(self):
        return self._list

    def setRecords(self, items):
        """Replace browsed records from a RecentRecords or (key, record) pairs."""
        if isinstance(items, RecentRecords):
            pairs = list(zip(items.keys(), items.records()))
        else:
            pairs = list(items)
        recordsByKey = {}
        for key, record in pairs:
            _checkText(key, "Record key")
            _checkMapping(record, "Record")
            recordsByKey[key] = copy.deepcopy(dict(record))
        self._recordsByKey = recordsByKey
        self._list.clear()
        for key, record in recordsByKey.items():
            title = record.get("title")
            label = title if isinstance(title, str) and title else key
            row = QListWidgetItem(label)
            row.setData(Qt.ItemDataRole.UserRole, key)
            self._list.addItem(row)

    def count(self):
        return len(self._recordsByKey)

    def selectedKey(self):
        item = self._list.currentItem()
        if item is None:
            return None
        return item.data(Qt.ItemDataRole.UserRole)

    def selectedRecord(self):
        key = self.selectedKey()
        if key is None or key not in self._recordsByKey:
            return None
        return copy.deepcopy(self._recordsByKey[key])

    def _onCurrentChanged(self, current, _previous):
        if current is None:
            return
        key = current.data(Qt.ItemDataRole.UserRole)
        if key in self._recordsByKey:
            self.recordSelected.emit(copy.deepcopy(self._recordsByKey[key]))

    def saveLayout(self):
        return {"selectedKey": self.selectedKey()}

    def restoreLayout(self, layout):
        """Select the row named by ``layout["selectedKey"]``; False if absent."""
        _checkMapping(layout, "Layout")
        key = layout.get("selectedKey")
        if not isinstance(key, str) or key not in self._recordsByKey:
            return False
        for row in range(self._list.count()):
            if self._list.item(row).data(Qt.ItemDataRole.UserRole) == key:
                self._list.setCurrentRow(row)
                return True
        return False
