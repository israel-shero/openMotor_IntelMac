"""
Standalone generic numeric text editor (UX-01, issue #258 upstream).

Why this exists: ``QDoubleSpinBox`` with ``setDecimals(8)`` (as used by
``PropertyEditor``) pre-fills text like ``0.00000000``. The spin box's
validator then rejects ordinary keystrokes — clicking after the decimal
point and typing ``1`` does nothing until the user first deletes some
pre-filled zeros (upstream reilleya/openMotor#258).

``NumericTextEditor`` is a plain ``QLineEdit``-based editor with
ordinary keyboard behaviour instead:

- the display shows the shortest round-trip decimal (``0``, ``0.1``),
  never zero-padded to a fixed number of decimals, so insertion,
  replacement, deletion and cursor navigation work everywhere;
- there is no restrictive validator: every keystroke is accepted while
  editing, values are parsed as they become valid, and invalid text
  never changes the underlying value;
- on editing finished, invalid text is restored to the last valid
  formatted value and valid out-of-range text is clamped to the
  optional bounds (``minimum``/``maximum``).

This widget is standalone and generic: it knows nothing about motors,
units or conversions. It is not yet wired into ``PropertyEditor``
(follow-up); its ``value()``/``setValue()``/``valueChanged`` interface
is intentionally spin-box-like to allow that later.
"""

import math

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QLineEdit, QVBoxLayout, QWidget

_ALLOWED_CHARS = set("0123456789+-.eE")


class NumericTextEditor(QWidget):

    valueChanged = pyqtSignal(float)

    def __init__(self, parent=None, value=0.0, minimum=None, maximum=None,
                 suffix=""):
        super(NumericTextEditor, self).__init__(parent)
        self._minimum = None if minimum is None else float(minimum)
        self._maximum = None if maximum is None else float(maximum)
        if (self._minimum is not None and self._maximum is not None
                and self._minimum > self._maximum):
            raise ValueError("minimum must not exceed maximum")
        self._suffix = suffix

        self._editor = QLineEdit(self)
        self._editor.textChanged.connect(self._onTextChanged)
        self._editor.editingFinished.connect(self._onEditingFinished)

        self.setLayout(QVBoxLayout())
        self.layout().setContentsMargins(0, 0, 0, 0)
        self.layout().addWidget(self._editor)

        self._lastValid = self._clamp(float(value))
        self._editor.setText(self._format(self._lastValid))

    # ---- public interface -------------------------------------------

    def lineEdit(self):
        return self._editor

    def text(self):
        return self._editor.text()

    def setText(self, text):
        self._editor.setText(text)

    def value(self):
        parsed = self._parse(self._editor.text())
        return self._lastValid if parsed is None else parsed

    def setValue(self, value):
        self._lastValid = self._clamp(float(value))
        self._editor.setText(self._format(self._lastValid))

    def isValid(self):
        parsed = self._parse(self._editor.text())
        return parsed is not None and not self._outOfRange(parsed)

    def minimum(self):
        return self._minimum

    def maximum(self):
        return self._maximum

    # ---- internals ---------------------------------------------------

    def _clamp(self, number):
        if self._minimum is not None:
            number = max(self._minimum, number)
        if self._maximum is not None:
            number = min(self._maximum, number)
        return number

    def _outOfRange(self, number):
        if self._minimum is not None and number < self._minimum:
            return True
        if self._maximum is not None and number > self._maximum:
            return True
        return False

    def _format(self, number):
        # Shortest round-trip decimal, without a trailing ".0".
        text = repr(float(number))
        if text.endswith(".0"):
            text = text[:-2]
        if self._suffix:
            text = "{} {}".format(text, self._suffix)
        return text

    def _parse(self, text):
        stripped = text.strip()
        if self._suffix and stripped.endswith(self._suffix):
            stripped = stripped[:-len(self._suffix)].strip()
        if not stripped or any(c not in _ALLOWED_CHARS for c in stripped):
            return None
        try:
            number = float(stripped)
        except ValueError:
            return None
        if not math.isfinite(number):
            return None
        return number

    def _onTextChanged(self, text):
        parsed = self._parse(text)
        if parsed is None or self._outOfRange(parsed):
            return
        if parsed != self._lastValid:
            self._lastValid = parsed
            self.valueChanged.emit(parsed)

    def _onEditingFinished(self):
        parsed = self._parse(self._editor.text())
        if parsed is None:
            self._editor.setText(self._format(self._lastValid))
            return
        clamped = self._clamp(parsed)
        self._editor.setText(self._format(clamped))
        if clamped != self._lastValid:
            self._lastValid = clamped
            self.valueChanged.emit(clamped)
