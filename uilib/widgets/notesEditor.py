"""
Standalone generic plain-text notes for inert records (UX-02).

``NotesEditor`` is a plain-text annotation widget for records that are
inert data containers (mappings, e.g. JSON objects). It demonstrates
the persistence and round-trip behaviour required by UX-02 without
touching any existing file format or record schema:

- Notes live *outside* the record by default: :func:`serializeWithNotes`
  writes an envelope ``{"record": ..., "notes": ...}`` so the record
  itself is stored verbatim, and :func:`deserializeWithNotes` recovers
  both halves. A legacy payload with no envelope (an existing file)
  loads as the record itself with empty notes.
- For dict-native callers, :func:`withNotes` returns a *copy* of the
  record with the notes under a reserved key; editing notes can never
  change unrelated record contents, and :func:`withoutNotes` strips
  the key again for formats that do not know about notes.
- The widget loads notes from a bound record and returns an updated
  copy via :meth:`NotesEditor.applyToRecord`; the bound record is
  never mutated in place.

This component knows nothing about motors or any specific record
schema. It is not wired into the application (follow-up); it operates
on arbitrary synthetic mappings only.
"""

import json
from collections.abc import Mapping

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QPlainTextEdit, QVBoxLayout, QWidget

__all__ = [
    "ENVELOPE_NOTES_KEY",
    "ENVELOPE_RECORD_KEY",
    "NOTES_KEY",
    "NotesEditor",
    "NotesError",
    "deserializeWithNotes",
    "getNotes",
    "serializeWithNotes",
    "withNotes",
    "withoutNotes",
]

NOTES_KEY = "__notes__"
ENVELOPE_RECORD_KEY = "record"
ENVELOPE_NOTES_KEY = "notes"


class NotesError(ValueError):
    """Invalid inert record, notes value, or serialized payload."""


def _checkRecord(record):
    if not isinstance(record, Mapping):
        raise NotesError(
            "Record must be a mapping, got {}".format(type(record).__name__))
    return record


def _checkText(text):
    if not isinstance(text, str):
        raise NotesError(
            "Notes must be text, got {}".format(type(text).__name__))
    return text


def getNotes(record, key=NOTES_KEY):
    """Return the notes text stored in ``record`` under ``key``.

    Missing notes read as ``""``. A non-text stored value is an error,
    never silently coerced.
    """
    _checkRecord(record)
    value = record.get(key, "")
    if not isinstance(value, str):
        raise NotesError(
            "Notes under {!r} must be text, got {}".format(
                key, type(value).__name__))
    return value


def withNotes(record, text, key=NOTES_KEY):
    """Return a copy of ``record`` with notes ``text`` under ``key``.

    The input record is never mutated, and every other key/value is
    carried over unchanged — editing notes cannot change unrelated
    record contents. Empty text removes the key, so
    ``withNotes(record, "")`` round-trips a notes-free record.
    """
    _checkRecord(record)
    _checkText(text)
    result = dict(record)
    if text:
        result[key] = text
    else:
        result.pop(key, None)
    return result


def withoutNotes(record, key=NOTES_KEY):
    """Return a copy of ``record`` with the notes key removed."""
    _checkRecord(record)
    result = dict(record)
    result.pop(key, None)
    return result


def serializeWithNotes(record, text):
    """Serialize ``record`` and notes ``text`` to a JSON envelope string.

    The record is stored verbatim under ``"record"``; notes are the
    sibling ``"notes"`` value. Existing record serializers are not
    involved, so no existing file format changes.
    """
    _checkRecord(record)
    _checkText(text)
    payload = {ENVELOPE_RECORD_KEY: dict(record), ENVELOPE_NOTES_KEY: text}
    try:
        return json.dumps(payload, sort_keys=True, ensure_ascii=False, indent=2)
    except (TypeError, ValueError) as exc:
        raise NotesError("Record cannot be serialized with notes: {}".format(exc)) from exc


def _isEnvelope(payload):
    return ENVELOPE_RECORD_KEY in payload and ENVELOPE_NOTES_KEY in payload


def deserializeWithNotes(payload):
    """Parse a JSON payload into ``(record, notes_text)``.

    Envelope payloads (both ``"record"`` and ``"notes"`` keys, as
    written by :func:`serializeWithNotes`) return the verbatim record
    and its notes. Any other JSON object is treated as a legacy record
    with empty notes, preserving existing-file compatibility. (A plain
    record containing both top-level keys is therefore read as an
    envelope; use :func:`withNotes` embedding for such records.)
    Malformed JSON or malformed envelopes raise :class:`NotesError`.
    """
    try:
        data = json.loads(payload)
    except (TypeError, ValueError) as exc:
        raise NotesError("Payload is not valid JSON: {}".format(exc)) from exc
    if not isinstance(data, dict):
        raise NotesError(
            "Payload must be a JSON object, got {}".format(type(data).__name__))
    if not _isEnvelope(data):
        return dict(data), ""
    record = data[ENVELOPE_RECORD_KEY]
    notes = data[ENVELOPE_NOTES_KEY]
    if not isinstance(record, Mapping):
        raise NotesError(
            "Envelope {!r} must be an object, got {}".format(
                ENVELOPE_RECORD_KEY, type(record).__name__))
    _checkText(notes)
    return dict(record), notes


class NotesEditor(QWidget):
    """Generic plain-text notes editor for an inert record.

    Spin-box-like interface: :meth:`notes` / :meth:`setNotes` for the
    text and a :signal:`notesChanged` carrying the new text on user
    edits. :meth:`setRecord` binds a record (loading its notes);
    :meth:`applyToRecord` returns a new record carrying the edited
    notes — the bound record itself is never mutated.
    """

    notesChanged = pyqtSignal(str)

    def __init__(self, parent=None, notes="", key=NOTES_KEY, placeholder=None):
        super().__init__(parent)
        _checkText(notes)
        self._key = key
        self._record = {}
        self._loadedNotes = notes
        self._editor = QPlainTextEdit()
        if placeholder is not None:
            self._editor.setPlaceholderText(placeholder)
        self._editor.setPlainText(notes)
        self._editor.textChanged.connect(self._onTextChanged)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._editor)

    # ---- text interface --------------------------------------------------

    def textEdit(self):
        return self._editor

    def notes(self):
        return self._editor.toPlainText()

    def setNotes(self, text):
        """Programmatically load ``text`` (no signal, baseline reset)."""
        _checkText(text)
        self._editor.blockSignals(True)
        try:
            self._editor.setPlainText(text)
        finally:
            self._editor.blockSignals(False)
        self._loadedNotes = text

    def clearNotes(self):
        """Clear the editor as a user edit (emits ``notesChanged``)."""
        self._editor.setPlainText("")

    def isModified(self):
        """True when the edited text differs from the loaded notes."""
        return self.notes() != self._loadedNotes

    def _onTextChanged(self):
        self.notesChanged.emit(self.notes())

    # ---- record interface -------------------------------------------------

    def setRecord(self, record):
        """Bind ``record``, loading its notes without emitting."""
        _checkRecord(record)
        self._record = dict(record)
        self.setNotes(getNotes(record, key=self._key))

    def record(self):
        """Return a copy of the currently bound record."""
        return dict(self._record)

    def applyToRecord(self):
        """Return a new record: bound record plus the edited notes."""
        return withNotes(self._record, self.notes(), key=self._key)
