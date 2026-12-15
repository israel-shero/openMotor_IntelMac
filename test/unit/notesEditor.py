"""
test/unit/notesEditor.py — UX-02 saved notes for inert records.

Headless (Qt offscreen), arbitrary synthetic records only. Verifies
that a standalone plain-text annotation component persists and
round-trips notes for inert records, that legacy payloads without
notes load unchanged, and that editing notes can never change
unrelated record contents.
"""

import copy
import json
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication

    from uilib.widgets.notesEditor import (
        NOTES_KEY,
        NotesEditor,
        NotesError,
        deserializeWithNotes,
        getNotes,
        serializeWithNotes,
        withNotes,
        withoutNotes,
    )

    HAS_QT = True
except ImportError:  # pragma: no cover - exercised only without PyQt6
    HAS_QT = False


_app = None


def _ensure_app():
    global _app
    if _app is None:
        _app = QApplication.instance() or QApplication([])
    return _app


def _sample_record():
    return {
        "id": "synthetic-1",
        "count": 3,
        "ratio": 0.25,
        "enabled": True,
        "missing": None,
        "nested": {"tags": ["alpha", "beta"], "score": 12},
    }


@unittest.skipUnless(HAS_QT, "PyQt6 not available")
class TestInertRecordNotes(unittest.TestCase):
    """Core helpers: embedding notes in inert record copies."""

    def test_missing_notes_read_as_empty(self):
        self.assertEqual(getNotes(_sample_record()), "")
        self.assertEqual(getNotes({}), "")

    def test_with_notes_preserves_unrelated_contents(self):
        record = _sample_record()
        snapshot = copy.deepcopy(record)
        updated = withNotes(record, "remember this")
        self.assertEqual(record, snapshot)  # input untouched
        self.assertEqual(getNotes(updated), "remember this")
        for key, value in snapshot.items():
            self.assertEqual(updated[key], value)
        self.assertIs(updated["nested"], record["nested"])  # shared, not rebuilt

    def test_with_empty_notes_removes_key(self):
        noted = withNotes(_sample_record(), "temp")
        self.assertEqual(withNotes(noted, ""), _sample_record())
        self.assertEqual(withNotes(_sample_record(), ""), _sample_record())

    def test_notes_text_preserved_verbatim(self):
        text = "  leading space\nsecond line\t\n"
        self.assertEqual(getNotes(withNotes({}, text)), text)
        self.assertEqual(getNotes(withNotes({}, "  ")), "  ")

    def test_without_notes_strips_only_notes_key(self):
        noted = withNotes(_sample_record(), "temp")
        stripped = withoutNotes(noted)
        self.assertEqual(stripped, _sample_record())
        self.assertNotIn(NOTES_KEY, withoutNotes(_sample_record()))

    def test_custom_key(self):
        updated = withNotes(_sample_record(), "hi", key="comment")
        self.assertEqual(getNotes(updated, key="comment"), "hi")
        self.assertEqual(getNotes(updated), "")  # default key untouched

    def test_validation_errors(self):
        record = _sample_record()
        with self.assertRaises(NotesError):
            getNotes([1, 2, 3])
        with self.assertRaises(NotesError):
            getNotes({NOTES_KEY: 5})
        with self.assertRaises(NotesError):
            withNotes(record, 5)
        with self.assertRaises(NotesError):
            withNotes("not a mapping", "text")
        with self.assertRaises(NotesError):
            withoutNotes(None)


@unittest.skipUnless(HAS_QT, "PyQt6 not available")
class TestNotesSerialization(unittest.TestCase):
    """Persistence: envelope round-trip and legacy compatibility."""

    def test_round_trip_record_and_notes(self):
        record = _sample_record()
        payload = serializeWithNotes(record, "note line 1\nnote line 2 ü")
        loaded_record, loaded_notes = deserializeWithNotes(payload)
        self.assertEqual(loaded_record, record)
        self.assertEqual(loaded_notes, "note line 1\nnote line 2 ü")

    def test_serialize_does_not_mutate_record(self):
        record = _sample_record()
        snapshot = copy.deepcopy(record)
        serializeWithNotes(record, "x")
        self.assertEqual(record, snapshot)

    def test_legacy_payload_loads_as_record_with_empty_notes(self):
        record = _sample_record()
        loaded_record, loaded_notes = deserializeWithNotes(json.dumps(record))
        self.assertEqual(loaded_record, record)
        self.assertEqual(loaded_notes, "")

    def test_record_contents_survive_envelope_verbatim(self):
        # A record carrying its own embedded notes keeps them untouched
        # inside the envelope; envelope notes are a separate channel.
        record = withNotes(_sample_record(), "inner")
        loaded_record, loaded_notes = deserializeWithNotes(
            serializeWithNotes(record, "outer"))
        self.assertEqual(loaded_record, record)
        self.assertEqual(getNotes(loaded_record), "inner")
        self.assertEqual(loaded_notes, "outer")

    def test_malformed_payloads_raise_notes_error(self):
        cases = [
            "not json at all",
            "[1, 2, 3]",
            '"just a string"',
            '{"record": [1, 2], "notes": "x"}',
            '{"record": {}, "notes": 3}',
        ]
        for payload in cases:
            with self.subTest(payload=payload):
                with self.assertRaises(NotesError):
                    deserializeWithNotes(payload)

    def test_unserializable_record_raises_notes_error(self):
        with self.assertRaises(NotesError):
            serializeWithNotes({"bad": {1, 2}}, "x")


@unittest.skipUnless(HAS_QT, "PyQt6 not available")
class TestNotesEditorWidget(unittest.TestCase):
    """Widget behaviour: load, edit, emit, apply without mutation."""

    @classmethod
    def setUpClass(cls):
        _ensure_app()

    def setUp(self):
        self.widget = NotesEditor()
        self.editor = self.widget.textEdit()
        self.widget.show()
        self.editor.setFocus()
        QApplication.processEvents()

    def tearDown(self):
        self.widget.close()
        self.widget.deleteLater()
        QApplication.processEvents()

    def test_set_and_get_notes_round_trip(self):
        self.widget.setNotes("hello")
        self.assertEqual(self.widget.notes(), "hello")
        self.assertFalse(self.widget.isModified())

    def test_programmatic_load_does_not_emit(self):
        emitted = []
        self.widget.notesChanged.connect(emitted.append)
        self.widget.setNotes("loaded")
        self.widget.setRecord(withNotes(_sample_record(), "from record"))
        QApplication.processEvents()
        self.assertEqual(emitted, [])
        self.assertEqual(self.widget.notes(), "from record")

    def test_typing_emits_and_marks_modified(self):
        emitted = []
        self.widget.notesChanged.connect(emitted.append)
        self.widget.setRecord(_sample_record())
        QTest.keyClicks(self.editor, "abc")
        QApplication.processEvents()
        self.assertEqual(self.widget.notes(), "abc")
        self.assertEqual(emitted[-1], "abc")
        self.assertTrue(self.widget.isModified())

    def test_apply_to_record_never_mutates_bound_record(self):
        record = _sample_record()
        snapshot = copy.deepcopy(record)
        self.widget.setRecord(record)
        QTest.keyClicks(self.editor, "edited")
        QApplication.processEvents()
        updated = self.widget.applyToRecord()
        self.assertEqual(record, snapshot)  # bound record untouched
        self.assertEqual(getNotes(updated), "edited")
        for key, value in snapshot.items():
            self.assertEqual(updated[key], value)
        self.assertIs(updated["nested"], record["nested"])

    def test_reloading_applied_record_clears_modified(self):
        self.widget.setRecord(_sample_record())
        QTest.keyClicks(self.editor, "x")
        QApplication.processEvents()
        self.assertTrue(self.widget.isModified())
        self.widget.setRecord(self.widget.applyToRecord())
        self.assertFalse(self.widget.isModified())

    def test_clear_notes_emits_empty(self):
        emitted = []
        self.widget.notesChanged.connect(emitted.append)
        self.widget.setRecord(_sample_record())
        self.widget.setNotes("something")
        emitted.clear()
        self.widget.clearNotes()
        QApplication.processEvents()
        self.assertEqual(self.widget.notes(), "")
        self.assertIn("", emitted)
        self.assertEqual(self.widget.applyToRecord(), _sample_record())

    def test_record_returns_copy(self):
        self.widget.setRecord(_sample_record())
        copy_out = self.widget.record()
        copy_out["injected"] = True
        self.assertNotIn("injected", self.widget.record())

    def test_invalid_inputs_raise(self):
        with self.assertRaises(NotesError):
            self.widget.setNotes(5)
        with self.assertRaises(NotesError):
            self.widget.setRecord([1, 2])
        with self.assertRaises(NotesError):
            NotesEditor(notes=5)


if __name__ == "__main__":
    unittest.main()
