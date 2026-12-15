"""
test/unit/layoutGuard.py — UX-07 generic Qt layout warning review.

Headless (Qt offscreen, via shared qtTestBase), synthetic widgets
only. Documents that the upstream #20 double-layout warning pattern
("Attempting to set/add QLayout ... which already has a layout")
still reproduces generically on current Qt, and that the standalone
``ensureLayout`` guard installs/adopts a single layout warning-free
in both assignment orders (widget-init first, ui-setup first).
"""

import contextlib
import unittest

try:
    from .qtTestBase import HAS_QT, QtTestCase
except ImportError:  # direct-module execution fallback
    from qtTestBase import HAS_QT, QtTestCase

try:
    from PyQt6.QtCore import qInstallMessageHandler
    from PyQt6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

    from uilib.widgets.layoutGuard import (
        LayoutGuardError,
        ensureLayout,
        existingLayout,
        hasLayout,
    )

    class _PromotedLike(QWidget):
        """Mimics a promoted widget whose __init__ installs its own layout."""

        def __init__(self, parent=None):
            super().__init__(parent)
            self.setLayout(QVBoxLayout())

except ImportError:  # pragma: no cover - exercised only without PyQt6
    HAS_QT = False
    _PromotedLike = None


@contextlib.contextmanager
def capturedQtMessages():
    """Collect Qt messages emitted inside the block; restores handler."""
    messages = []
    previous = qInstallMessageHandler(
        lambda mode, context, message: messages.append(message))
    try:
        yield messages
    finally:
        qInstallMessageHandler(previous)


def layoutWarnings(messages):
    return [m for m in messages if "layout" in m.lower()]


@unittest.skipUnless(HAS_QT, "PyQt6 not available")
class TestUpstreamWarningReproduction(QtTestCase):
    """The #20 pattern, reproduced generically (documentation tests)."""

    def test_second_setLayout_warns(self):
        widget = _PromotedLike()
        with capturedQtMessages() as messages:
            widget.setLayout(QVBoxLayout())  # simulated generated-ui step
        QApplication.processEvents()
        self.assertTrue(
            any("already has a layout" in m for m in layoutWarnings(messages)),
            messages)
        widget.deleteLater()

    def test_layout_constructor_with_parent_warns(self):
        widget = QWidget()
        widget.setLayout(QVBoxLayout())
        with capturedQtMessages() as messages:
            QVBoxLayout(widget)  # upstream #20 wording: "add QLayout"
        QApplication.processEvents()
        self.assertTrue(
            any("Attempting to add QLayout" in m for m in layoutWarnings(messages)),
            messages)
        widget.deleteLater()


@unittest.skipUnless(HAS_QT, "PyQt6 not available")
class TestEnsureLayout(QtTestCase):

    def setUp(self):
        self.widget = QWidget()
        self.widget.show()
        QApplication.processEvents()

    def tearDown(self):
        self.widget.close()
        self.widget.deleteLater()
        QApplication.processEvents()

    def test_installs_when_absent(self):
        self.assertFalse(hasLayout(self.widget))
        self.assertIsNone(existingLayout(self.widget))
        layout = QVBoxLayout()
        with capturedQtMessages() as messages:
            result = ensureLayout(self.widget, layout)
        QApplication.processEvents()
        self.assertIs(result, layout)
        self.assertIs(self.widget.layout(), layout)
        self.assertTrue(hasLayout(self.widget))
        self.assertEqual(layoutWarnings(messages), [])

    def test_adopts_existing_and_is_warning_free(self):
        first = QVBoxLayout()
        self.widget.setLayout(first)
        child = QLabel("synthetic child")
        first.addWidget(child)
        with capturedQtMessages() as messages:
            result = ensureLayout(self.widget, QVBoxLayout())
        QApplication.processEvents()  # flush redundant layout deletion
        self.assertIs(result, first)
        self.assertIs(self.widget.layout(), first)
        self.assertIs(first.itemAt(0).widget(), child)  # contents preserved
        self.assertEqual(layoutWarnings(messages), [])

    def test_idempotent_and_same_layout(self):
        layout = QVBoxLayout()
        ensureLayout(self.widget, layout)
        with capturedQtMessages() as messages:
            self.assertIs(ensureLayout(self.widget, layout), layout)
            self.assertIs(ensureLayout(self.widget, QVBoxLayout()), layout)
        QApplication.processEvents()
        self.assertEqual(layoutWarnings(messages), [])

    def test_validation(self):
        with self.assertRaises(LayoutGuardError):
            ensureLayout("not a widget", QVBoxLayout())
        with self.assertRaises(LayoutGuardError):
            ensureLayout(self.widget, QWidget())
        with self.assertRaises(LayoutGuardError):
            ensureLayout(self.widget, None)
        with self.assertRaises(LayoutGuardError):
            existingLayout(None)

    def test_promoted_widget_pattern_both_orders(self):
        # Order 1: widget-init layout first, generated-ui layout second.
        widget = _PromotedLike()
        initLayout = widget.layout()
        with capturedQtMessages() as messages:
            adopted = ensureLayout(widget, QVBoxLayout())
        QApplication.processEvents()
        self.assertIs(adopted, initLayout)
        self.assertEqual(layoutWarnings(messages), [])
        widget.deleteLater()

        # Order 2: ui layout (with margin) first, widget-init second.
        seeded = QWidget()
        uiLayout = QVBoxLayout()
        uiLayout.setContentsMargins(4, 0, 0, 0)
        seeded.setLayout(uiLayout)
        with capturedQtMessages() as messages:
            adopted = ensureLayout(seeded, QVBoxLayout())
        QApplication.processEvents()
        self.assertIs(adopted, uiLayout)
        self.assertEqual(uiLayout.contentsMargins().left(), 4)
        self.assertEqual(layoutWarnings(messages), [])
        seeded.deleteLater()


if __name__ == "__main__":
    unittest.main()
