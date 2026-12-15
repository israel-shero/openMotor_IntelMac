"""
test/unit/qtTestBase.py — GUI-QA-01 shared headless-Qt test scaffolding.

Previously duplicated in every Qt widget test module (numericTextEditor,
notesEditor, workspaceRecovery, errorPresentation, inertDocument,
editorHelp): setting ``QT_QPA_PLATFORM=offscreen``, a guarded PyQt6
import exposing ``HAS_QT``, a per-module ``_app``/``_ensure_app()``
singleton, and per-class ``setUpClass`` boilerplate. Centralising it
here keeps the established skip semantics intact — modules keep their
explicit ``@unittest.skipUnless(HAS_QT, ...)`` decorators and their
specific imports inside ``try``/``except ImportError`` — while giving
new generic-widget tests one import instead of copied scaffolding.

Rules for consumers (learned the hard way in PR #35): import this
module *before* any PyQt6 import (it sets the offscreen platform),
and keep any module-level fixtures built from guarded imports inside
the guard — on Qt-less imports they must never be evaluated.

This module is deliberately not star-imported from ``unit/__init__``;
test modules import it directly (relative, with a direct-execution
fallback).
"""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PyQt6.QtWidgets import QApplication

    HAS_QT = True
except ImportError:  # pragma: no cover - exercised only without PyQt6
    HAS_QT = False

__all__ = ["HAS_QT", "QtTestCase", "ensureQtApp"]

_app = None


def ensureQtApp():
    """Return the shared ``QApplication``, creating it on first use."""
    global _app
    if not HAS_QT:
        raise ImportError("PyQt6 is not available")
    if _app is None:
        _app = QApplication.instance() or QApplication([])
    return _app


class QtTestCase(unittest.TestCase):
    """``unittest.TestCase`` base that ensures a shared QApplication.

    Widget test classes inherit this instead of repeating
    ``setUpClass`` + a local ``_ensure_app()``. Keep the explicit
    ``@unittest.skipUnless(HAS_QT, ...)`` decorator on each concrete
    class so Qt-less runs skip with the usual message.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        ensureQtApp()
