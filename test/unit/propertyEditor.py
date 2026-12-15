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
    from PyQt6.QtWidgets import QApplication, QLabel, QSpinBox, QWidget

    import motorlib.properties
    from uilib.widgets.collectionEditor import CollectionEditor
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


if __name__ == "__main__":
    unittest.main()
