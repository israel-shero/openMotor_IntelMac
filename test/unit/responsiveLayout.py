"""
test/unit/responsiveLayout.py — UX-09 responsive forms, readable text.

Headless (Qt offscreen, via shared qtTestBase), synthetic widgets and
values only. Verifies font-metric readable minimum widths (including
scaling with font size), QLabel clipping detection, and a
breakpoint-switching label/field form whose buddies, tab order, and
displayed values survive relayout at representative window sizes.
"""

import unittest

try:
    from .qtTestBase import HAS_QT, QtTestCase
except ImportError:  # direct-module execution fallback
    from qtTestBase import HAS_QT, QtTestCase

try:
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QFont
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication, QLabel, QLineEdit, QPushButton

    from uilib.widgets.numericTextEditor import NumericTextEditor
    from uilib.widgets.responsiveLayout import (
        ResponsiveError,
        ResponsiveStackForm,
        applyReadableMinimum,
        readableMinimumWidth,
        textClipped,
        textWidthPx,
    )
except ImportError:  # pragma: no cover - exercised only without PyQt6
    HAS_QT = False


def _fontWithPointSize(widget, points):
    font = QFont(widget.font())
    font.setPointSize(points)
    return font


@unittest.skipUnless(HAS_QT, "PyQt6 not available")
class TestReadableMinima(QtTestCase):

    def setUp(self):
        self.edit = QLineEdit()
        self.edit.show()
        QApplication.processEvents()

    def tearDown(self):
        self.edit.close()
        self.edit.deleteLater()
        QApplication.processEvents()

    def test_text_width_grows_with_characters(self):
        self.assertLess(textWidthPx(self.edit, "0"),
                        textWidthPx(self.edit, "00000000"))
        self.assertEqual(textWidthPx(self.edit, ""), 0)

    def test_readable_minimum_scales_with_chars_and_font(self):
        self.assertLess(readableMinimumWidth(self.edit, 4),
                        readableMinimumWidth(self.edit, 12))
        small = readableMinimumWidth(self.edit, 8)
        self.edit.setFont(_fontWithPointSize(self.edit, 24))
        self.assertGreater(readableMinimumWidth(self.edit, 8), small)

    def test_apply_readable_minimum_floors_but_never_lowers(self):
        needed = applyReadableMinimum(self.edit, 8)
        self.assertEqual(self.edit.minimumWidth(), needed)
        self.edit.setMinimumWidth(999)
        computed = applyReadableMinimum(self.edit, 4)
        self.assertLess(computed, 999)
        self.assertEqual(self.edit.minimumWidth(), 999)  # unchanged

    def test_helper_validation(self):
        for badChars in (0, -1, True, 1.5, "8"):
            with self.subTest(chars=badChars):
                with self.assertRaises(ResponsiveError):
                    readableMinimumWidth(self.edit, badChars)
        with self.assertRaises(ResponsiveError):
            readableMinimumWidth("not a widget", 8)
        with self.assertRaises(ResponsiveError):
            textWidthPx(self.edit, 5)

    def test_text_clipped_detection(self):
        label = QLabel("a fairly long piece of synthetic label text")
        label.setFixedWidth(40)
        label.show()
        QApplication.processEvents()
        self.assertTrue(textClipped(label))
        label.setFixedWidth(600)
        QApplication.processEvents()
        self.assertFalse(textClipped(label))
        label.setText("")
        self.assertFalse(textClipped(label))
        label.close()
        label.deleteLater()
        with self.assertRaises(ResponsiveError):
            textClipped(self.edit)


@unittest.skipUnless(HAS_QT, "PyQt6 not available")
class TestResponsiveStackForm(QtTestCase):

    def setUp(self):
        self.form = ResponsiveStackForm(breakpointWidth=420)
        self.edit1 = QLineEdit()
        self.edit2 = QLineEdit()
        self.button = QPushButton("Apply")
        self.form.addRow("First field", self.edit1, minChars=10)
        self.form.addRow("Second field", self.edit2)
        self.form.addRow("Action", self.button)

    def tearDown(self):
        self.form.close()
        self.form.deleteLater()
        QApplication.processEvents()

    def _showAt(self, width, height=240):
        self.form.resize(width, height)
        self.form.show()
        QApplication.processEvents()

    def test_wide_mode_side_by_side(self):
        self._showAt(640)
        self.assertFalse(self.form.isStacked())
        label, field = self.form.labels()[0], self.form.fields()[0]
        self.assertLess(label.pos().x(), field.pos().x())
        self.assertEqual(label.pos().y(), field.pos().y())

    def test_stacks_below_breakpoint_and_restores(self):
        self._showAt(640)
        self._showAt(300)  # below the 420 breakpoint
        self.assertTrue(self.form.isStacked())
        label, field = self.form.labels()[0], self.form.fields()[0]
        self.assertLess(label.pos().y(), field.pos().y())  # label above field
        self._showAt(700)  # widen again
        self.assertFalse(self.form.isStacked())
        self.assertLess(label.pos().x(), field.pos().x())
        self.assertEqual(label.pos().y(), field.pos().y())

    def test_buddy_and_tab_order_survive_switches(self):
        self._showAt(640)
        label = self.form.labels()[0]
        self.assertIs(label.buddy(), self.edit1)
        self._showAt(300)
        self.assertIs(label.buddy(), self.edit1)
        self.edit1.setFocus()
        QApplication.processEvents()
        QTest.keyClick(self.edit1, Qt.Key.Key_Tab)
        QApplication.processEvents()
        self.assertIs(self.form.focusWidget(), self.edit2)

    def test_readable_minimum_kept_when_stacked(self):
        self._showAt(320)
        self.assertTrue(self.form.isStacked())
        expected = readableMinimumWidth(self.edit1, 10)
        self.assertEqual(self.edit1.minimumWidth(), expected)
        self.assertGreaterEqual(self.edit1.width(), expected)

    def test_font_scaling_grows_field_minimum(self):
        small = self.edit1.minimumWidth()
        self.edit1.setFont(_fontWithPointSize(self.edit1, 22))
        applyReadableMinimum(self.edit1, 10)
        self.assertGreater(self.edit1.minimumWidth(), small)

    def test_validation(self):
        for bad in (0, -5, True, "420"):
            with self.subTest(breakpoint=bad):
                with self.assertRaises(ResponsiveError):
                    ResponsiveStackForm(breakpointWidth=bad)
        with self.assertRaises(ResponsiveError):
            self.form.addRow("Bad field", "not a widget")
        with self.assertRaises(ResponsiveError):
            self.form.addRow("", QLineEdit())
        with self.assertRaises(ResponsiveError):
            self.form.addRow("Bad chars", QLineEdit(), minChars=0)

    def test_accessors(self):
        self.assertEqual(self.form.breakpointWidth(), 420)
        self.assertEqual(self.form.rowCount(), 3)
        self.assertEqual(self.form.fields(), [self.edit1, self.edit2, self.button])
        self.assertEqual([label.text() for label in self.form.labels()],
                         ["First field", "Second field", "Action"])


@unittest.skipUnless(HAS_QT, "PyQt6 not available")
class TestNumericEditorIntegration(QtTestCase):
    """UX-08 numeric editor keeps readable width + text through relayout."""

    def test_numeric_editor_readable_at_narrow_width(self):
        form = ResponsiveStackForm(breakpointWidth=420)
        editor = NumericTextEditor(value=1.5)
        form.addRow("Value", editor, minChars=12)
        form.resize(300, 160)
        form.show()
        QApplication.processEvents()
        self.assertTrue(form.isStacked())
        self.assertEqual(editor.minimumWidth(), readableMinimumWidth(editor, 12))
        self.assertGreaterEqual(editor.width(), editor.minimumWidth())
        self.assertEqual(editor.text(), "1.5")  # displayed text preserved
        form.resize(640, 160)
        QApplication.processEvents()
        self.assertFalse(form.isStacked())
        self.assertEqual(editor.text(), "1.5")
        form.close()
        form.deleteLater()
        QApplication.processEvents()


if __name__ == "__main__":
    unittest.main()
