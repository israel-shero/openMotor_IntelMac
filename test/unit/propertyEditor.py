"""
test/unit/propertyEditor.py — INT-02 PropertyEditor wiring tests.

Headless (Qt offscreen, via shared qtTestBase). Verifies the wired
behaviour at the PropertyEditor boundary: float properties edit
through NumericTextEditor (fraction entry, per-field unit switch,
canonical bounds/values preserved), other property types keep their
existing editors, and CollectionEditor rows get buddied labels
(UX-05) pointing at the editable field.

PropertyEditor imports TabularEditor, which needs the generated
``*_ui`` modules (absent from the repo; produced at packaging time).
The import is therefore guarded separately: where ui modules are
unavailable (e.g. bare CI checkout) these tests skip instead of
failing collection.
"""

import types
import unittest

try:
    from .qtTestBase import HAS_QT, QtTestCase
except ImportError:  # direct-module execution fallback
    from qtTestBase import HAS_QT, QtTestCase

try:
    from PyQt6.QtWidgets import QApplication, QLabel, QMainWindow, QSpinBox, QWidget

    import motorlib.grains
    import motorlib.nozzle
    import motorlib.properties
    from uilib.widgets.collectionEditor import CollectionEditor
    from uilib.widgets.grainPreviewWidget import GrainPreviewWidget
    from uilib.widgets.motorEditor import MotorEditor
    from uilib.widgets.numericTextEditor import NumericTextEditor
    from uilib.widgets.propertyEditor import PropertyEditor
    from uilib.widgets.responsiveLayout import readableMinimumWidth, textWidthPx

    HAS_EDITOR = True
except ImportError:  # pragma: no cover - missing generated ui modules
    HAS_EDITOR = False


class _MmPreferences:
    """Minimal preferences stand-in: display lengths in millimetres."""

    def getUnit(self, unit):
        return "mm" if unit == "m" else unit


@unittest.skipUnless(HAS_QT and HAS_EDITOR, "PyQt6/property editors unavailable")
class TestFloatPropertyWiring(QtTestCase):

    def setUp(self):
        self.parent = QWidget()
        self.parent.show()
        QApplication.processEvents()

    def tearDown(self):
        self.parent.close()
        self.parent.deleteLater()
        QApplication.processEvents()

    def _floatEditor(self, value=1.5, preferences=None, unit="m",
                     minimum=0.0, maximum=10.0):
        prop = motorlib.properties.FloatProperty(
            "Length", unit, minimum, maximum)
        prop.setValue(value)
        editor = PropertyEditor(self.parent, prop, preferences)
        editor.show()
        QApplication.processEvents()
        return editor

    def test_float_uses_numeric_text_editor_canonical(self):
        pe = self._floatEditor()
        self.assertIsInstance(pe.editor, NumericTextEditor)
        self.assertEqual(pe.editor.minimum(), 0.0)
        self.assertEqual(pe.editor.maximum(), 10.0)
        self.assertAlmostEqual(pe.getValue(), 1.5)

    def test_fraction_entry_in_canonical_units(self):
        pe = self._floatEditor()
        pe.editor.setText("1/2")
        QApplication.processEvents()
        self.assertAlmostEqual(pe.getValue(), 0.5)

    def test_unit_switch_preserves_canonical_value(self):
        pe = self._floatEditor()
        pe.editor.setText("1/2")
        QApplication.processEvents()
        pe.editor.setUnit("mm")
        QApplication.processEvents()
        self.assertEqual(pe.editor.text(), "500 mm")
        self.assertAlmostEqual(pe.getValue(), 0.5)
        pe.editor.setText("2500")
        QApplication.processEvents()
        self.assertAlmostEqual(pe.getValue(), 2.5)

    def test_preference_display_unit_applies(self):
        pe = self._floatEditor(preferences=_MmPreferences())
        self.assertEqual(pe.editor.unit(), "mm")
        self.assertEqual(pe.editor.text(), "1500 mm")
        self.assertAlmostEqual(pe.getValue(), 1.5)

    def test_dimensionless_float_without_unit_selector(self):
        pe = self._floatEditor(value=2.0, unit="", maximum=5.0)
        self.assertIsInstance(pe.editor, NumericTextEditor)
        self.assertEqual(pe.editor.units(), ())
        self.assertAlmostEqual(pe.getValue(), 2.0)

    def test_value_changed_propagates(self):
        pe = self._floatEditor()
        seen = []
        pe.valueChanged.connect(lambda: seen.append(True))
        pe.editor.setText("3.25")
        QApplication.processEvents()
        self.assertTrue(seen)

    def test_readable_floors_applied(self):
        # Regression (user report): values/labels cropped in narrow
        # panes. The wiring floors the line edit at ~12 digits and
        # the unit selector at its widest unit label.
        pe = self._floatEditor()
        line_edit = pe.editor.lineEdit()
        self.assertGreaterEqual(
            line_edit.minimumWidth(), readableMinimumWidth(line_edit, 12))
        selector = pe.editor.unitSelector()
        self.assertIsNotNone(selector)
        self.assertGreaterEqual(
            selector.minimumContentsLength(),
            max(len(u) for u in pe.editor.units()))

    def test_floor_covers_long_display_text(self):
        # Regression (INT-03): long values and long unit suffixes
        # cropped even with the 12-digit floor. The floor now covers
        # the actual display text length plus headroom.
        pe = self._floatEditor(value=0.03937007874015748)
        line_edit = pe.editor.lineEdit()
        self.assertGreaterEqual(
            line_edit.minimumWidth(),
            readableMinimumWidth(line_edit, len(line_edit.text()) + 2))
        pe2 = self._floatEditor(value=0.0, unit="(m*Pa)/s")
        line2 = pe2.editor.lineEdit()
        self.assertIn("(m*Pa)/s", line2.text())  # long unit suffix shown
        self.assertGreaterEqual(
            line2.minimumWidth(),
            readableMinimumWidth(line2, len(line2.text()) + 2))

    def test_int_property_unchanged(self):
        prop = motorlib.properties.IntProperty("Count", "", 0, 10)
        prop.setValue(3)
        pe = PropertyEditor(self.parent, prop, None)
        self.assertIsInstance(pe.editor, QSpinBox)
        self.assertEqual(pe.getValue(), 3)


@unittest.skipUnless(HAS_QT and HAS_EDITOR, "PyQt6/property editors unavailable")
class TestCollectionEditorLabelBuddy(QtTestCase):

    def test_row_label_buddies_numeric_line_edit(self):
        parent = QWidget()
        collection = CollectionEditor(parent, False)
        prop = motorlib.properties.FloatProperty("Length", "m", 0.0, 10.0)
        prop.setValue(1.5)
        collection.loadProperties(types.SimpleNamespace(props={"length": prop}))
        parent.show()
        QApplication.processEvents()
        labels = collection.findChildren(QLabel)
        self.assertEqual(len(labels), 1)
        pe = collection.propertyEditors["length"]
        self.assertIs(labels[0].buddy(), pe.editor.lineEdit())
        self.assertEqual(labels[0].accessibleName(), "Length:")
        # Regression: label text must have headroom, not a 1px fit.
        self.assertGreater(
            labels[0].minimumWidth(),
            textWidthPx(labels[0], labels[0].text()))
        self.assertAlmostEqual(collection.getProperties()["length"], 1.5)
        parent.close()
        parent.deleteLater()
        QApplication.processEvents()


@unittest.skipUnless(HAS_QT and HAS_EDITOR, "PyQt6/property editors unavailable")
class TestDiagramAlignment(QtTestCase):
    """INT-03: previews stay inline with inputs, without getting
    absurdly wide on large windows (grain preview is square)."""

    def _make_editor(self, obj, width=560, height=640):
        # No isDarkMode shim: preview widgets must tolerate the
        # plain test QApplication (regression guard).
        parent = QWidget()
        parent.resize(width, height)
        editor = MotorEditor(parent)
        editor.resize(width, height)
        editor.setPreferences(None)
        editor.loadObject(obj)
        parent.show()
        editor.show()
        QApplication.processEvents()
        return parent, editor

    def _close(self, parent):
        parent.close()
        parent.deleteLater()
        QApplication.processEvents()

    def _assert_centered(self, preview):
        # Preview sits in a stretch-spacer row spanning the stats
        # column; left/right gaps must be (about) equal, not flush left.
        row = preview.parentWidget()
        self.assertIsNotNone(row)
        left_gap = preview.x()
        right_gap = row.width() - (preview.x() + preview.width())
        self.assertGreater(left_gap, 0)
        self.assertAlmostEqual(left_gap, right_gap, delta=2)

    def test_nozzle_preview_capped_and_centered(self):
        parent, editor = self._make_editor(motorlib.nozzle.Nozzle())
        preview = editor.nozzlePreview
        self.assertTrue(preview.isVisible())
        stats_width = editor.stats.geometry().width()
        self.assertGreater(stats_width, 440)  # room to exceed the cap
        self.assertEqual(preview.width(), 440)  # capped, not stats-wide
        self.assertGreater(preview.width(), 330)  # beyond fixed .ui size
        self._assert_centered(preview)
        self._close(parent)

    def test_grain_preview_is_square(self):
        # INT-03 follow-up: round grains -> square preview, capped.
        grain = motorlib.grains.grainTypes["BATES"]()
        parent, editor = self._make_editor(grain)
        preview = editor.grainPreview
        self.assertTrue(preview.isVisible())
        self.assertEqual(preview.width(), preview.height())  # square
        self.assertLessEqual(preview.width(), 330)  # capped
        self.assertGreaterEqual(preview.width(), 175)
        self._assert_centered(preview)
        self._close(parent)

    def test_nozzle_preview_refits_on_resize(self):
        # Regression: diagram scale went stale when the pane was
        # resized (rescale only ran on load/tab change). The fit is
        # height-bound at the preview's fixed height, so assert the
        # resize handler schedules a refit (and the initial fit is
        # sane) rather than a particular scale after width changes.
        from PyQt6.QtCore import QSize
        from PyQt6.QtGui import QResizeEvent

        nozzle = motorlib.nozzle.Nozzle()
        nozzle.props["throat"].setValue(0.05)
        nozzle.props["exit"].setValue(0.1)
        nozzle.props["efficiency"].setValue(0.8)
        parent, editor = self._make_editor(nozzle, width=560, height=900)
        preview = editor.nozzlePreview
        view = preview.ui.tabCrossSection
        scene_rect = preview.scene.sceneRect()
        self.assertGreater(scene_rect.width(), 0)  # valid geometry drawn
        expected = min(view.viewport().width() / scene_rect.width(),
                       view.viewport().height() / scene_rect.height())
        self.assertAlmostEqual(view.transform().m11(), expected, delta=0.05 * expected)

        calls = []
        original_rescale = preview.rescale
        preview.rescale = lambda: (calls.append(1), original_rescale())
        preview.resizeEvent(QResizeEvent(QSize(320, 175), QSize(440, 175)))
        for _ in range(10):
            QApplication.processEvents()
        self.assertTrue(calls)  # resize scheduled a refit
        self._close(parent)

    def test_grain_preview_failure_surfaced(self):
        # Regression: _genData exceptions died silently in the
        # worker thread, leaving blank preview tabs. A default
        # (zero-valued) BATES grain raises in getRegressionData.
        widget = GrainPreviewWidget()
        widget.show()
        QApplication.processEvents()
        widget._genData(motorlib.grains.grainTypes["BATES"]())
        QApplication.processEvents()
        alerts = widget.ui.tabAlerts
        self.assertGreater(alerts.count(), 0)
        self.assertIn("Preview generation failed", alerts.item(0).text())
        self.assertEqual(widget.ui.tabWidget.currentIndex(), 0)  # Alerts tab
        widget.close()
        widget.deleteLater()
        QApplication.processEvents()

    def test_main_window_ui_motor_editor_layout(self):
        # Regression (startup QLayout warning): MainWindow.ui used
        # to give MotorEditor an empty layout that clashed with
        # CollectionEditor's own; the editor must keep exactly its
        # code-created layout (with the .ui's 4px left margin).
        from uilib.views.MainWindow_ui import Ui_MainWindow

        win = QMainWindow()
        ui = Ui_MainWindow()
        ui.setupUi(win)
        editor = ui.motorEditor
        self.assertIsNotNone(editor.layout())
        self.assertEqual(editor.layout().contentsMargins().left(), 4)
        win.close()
        win.deleteLater()
        QApplication.processEvents()


if __name__ == "__main__":
    unittest.main()
