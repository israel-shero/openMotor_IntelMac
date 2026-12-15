"""
test/unit/workspaceRecovery.py — UX-06 workspace recovery and browsing.

Headless (Qt offscreen), synthetic inert values only. Covers atomic
writes, generic preference/layout recovery over defaults (missing and
corrupt files), MRU inert-record persistence, and restart behaviour
(fresh instances reloaded from disk), plus the inert record browser
widget. No motor configurations or simulation results are involved.
"""

import json
import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PyQt6.QtWidgets import QApplication

    from uilib.widgets.workspaceRecovery import (
        InertRecordBrowser,
        RecentRecords,
        WorkspaceError,
        atomicWriteJson,
        atomicWriteText,
        loadLayout,
        loadPreferences,
        saveLayout,
        savePreferences,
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


def _defaults():
    return {"theme": "system", "recentCount": 5, "nested": {"ratio": 1.5}}


class _TempDirCase(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.dir = self._tmpdir.name

    def tearDown(self):
        self._tmpdir.cleanup()

    def path(self, name="workspace.json"):
        return os.path.join(self.dir, name)


@unittest.skipUnless(HAS_QT, "PyQt6 not available")
class TestAtomicWrite(_TempDirCase):

    def test_write_and_replace_round_trip(self):
        target = self.path()
        atomicWriteText(target, "first")
        atomicWriteJson(target, {"a": 1})
        with open(target, encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), {"a": 1})
        # No temporary leftovers in the directory.
        self.assertEqual(os.listdir(self.dir), ["workspace.json"])

    def test_failed_write_preserves_existing_file(self):
        target = self.path()
        atomicWriteText(target, "original")
        # Parent path is a regular file: the temp write must fail and
        # the pre-existing file must be byte-identical afterwards.
        with self.assertRaises(WorkspaceError):
            atomicWriteText(os.path.join(target, "child.json"), "boom")
        with open(target, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "original")
        self.assertEqual(os.listdir(self.dir), ["workspace.json"])

    def test_unserializable_json_preserves_existing_file(self):
        target = self.path()
        atomicWriteText(target, "original")
        with self.assertRaises(WorkspaceError):
            atomicWriteJson(target, {"bad": {1, 2, 3}})
        with open(target, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "original")

    def test_invalid_arguments_raise(self):
        with self.assertRaises(WorkspaceError):
            atomicWriteText(self.path(), 5)
        with self.assertRaises(WorkspaceError):
            atomicWriteText(5, "text")


@unittest.skipUnless(HAS_QT, "PyQt6 not available")
class TestPreferenceRecovery(_TempDirCase):
    """Restart + failure behaviour for generic preference values."""

    def test_missing_file_yields_isolated_defaults_copy(self):
        defaults = _defaults()
        loaded = loadPreferences(self.path("absent.json"), defaults)
        self.assertEqual(loaded, defaults)
        loaded["nested"]["ratio"] = 9.9  # must not alias caller's defaults
        self.assertEqual(defaults["nested"]["ratio"], 1.5)

    def test_restart_reloads_saved_values_over_defaults(self):
        target = self.path()
        savePreferences(target, {"theme": "dark", "futureKey": [1, 2]})
        # Fresh read (simulated restart): stored keys win, unknown keys
        # preserved, new defaults fill in.
        loaded = loadPreferences(target, _defaults())
        self.assertEqual(loaded["theme"], "dark")
        self.assertEqual(loaded["futureKey"], [1, 2])
        self.assertEqual(loaded["recentCount"], 5)
        self.assertEqual(loaded["nested"], {"ratio": 1.5})

    def test_corrupt_file_recovers_defaults_and_backs_up(self):
        target = self.path()
        with open(target, "w", encoding="utf-8") as fh:
            fh.write("{not valid json")
        loaded = loadPreferences(target, _defaults())
        self.assertEqual(loaded, _defaults())
        self.assertFalse(os.path.exists(target))  # moved aside
        with open(target + ".bak", encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "{not valid json")

    def test_non_object_json_recovers_defaults(self):
        target = self.path()
        with open(target, "w", encoding="utf-8") as fh:
            fh.write("[1, 2, 3]")
        self.assertEqual(loadPreferences(target, _defaults()), _defaults())
        self.assertTrue(os.path.exists(target + ".bak"))

    def test_invalid_defaults_raise(self):
        with self.assertRaises(WorkspaceError):
            loadPreferences(self.path(), [("theme", "dark")])
        with self.assertRaises(WorkspaceError):
            savePreferences(self.path(), "not a mapping")


@unittest.skipUnless(HAS_QT, "PyQt6 not available")
class TestLayoutPersistence(_TempDirCase):

    def test_round_trip(self):
        target = self.path("layout.json")
        layout = {"width": 800, "height": 600, "selectedKey": "rec-a"}
        saveLayout(target, layout)
        self.assertEqual(loadLayout(target), layout)

    def test_missing_yields_default_or_empty(self):
        self.assertEqual(loadLayout(self.path("absent.json")), {})
        default = {"width": 100}
        loaded = loadLayout(self.path("absent.json"), default=default)
        self.assertEqual(loaded, default)

    def test_corrupt_yields_default_and_backs_up(self):
        target = self.path("layout.json")
        with open(target, "w", encoding="utf-8") as fh:
            fh.write("### broken")
        self.assertEqual(loadLayout(target, default={"x": 1}), {"x": 1})
        self.assertTrue(os.path.exists(target + ".bak"))


@unittest.skipUnless(HAS_QT, "PyQt6 not available")
class TestRecentRecords(_TempDirCase):

    def _sample(self):
        recent = RecentRecords(maxItems=3)
        recent.touch("a", {"title": "Alpha", "v": 1})
        recent.touch("b", {"title": "Beta", "v": 2})
        recent.touch("c", {"title": "Gamma", "v": 3})
        return recent

    def test_mru_order_dedupe_and_cap(self):
        recent = self._sample()
        self.assertEqual(recent.keys(), ["c", "b", "a"])
        recent.touch("a", {"title": "Alpha2", "v": 10})  # dedupe -> front
        self.assertEqual(recent.keys(), ["a", "c", "b"])
        self.assertEqual(recent.get("a"), {"title": "Alpha2", "v": 10})
        recent.touch("d", {"title": "Delta", "v": 4})  # cap trims oldest
        self.assertEqual(recent.keys(), ["d", "a", "c"])
        self.assertEqual(len(recent), 3)

    def test_records_are_isolated_copies(self):
        recent = self._sample()
        out = recent.get("a")
        out["v"] = 999
        self.assertEqual(recent.get("a")["v"], 1)
        source = {"title": "S", "nested": {"x": 1}}
        recent.touch("s", source)
        source["nested"]["x"] = 2
        self.assertEqual(recent.get("s")["nested"]["x"], 1)

    def test_remove_and_clear(self):
        recent = self._sample()
        self.assertTrue(recent.remove("b"))
        self.assertFalse(recent.remove("b"))
        self.assertEqual(recent.keys(), ["c", "a"])
        recent.clear()
        self.assertEqual(len(recent), 0)

    def test_restart_round_trip(self):
        recent = self._sample()
        target = self.path("recent.json")
        recent.save(target)
        loaded = RecentRecords.loadFrom(target, maxItems=3)
        self.assertEqual(loaded.keys(), recent.keys())
        self.assertEqual(loaded.records(), recent.records())

    def test_missing_and_corrupt_files_recover_empty(self):
        self.assertEqual(len(RecentRecords.loadFrom(self.path("absent.json"))), 0)
        target = self.path("recent.json")
        with open(target, "w", encoding="utf-8") as fh:
            fh.write("corrupt!!")
        self.assertEqual(len(RecentRecords.loadFrom(target)), 0)
        self.assertTrue(os.path.exists(target + ".bak"))

    def test_malformed_entries_skipped_valid_kept(self):
        target = self.path("recent.json")
        payload = {"records": [
            {"key": "good", "record": {"title": "Good"}},
            {"key": 7, "record": {}},
            {"record": {}},
            "junk",
            {"key": "alsogood", "record": {"v": 2}},
        ]}
        atomicWriteJson(target, payload)
        loaded = RecentRecords.loadFrom(target)
        self.assertEqual(loaded.keys(), ["good", "alsogood"])

    def test_validation_errors(self):
        recent = RecentRecords()
        with self.assertRaises(WorkspaceError):
            recent.touch(5, {})
        with self.assertRaises(WorkspaceError):
            recent.touch("k", [1, 2])
        with self.assertRaises(WorkspaceError):
            RecentRecords(maxItems=-1)
        with self.assertRaises(WorkspaceError):
            RecentRecords(maxItems=True)


@unittest.skipUnless(HAS_QT, "PyQt6 not available")
class TestInertRecordBrowser(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _ensure_app()

    def setUp(self):
        self.widget = InertRecordBrowser()
        self.widget.show()
        QApplication.processEvents()

    def tearDown(self):
        self.widget.close()
        self.widget.deleteLater()
        QApplication.processEvents()

    def _populate(self):
        recent = RecentRecords()
        recent.touch("b", {"v": 2})  # no title -> falls back to key
        recent.touch("a", {"title": "Alpha", "v": 1})  # most recent first
        self.widget.setRecords(recent)

    def test_rows_show_title_or_key(self):
        self._populate()
        rows = [self.widget.listWidget().item(i).text() for i in range(2)]
        self.assertEqual(rows, ["Alpha", "b"])  # MRU order preserved

    def test_selection_emits_isolated_copy(self):
        self._populate()
        emitted = []
        self.widget.recordSelected.connect(emitted.append)
        self.widget.listWidget().setCurrentRow(0)
        QApplication.processEvents()
        self.assertEqual(emitted, [{"title": "Alpha", "v": 1}])
        emitted[0]["v"] = 999  # must not reach stored records
        self.assertEqual(self.widget.selectedRecord(), {"title": "Alpha", "v": 1})

    def test_layout_round_trip_restores_selection(self):
        self._populate()
        self.widget.listWidget().setCurrentRow(1)
        QApplication.processEvents()
        layout = self.widget.saveLayout()
        self.assertEqual(layout, {"selectedKey": "b"})

        other = InertRecordBrowser()
        other.show()
        fresh = RecentRecords()
        fresh.touch("a", {"title": "Alpha", "v": 1})
        fresh.touch("b", {"v": 2})
        other.setRecords(fresh)
        self.assertTrue(other.restoreLayout(layout))
        self.assertEqual(other.selectedKey(), "b")
        other.close()
        other.deleteLater()

    def test_restore_unknown_key_is_false_without_crash(self):
        self._populate()
        self.assertFalse(self.widget.restoreLayout({"selectedKey": "nope"}))
        self.assertFalse(self.widget.restoreLayout({}))
        with self.assertRaises(WorkspaceError):
            self.widget.restoreLayout([("selectedKey", "a")])

    def test_empty_browser(self):
        self.assertEqual(self.widget.count(), 0)
        self.assertIsNone(self.widget.selectedKey())
        self.assertIsNone(self.widget.selectedRecord())
        self.assertFalse(self.widget.restoreLayout({"selectedKey": "a"}))

    def test_invalid_records_raise(self):
        with self.assertRaises(WorkspaceError):
            self.widget.setRecords([(5, {})])
        with self.assertRaises(WorkspaceError):
            self.widget.setRecords([("k", [1, 2])])


if __name__ == "__main__":
    unittest.main()
