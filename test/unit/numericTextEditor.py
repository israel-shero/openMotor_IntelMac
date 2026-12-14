"""
test/unit/numericTextEditor.py — UX-01 generic numeric text editing.

Headless (Qt offscreen), arbitrary synthetic values only. Pins the
upstream #258 pathology (QDoubleSpinBox pre-filled to 8 decimals
rejects insertion after the decimal point) and verifies that the
standalone NumericTextEditor allows ordinary insertion, replacement,
deletion and keyboard navigation on prefilled fields.
"""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication, QDoubleSpinBox

    from uilib.widgets.numericTextEditor import (
        NumericTextEditor,
        parseNumberExpression,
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


@unittest.skipUnless(HAS_QT, "PyQt6 not available")
class TestNumericTextEditor(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _ensure_app()

    def setUp(self):
        self.widget = NumericTextEditor(value=0.0)
        self.line = self.widget.lineEdit()
        self.widget.show()
        self.line.setFocus()
        QApplication.processEvents()

    def tearDown(self):
        self.widget.close()
        self.widget.deleteLater()
        QApplication.processEvents()

    # ---- the upstream #258 scenario -----------------------------------

    def test_prefilled_display_is_trimmed_not_zero_padded(self):
        self.assertEqual(self.widget.text(), "0")  # not "0.00000000"
        self.widget.setValue(0.1)
        self.assertEqual(self.widget.text(), "0.1")
        self.widget.setValue(2.5)
        self.assertEqual(self.widget.text(), "2.5")

    def test_typing_decimal_part_into_prefilled_zero(self):
        # Upstream #258: value 0, click after ".", press "1".
        self.assertEqual(self.widget.text(), "0")
        self.line.setCursorPosition(1)
        QTest.keyClicks(self.line, ".1")
        QApplication.processEvents()
        self.assertEqual(self.widget.text(), "0.1")
        self.assertEqual(self.widget.value(), 0.1)

    def test_spinbox_pathology_documented_for_contrast(self):
        # The motivation: a decimals=8 spin box rejects the same
        # insertion. Pinned so the widget's reason to exist is tested.
        spin = QDoubleSpinBox()
        spin.setRange(0.0, 100.0)
        spin.setDecimals(8)
        spin.setValue(0.0)
        spin.show()
        line = spin.lineEdit()
        before = line.text()
        self.assertIn("00000000", before)
        line.setCursorPosition(before.index(".") + 1)
        line.insert("1")
        QApplication.processEvents()
        self.assertEqual(line.text(), before)  # keystroke rejected
        spin.close()
        spin.deleteLater()

    # ---- ordinary editing ---------------------------------------------

    def test_mid_text_insertion(self):
        self.widget.setValue(0.1)
        self.line.setCursorPosition(2)  # after "0."
        QTest.keyClicks(self.line, "2")
        QApplication.processEvents()
        self.assertEqual(self.widget.text(), "0.21")
        self.assertAlmostEqual(self.widget.value(), 0.21)

    def test_select_all_replacement(self):
        self.widget.setValue(3.25)
        self.line.selectAll()
        QTest.keyClicks(self.line, "2.5")
        QApplication.processEvents()
        self.assertEqual(self.widget.text(), "2.5")
        self.assertEqual(self.widget.value(), 2.5)

    def test_delete_all_then_type_fresh(self):
        self.widget.setValue(1.5)
        self.line.selectAll()
        QTest.keyClick(self.line, Qt.Key.Key_Delete)
        QApplication.processEvents()
        self.assertEqual(self.widget.text(), "")
        QTest.keyClicks(self.line, "7")
        QApplication.processEvents()
        self.assertEqual(self.widget.value(), 7.0)

    def test_keyboard_navigation(self):
        self.widget.setValue(12.5)
        self.line.setCursorPosition(0)
        QTest.keyClick(self.line, Qt.Key.Key_End)
        self.assertEqual(self.line.cursorPosition(), len("12.5"))
        QTest.keyClick(self.line, Qt.Key.Key_Home)
        self.assertEqual(self.line.cursorPosition(), 0)
        QTest.keyClick(self.line, Qt.Key.Key_Right)
        QTest.keyClick(self.line, Qt.Key.Key_Right)
        self.assertEqual(self.line.cursorPosition(), 2)
        QTest.keyClick(self.line, Qt.Key.Key_Left)
        self.assertEqual(self.line.cursorPosition(), 1)

    def test_backspace_and_delete(self):
        self.widget.setValue(0.1)
        self.line.setCursorPosition(3)  # after "0.1"
        QTest.keyClick(self.line, Qt.Key.Key_Backspace)
        self.assertEqual(self.widget.text(), "0.")
        self.line.setCursorPosition(1)
        QTest.keyClick(self.line, Qt.Key.Key_Delete)
        self.assertEqual(self.widget.text(), "0")

    # ---- validity, bounds, recovery -------------------------------------

    def test_invalid_text_never_changes_value(self):
        self.widget.setValue(2.5)
        emitted = []
        self.widget.valueChanged.connect(emitted.append)
        self.widget.setText("abc")
        self.assertFalse(self.widget.isValid())
        self.assertEqual(self.widget.value(), 2.5)
        self.assertEqual(emitted, [])
        # Editing finished restores the last valid formatted value.
        self.line.editingFinished.emit()
        QApplication.processEvents()
        self.assertEqual(self.widget.text(), "2.5")

    def test_empty_text_recovers_on_editing_finished(self):
        self.widget.setValue(1.5)
        self.line.selectAll()
        self.line.insert("")
        QTest.keyClick(self.line, Qt.Key.Key_Delete)
        self.line.editingFinished.emit()
        QApplication.processEvents()
        self.assertEqual(self.widget.text(), "1.5")

    def test_negative_and_fraction_intermediates(self):
        emitted = []
        self.widget.valueChanged.connect(emitted.append)
        self.line.selectAll()
        QTest.keyClicks(self.line, "-")
        QApplication.processEvents()
        self.assertEqual(emitted, [])  # "-" alone is not a value
        QTest.keyClicks(self.line, "1.5")
        QApplication.processEvents()
        self.assertEqual(self.widget.value(), -1.5)
        self.assertEqual(emitted[-1], -1.5)

    def test_scientific_and_leading_fraction_input(self):
        self.widget.setText(".5")
        self.assertTrue(self.widget.isValid())
        self.assertEqual(self.widget.value(), 0.5)
        self.widget.setText("1e3")
        self.assertEqual(self.widget.value(), 1000.0)

    def test_non_finite_and_decorated_text_rejected(self):
        self.widget.setValue(4.0)
        for bad in ("nan", "inf", "1_000", "1,5", "1.2.3", "--1"):
            with self.subTest(bad=bad):
                self.widget.setText(bad)
                self.assertFalse(self.widget.isValid())
                self.assertEqual(self.widget.value(), 4.0)

    def test_bounds_clamp_on_finish(self):
        widget = NumericTextEditor(value=5.0, minimum=0.0, maximum=10.0)
        widget.show()
        self.assertEqual(widget.value(), 5.0)
        widget.setValue(20.0)
        self.assertEqual(widget.value(), 10.0)  # clamped on set
        widget.setText("20")
        self.assertFalse(widget.isValid())  # valid syntax, out of range
        widget.lineEdit().editingFinished.emit()
        QApplication.processEvents()
        self.assertEqual(widget.text(), "10")
        widget.setText("-3")
        widget.lineEdit().editingFinished.emit()
        QApplication.processEvents()
        self.assertEqual(widget.text(), "0")
        widget.close()
        widget.deleteLater()

    def test_minimum_above_maximum_rejected(self):
        with self.assertRaises(ValueError):
            NumericTextEditor(minimum=10.0, maximum=0.0)

    def test_suffix_round_trip(self):
        widget = NumericTextEditor(value=0.0, suffix="in")
        widget.show()
        self.assertEqual(widget.text(), "0 in")
        widget.setValue(0.1)
        self.assertEqual(widget.text(), "0.1 in")
        self.assertEqual(widget.value(), 0.1)
        line = widget.lineEdit()
        line.setCursorPosition(3)  # after "0.1"
        QTest.keyClicks(line, "2")
        QApplication.processEvents()
        self.assertAlmostEqual(widget.value(), 0.12)
        widget.close()
        widget.deleteLater()

    def test_value_changed_emission(self):
        emitted = []
        self.widget.valueChanged.connect(emitted.append)
        self.widget.setValue(1.0)
        self.assertEqual(emitted, [])  # programmatic set does not emit
        self.line.selectAll()
        QTest.keyClicks(self.line, "3")
        QApplication.processEvents()
        self.assertIn(3.0, emitted)


@unittest.skipUnless(HAS_QT, "PyQt6 not available")
class TestFractionUnitEditor(unittest.TestCase):
    """UX-08: fractional/expression entry and per-field unit selector."""

    @classmethod
    def setUpClass(cls):
        _ensure_app()

    def setUp(self):
        self.widget = NumericTextEditor(value=0.0)
        self.line = self.widget.lineEdit()
        self.widget.show()
        self.line.setFocus()
        QApplication.processEvents()

    def tearDown(self):
        self.widget.close()
        self.widget.deleteLater()
        QApplication.processEvents()

    # ---- parser (direct) ----------------------------------------------

    def test_parser_decimals_and_fractions(self):
        cases = {
            ".5": 0.5, "1.": 1.0, "1e3": 1000.0, "-2.5": -2.5,
            "1/2": 0.5, "3/4": 0.75, "11/2": 5.5, "-1/2": -0.5,
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertAlmostEqual(parseNumberExpression(text), expected)

    def test_parser_mixed_numbers(self):
        cases = {"1 1/2": 1.5, "-1 1/2": -1.5, "2 3/4": 2.75,
                 "0 1/2": 0.5, "1 1/2+1": 2.5, "2*1 1/2": 3.0}
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertAlmostEqual(parseNumberExpression(text), expected)

    def test_parser_expressions(self):
        cases = {
            "1+2*3": 7.0, "(1+2)/4": 0.75, "10/4": 2.5,
            "1+1/2": 1.5, "2*(3+1)": 8.0, "8/2/2": 2.0,
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertAlmostEqual(parseNumberExpression(text), expected)

    def test_parser_rejections_with_messages(self):
        cases = [
            ("", "Enter a number"),
            ("abc", "Unexpected character"),
            ("1/0", "zero denominator"),
            ("1/(2-2)", "Division by zero"),
            ("1.2.3", "number"),
            ("1+", "ends unexpectedly"),
            ("(1+2", "closing"),
            ("--1", "number"),
            ("1_000", "Unexpected character"),
            ("1,5", "Unexpected character"),
            ("nan", "Unexpected character"),
            ("2(3)", "Unexpected"),
        ]
        for text, match in cases:
            with self.subTest(text=text):
                with self.assertRaisesRegex(ValueError, match):
                    parseNumberExpression(text)

    # ---- widget fractional entry ---------------------------------------

    def test_typing_fraction(self):
        emitted = []
        self.widget.valueChanged.connect(emitted.append)
        self.line.selectAll()
        QTest.keyClicks(self.line, "1/2")
        QApplication.processEvents()
        self.assertEqual(self.widget.value(), 0.5)
        self.assertIn(0.5, emitted)
        self.assertIsNone(self.widget.errorText())

    def test_typing_mixed_number_and_normalization(self):
        self.line.selectAll()
        QTest.keyClicks(self.line, "1 1/2")
        QApplication.processEvents()
        self.assertEqual(self.widget.value(), 1.5)
        self.line.editingFinished.emit()
        QApplication.processEvents()
        self.assertEqual(self.widget.text(), "1.5")

    def test_incomplete_expression_no_emission_with_feedback(self):
        emitted = []
        self.widget.valueChanged.connect(emitted.append)
        self.widget.setValue(3.0)
        emitted.clear()
        self.line.selectAll()
        QTest.keyClicks(self.line, "1")
        QApplication.processEvents()
        self.assertEqual(emitted, [1.0])  # valid intermediate emits
        emitted.clear()
        QTest.keyClicks(self.line, "/")
        QApplication.processEvents()
        self.assertEqual(emitted, [])  # incomplete fraction: no emission
        self.assertIsNotNone(self.widget.errorText())
        self.assertEqual(self.widget.value(), 1.0)  # last valid kept

    def test_invalid_feedback_and_recovery(self):
        self.widget.setValue(2.5)
        self.widget.setText("1/0")
        self.assertFalse(self.widget.isValid())
        self.assertIn("zero denominator", self.widget.errorText())
        self.assertEqual(self.widget.value(), 2.5)
        self.line.editingFinished.emit()
        QApplication.processEvents()
        self.assertEqual(self.widget.text(), "2.5")  # restored
        self.assertIn("zero denominator", self.widget.errorText())
        # Next valid edit clears the feedback.
        self.line.selectAll()
        QTest.keyClicks(self.line, "4")
        QApplication.processEvents()
        self.assertIsNone(self.widget.errorText())
        self.assertEqual(self.widget.value(), 4.0)

    def test_out_of_range_feedback(self):
        widget = NumericTextEditor(value=5.0, minimum=0.0, maximum=10.0)
        widget.show()
        widget.setText("20")
        self.assertFalse(widget.isValid())
        self.assertIn("outside the allowed range", widget.errorText())
        widget.close()
        widget.deleteLater()

    # ---- per-field unit selector ----------------------------------------

    FACTORS = {"mm": 1.0, "cm": 10.0, "in": 25.4}  # synthetic, per-mm

    def _converter(self, value, fromUnit, toUnit):
        return value * self.FACTORS[fromUnit] / self.FACTORS[toUnit]

    def _unit_widget(self, value=25.4):
        widget = NumericTextEditor(
            value=value, units=("mm", "cm", "in"), unit="in",
            canonicalUnit="mm", unitConverter=self._converter)
        widget.show()
        QApplication.processEvents()
        return widget

    def test_unit_display_conversion_and_preservation(self):
        widget = self._unit_widget(25.4)
        self.assertEqual(widget.text(), "1 in")
        self.assertEqual(widget.value(), 25.4)  # canonical mm
        values, units_seen = [], []
        widget.valueChanged.connect(values.append)
        widget.unitChanged.connect(units_seen.append)

        widget.setUnit("cm")
        self.assertEqual(widget.text(), "2.54 cm")
        self.assertEqual(widget.value(), 25.4)  # preserved exactly
        self.assertEqual(units_seen, ["cm"])
        self.assertEqual(values, [])  # canonical unchanged: no emission

        # Selector widget drives the same path.
        widget.unitSelector().setCurrentText("mm")
        QApplication.processEvents()
        self.assertEqual(widget.text(), "25.4 mm")
        self.assertEqual(widget.value(), 25.4)
        widget.close()
        widget.deleteLater()

    def test_editing_in_display_unit_converts_to_canonical(self):
        widget = self._unit_widget(0.0)
        line = widget.lineEdit()
        line.setFocus()
        line.selectAll()
        QTest.keyClicks(line, "2")
        QApplication.processEvents()
        self.assertAlmostEqual(widget.value(), 50.8)  # 2 in -> mm
        widget.setUnit("mm")
        self.assertEqual(widget.text(), "50.8 mm")
        widget.close()
        widget.deleteLater()

    def test_fraction_entry_in_display_unit(self):
        widget = self._unit_widget(0.0)
        widget.setUnit("mm")
        line = widget.lineEdit()
        line.setFocus()
        line.selectAll()
        QTest.keyClicks(line, "1 1/2")
        QApplication.processEvents()
        self.assertAlmostEqual(widget.value(), 1.5)
        widget.close()
        widget.deleteLater()

    def test_identity_units_without_converter(self):
        widget = NumericTextEditor(value=5.0, units=("a", "b"))
        widget.show()
        self.assertEqual(widget.text(), "5 a")
        widget.setUnit("b")
        self.assertEqual(widget.text(), "5 b")
        self.assertEqual(widget.value(), 5.0)
        widget.close()
        widget.deleteLater()

    def test_unit_validation(self):
        with self.assertRaises(ValueError):
            NumericTextEditor(units=("a", "b"), suffix="x")
        with self.assertRaises(ValueError):
            NumericTextEditor(units=("a", "b"), unit="zz")
        with self.assertRaises(ValueError):
            NumericTextEditor(units=("a", "b"), canonicalUnit="zz")
        with self.assertRaises(ValueError):
            NumericTextEditor(unit="a")  # unit args require units=
        widget = self._unit_widget(0.0)
        with self.assertRaises(ValueError):
            widget.setUnit("furlong")
        widget.close()
        widget.deleteLater()

    def test_bounds_are_canonical_with_units(self):
        widget = NumericTextEditor(
            value=0.0, minimum=0.0, maximum=25.4, units=("mm", "in"),
            unit="in", canonicalUnit="mm", unitConverter=self._converter)
        widget.show()
        widget.setText("2")  # 2 in = 50.8 mm > max
        self.assertFalse(widget.isValid())
        self.assertIn("outside the allowed range", widget.errorText())
        widget.lineEdit().editingFinished.emit()
        QApplication.processEvents()
        # Clamped to the canonical maximum (25.4 mm = 1 in).
        self.assertEqual(widget.text(), "1 in")
        self.assertEqual(widget.value(), 25.4)
        widget.close()
        widget.deleteLater()

    def test_converter_failure_is_invalid_edit_not_crash(self):
        def flaky_converter(value, fromUnit, toUnit):
            if (fromUnit, toUnit) == ("cm", "mm"):
                raise RuntimeError("no conversion available")
            return value * self.FACTORS[fromUnit] / self.FACTORS[toUnit]

        widget = NumericTextEditor(
            value=10.0, units=("mm", "cm"), unit="mm", canonicalUnit="mm",
            unitConverter=flaky_converter)
        widget.show()
        widget.setUnit("cm")  # mm -> cm works
        self.assertEqual(widget.text(), "1 cm")
        widget.setText("2")  # cm -> mm conversion fails on edit
        self.assertFalse(widget.isValid())
        self.assertIn("Unit conversion failed", widget.errorText())
        self.assertEqual(widget.value(), 10.0)
        widget.close()
        widget.deleteLater()


if __name__ == "__main__":
    unittest.main()
