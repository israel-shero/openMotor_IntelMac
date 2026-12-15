"""
test/unit/editorHelp.py — UX-05 editor help and keyboard accessibility.

Headless (Qt offscreen), synthetic widgets only. Verifies that
ordinary controls gain discoverable help (tooltip / What This Is /
accessible name + description), labels are buddied to their fields,
menu actions display and fire shortcuts, explicit Tab chains drive
keyboard traversal, and the help catalog lists entries with working
selection. No motor-parameter explanations are involved.
"""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QAction, QKeySequence
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import (
        QApplication,
        QCheckBox,
        QLabel,
        QLineEdit,
        QMenu,
        QPushButton,
        QVBoxLayout,
        QWidget,
    )

    from uilib.widgets.editorHelp import (
        HelpCatalogWidget,
        HelpEntry,
        HelpError,
        addShortcut,
        describeAction,
        describeControl,
        labelFor,
        setTabChain,
    )

    # Fixtures are built inside the guard: at module level they would
    # raise NameError on Qt-less imports, breaking harness collection
    # (the CI failure this fixes — see PR #35).
    NAME_ENTRY = HelpEntry(
        name="Name field",
        short="Type the display name",
        detail="Plain text. Press Tab to move to the next field.",
    )
    SAVE_ENTRY = HelpEntry(
        name="Save",
        short="Save the synthetic form",
        detail="Stores the form values. Shortcut: Ctrl+S.",
        shortcut="Ctrl+S",
    )

    HAS_QT = True
except ImportError:  # pragma: no cover - exercised only without PyQt6
    NAME_ENTRY = None
    SAVE_ENTRY = None
    HAS_QT = False


_app = None


def _ensure_app():
    global _app
    if _app is None:
        _app = QApplication.instance() or QApplication([])
    return _app


@unittest.skipUnless(HAS_QT, "PyQt6 not available")
class TestHelpBinding(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _ensure_app()

    def setUp(self):
        self.window = QWidget()
        self.edit = QLineEdit()
        self.window.show()
        QApplication.processEvents()

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        QApplication.processEvents()

    def test_describe_control_sets_all_help_surfaces(self):
        result = describeControl(self.edit, NAME_ENTRY)
        self.assertIs(result, self.edit)
        self.assertEqual(self.edit.toolTip(), "Type the display name")
        self.assertEqual(self.edit.whatsThis(),
                         "Plain text. Press Tab to move to the next field.")
        self.assertEqual(self.edit.accessibleName(), "Name field")
        self.assertEqual(self.edit.accessibleDescription(),
                         "Plain text. Press Tab to move to the next field.")

    def test_detail_falls_back_to_short(self):
        entry = HelpEntry(name="Plain", short="Just the short help")
        describeControl(self.edit, entry)
        self.assertEqual(self.edit.whatsThis(), "Just the short help")
        self.assertEqual(self.edit.accessibleDescription(), "Just the short help")

    def test_describe_control_validation(self):
        with self.assertRaises(HelpError):
            describeControl("not a widget", NAME_ENTRY)
        with self.assertRaises(HelpError):
            describeControl(self.edit, "not an entry")
        with self.assertRaises(HelpError):
            HelpEntry(name="", short="x")
        with self.assertRaises(HelpError):
            HelpEntry(name="x", short="  ")
        with self.assertRaises(HelpError):
            HelpEntry(name="x", short="y", detail=5)

    def test_label_for_buddies_field(self):
        label = labelFor("Display name", self.edit, parent=self.window)
        self.assertIsInstance(label, QLabel)
        self.assertIs(label.buddy(), self.edit)
        self.assertEqual(label.accessibleName(), "Display name")
        with self.assertRaises(HelpError):
            labelFor("", self.edit)
        with self.assertRaises(HelpError):
            labelFor("Text", "not a widget")


@unittest.skipUnless(HAS_QT, "PyQt6 not available")
class TestActionsAndShortcuts(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _ensure_app()

    def setUp(self):
        self.window = QWidget()
        self.menu = QMenu(self.window)
        self.action = QAction("Save", self.menu)
        self.menu.addAction(self.action)
        self.window.show()
        QApplication.processEvents()

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        QApplication.processEvents()

    def test_describe_action_sets_help_and_shortcut(self):
        result = describeAction(self.action, SAVE_ENTRY)
        self.assertIs(result, self.action)
        self.assertEqual(self.action.toolTip(), "Save the synthetic form")
        self.assertEqual(self.action.statusTip(), "Save the synthetic form")
        self.assertIn("Ctrl+S", self.action.whatsThis())
        self.assertEqual(self.action.shortcut(), QKeySequence("Ctrl+S"))

    def test_describe_action_without_shortcut(self):
        entry = HelpEntry(name="About", short="Show the about text")
        describeAction(self.action, entry)
        self.assertTrue(self.action.shortcut().isEmpty())

    def test_describe_action_invalid_shortcut_raises(self):
        entry = HelpEntry(name="Bad", short="Broken shortcut",
                          shortcut="Ctrl+Banana")
        with self.assertRaises(HelpError):
            describeAction(self.action, entry)

    def test_add_shortcut_validation(self):
        with self.assertRaises(HelpError):
            addShortcut(self.window, "Ctrl+Banana", lambda: None)
        with self.assertRaises(HelpError):
            addShortcut(self.window, "Ctrl+S", "not callable")

    def test_shortcut_fires_on_keypress(self):
        calls = []
        addShortcut(self.window, "Ctrl+S", lambda: calls.append(1))
        QTest.keyClick(self.window, Qt.Key.Key_S,
                       Qt.KeyboardModifier.ControlModifier)
        QApplication.processEvents()
        self.assertEqual(calls, [1])


@unittest.skipUnless(HAS_QT, "PyQt6 not available")
class TestTabChainAndCatalog(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _ensure_app()

    def setUp(self):
        self.window = QWidget()
        layout = QVBoxLayout(self.window)
        self.edit1 = QLineEdit()
        self.edit2 = QLineEdit()
        self.button = QPushButton("Apply")
        self.check = QCheckBox("Enabled")
        for widget in (self.edit1, self.edit2, self.button, self.check):
            layout.addWidget(widget)
        self.window.show()
        QApplication.processEvents()

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        QApplication.processEvents()

    def test_tab_chain_drives_traversal(self):
        chain = setTabChain([self.edit1, self.button, self.edit2, self.check])
        self.assertEqual(chain, [self.edit1, self.button, self.edit2, self.check])
        self.edit1.setFocus()
        QApplication.processEvents()
        self.assertIs(self.window.focusWidget(), self.edit1)
        QTest.keyClick(self.edit1, Qt.Key.Key_Tab)
        QApplication.processEvents()
        self.assertIs(self.window.focusWidget(), self.button)
        QTest.keyClick(self.button, Qt.Key.Key_Tab)
        QApplication.processEvents()
        self.assertIs(self.window.focusWidget(), self.edit2)

    def test_tab_chain_validation(self):
        with self.assertRaises(HelpError):
            setTabChain([self.edit1, "not a widget"])

    def _catalog(self):
        entries = [
            NAME_ENTRY,
            SAVE_ENTRY,
            HelpEntry(name="Enabled", short="Toggle the flag"),
        ]
        return HelpCatalogWidget(entries)

    def test_catalog_rows_and_detail(self):
        catalog = self._catalog()
        catalog.show()
        QApplication.processEvents()
        rows = [catalog.listWidget().item(i).text()
                for i in range(catalog.listWidget().count())]
        self.assertEqual(rows, ["Name field", "Save (Ctrl+S)", "Enabled"])
        # First entry auto-selected: detail shows short + detail help.
        detail = catalog.detailLabel().text()
        self.assertIn("Type the display name", detail)
        self.assertIn("Press Tab", detail)
        self.assertEqual(catalog.selectedEntry(), NAME_ENTRY)
        catalog.close()
        catalog.deleteLater()

    def test_catalog_selection_emits_and_shows_shortcut(self):
        catalog = self._catalog()
        catalog.show()
        emitted = []
        catalog.entrySelected.connect(emitted.append)
        self.assertTrue(catalog.selectEntry("Save"))
        QApplication.processEvents()
        self.assertEqual(emitted, ["Save"])
        detail = catalog.detailLabel().text()
        self.assertIn("Save the synthetic form", detail)
        self.assertIn("Shortcut: Ctrl+S", detail)
        self.assertFalse(catalog.selectEntry("No such entry"))
        catalog.close()
        catalog.deleteLater()

    def test_catalog_validation(self):
        with self.assertRaises(HelpError):
            HelpCatalogWidget([])
        with self.assertRaises(HelpError):
            HelpCatalogWidget([NAME_ENTRY, NAME_ENTRY])
        with self.assertRaises(HelpError):
            HelpCatalogWidget(["not an entry"])


@unittest.skipUnless(HAS_QT, "PyQt6 not available")
class TestSyntheticFormIntegration(unittest.TestCase):
    """All pieces together on one synthetic form (no motor semantics)."""

    @classmethod
    def setUpClass(cls):
        _ensure_app()

    def test_form_help_tab_order_and_shortcut(self):
        window = QWidget()
        layout = QVBoxLayout(window)
        nameEdit = QLineEdit()
        nameLabel = labelFor("Display name", nameEdit, parent=window)
        describeControl(nameEdit, NAME_ENTRY)
        saveButton = QPushButton("Save")
        describeControl(saveButton, SAVE_ENTRY)
        layout.addWidget(nameLabel)
        layout.addWidget(nameEdit)
        layout.addWidget(saveButton)

        saves = []
        addShortcut(window, "Ctrl+S", lambda: saves.append(1))
        setTabChain([nameEdit, saveButton])
        catalog = HelpCatalogWidget([NAME_ENTRY, SAVE_ENTRY])

        window.show()
        QApplication.processEvents()
        self.assertEqual(nameLabel.buddy(), nameEdit)
        self.assertEqual(saveButton.accessibleName(), "Save")

        nameEdit.setFocus()
        QTest.keyClick(nameEdit, Qt.Key.Key_Tab)
        QApplication.processEvents()
        self.assertIs(window.focusWidget(), saveButton)

        QTest.keyClick(window, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
        QApplication.processEvents()
        self.assertEqual(saves, [1])

        self.assertTrue(catalog.selectEntry("Save"))
        self.assertIn("Ctrl+S", catalog.detailLabel().text())

        catalog.close()
        catalog.deleteLater()
        window.close()
        window.deleteLater()
        QApplication.processEvents()


if __name__ == "__main__":
    unittest.main()
