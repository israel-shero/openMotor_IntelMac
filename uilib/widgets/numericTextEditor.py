"""
Standalone generic numeric text editor (UX-01, issue #258 upstream;
UX-08 per-field units and fractional/expression entry).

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
  optional bounds (``minimum``/``maximum``, in canonical units).

UX-08 additions (still standalone and generic):

- Fractional and simple-expression entry: decimals, fractions
  (``1/2``), mixed numbers (``1 1/2``), and ``+ - * /`` expressions
  with parentheses (``(1+2)/4``), parsed by a small safe parser (no
  ``eval``). Denominator/division by zero and malformed text are
  rejected with a readable message available via :meth:`errorText`;
  the underlying value is never changed by invalid text.
- Optional per-field unit selector: pass ``units=(...)`` plus a
  ``converter(value, from_unit, to_unit)`` callable and the display
  unit can be changed independently of any global preference. The
  canonical value is preserved exactly across unit changes (no
  ``valueChanged`` emission); ``unitChanged`` is emitted instead.
  Without a converter, units are display labels with identity
  conversion. ``value()``/``setValue()`` always use canonical units.

This widget knows nothing about motors or scientific conversions. It
is not yet wired into ``PropertyEditor`` (follow-up); its
``value()``/``setValue()``/``valueChanged`` interface is intentionally
spin-box-like to allow that later.
"""

import math
import re

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

_NUMBER_RE = re.compile(r"(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")
_FRACTION_RE = re.compile(r"\d+/\d+")


class _ExpressionError(ValueError):
    """Internal parse failure carrying a user-readable message."""


class _Token:
    __slots__ = ("kind", "text", "start", "end")

    def __init__(self, kind, text, start, end):
        self.kind = kind      # 'number', 'fraction', or the operator char
        self.text = text
        self.start = start
        self.end = end


def _tokenize(text):
    tokens = []
    pos = 0
    while pos < len(text):
        ch = text[pos]
        if ch.isspace():
            pos += 1
            continue
        if ch in "+-*/()":
            tokens.append(_Token(ch, ch, pos, pos + 1))
            pos += 1
            continue
        fraction = _FRACTION_RE.match(text, pos)
        if fraction:
            tokens.append(_Token("fraction", fraction.group(0),
                                 pos, fraction.end()))
            pos = fraction.end()
            continue
        number = _NUMBER_RE.match(text, pos)
        if number:
            tokens.append(_Token("number", number.group(0),
                                 pos, number.end()))
            pos = number.end()
            continue
        raise _ExpressionError(
            "Unexpected character {!r}; enter a decimal, a fraction "
            "like 1/2 or 1 1/2, or a simple expression.".format(ch))
    return tokens


class _ExpressionParser:
    """Recursive-descent parser for one numeric expression string."""

    def __init__(self, tokens):
        self._tokens = tokens
        self._pos = 0

    def parse(self):
        if not self._tokens:
            raise _ExpressionError(
                "Enter a number, a fraction like 1/2, or a simple "
                "expression.")
        value = self._parseExpression()
        leftover = self._peek()
        if leftover is not None:
            raise _ExpressionError(
                "Unexpected {!r} after the number; check the "
                "expression.".format(leftover.text))
        return value

    def _peek(self):
        if self._pos < len(self._tokens):
            return self._tokens[self._pos]
        return None

    def _advance(self):
        token = self._peek()
        self._pos += 1
        return token

    def _parseExpression(self):
        value = self._parseTerm()
        while True:
            token = self._peek()
            if token is None or token.kind not in ("+", "-"):
                return value
            self._advance()
            rhs = self._parseTerm()
            value = value + rhs if token.kind == "+" else value - rhs

    def _parseTerm(self):
        value = self._parseFactor()
        while True:
            token = self._peek()
            if token is None or token.kind not in ("*", "/"):
                return value
            self._advance()
            rhs = self._parseFactor()
            if token.kind == "*":
                value = value * rhs
            else:
                if rhs == 0:
                    raise _ExpressionError("Division by zero.")
                value = value / rhs

    def _parseFactor(self):
        token = self._peek()
        if token is not None and token.kind in ("+", "-"):
            # Exactly one leading sign; atom may not start with a sign,
            # so "--1" is rejected as malformed.
            self._advance()
            value = self._parseAtom()
            return -value if token.kind == "-" else value
        return self._parseAtom()

    def _parseAtom(self):
        token = self._peek()
        if token is None:
            raise _ExpressionError(
                "Expression ends unexpectedly; enter a number after "
                "the operator.")
        if token.kind == "(":
            self._advance()
            value = self._parseExpression()
            closing = self._peek()
            if closing is None or closing.kind != ")":
                raise _ExpressionError("Missing closing ')'.")
            self._advance()
            return value
        if token.kind == "fraction":
            self._advance()
            return self._fractionValue(token)
        if token.kind == "number":
            self._advance()
            whole = float(token.text)
            # Mixed number: integer token, whitespace, fraction token
            # (e.g. "1 1/2" = 1.5). No whitespace -> plain number, and
            # a following fraction is then unexpected trailing input.
            nxt = self._peek()
            if ("." not in token.text and "e" not in token.text.lower()
                    and nxt is not None and nxt.kind == "fraction"
                    and nxt.start > token.end):
                following = self._tokens[self._pos + 1] \
                    if self._pos + 1 < len(self._tokens) else None
                gap_after = (following is not None
                             and following.start == nxt.end)
                if not gap_after or following is None \
                        or following.kind in ("+", "-", "*", "/", ")"):
                    self._advance()
                    return whole + self._fractionValue(nxt)
            return whole
        raise _ExpressionError(
            "Expected a number or '(' but found {!r}.".format(token.text))

    @staticmethod
    def _fractionValue(token):
        numerator, denominator = token.text.split("/")
        denominator = int(denominator)
        if denominator == 0:
            raise _ExpressionError(
                "Fraction {!r} has a zero denominator.".format(token.text))
        return int(numerator) / denominator


def parseNumberExpression(text):
    """Parse a decimal/fraction/mixed/arithmetic expression to float.

    Raises :class:`ValueError` with a user-readable message on any
    malformed input, unknown character, or division by zero. This is a
    safe hand-written parser — input is never evaluated as code.
    """
    tokens = _tokenize(text.strip())
    value = _ExpressionParser(tokens).parse()
    if not math.isfinite(value):
        raise _ExpressionError("Result is not a finite number.")
    return value


class NumericTextEditor(QWidget):

    valueChanged = pyqtSignal(float)
    unitChanged = pyqtSignal(str)

    def __init__(self, parent=None, value=0.0, minimum=None, maximum=None,
                 suffix="", units=None, unitConverter=None, unit=None,
                 canonicalUnit=None):
        super(NumericTextEditor, self).__init__(parent)
        self._minimum = None if minimum is None else float(minimum)
        self._maximum = None if maximum is None else float(maximum)
        if (self._minimum is not None and self._maximum is not None
                and self._minimum > self._maximum):
            raise ValueError("minimum must not exceed maximum")

        self._units = tuple(units) if units else ()
        if self._units:
            if suffix:
                raise ValueError(
                    "pass either suffix or units, not both: with a unit "
                    "selector the current unit label is the suffix")
            self._unit = unit if unit is not None else self._units[0]
            if self._unit not in self._units:
                raise ValueError(
                    "unit {!r} is not one of {}".format(self._unit, self._units))
            self._canonicalUnit = (canonicalUnit if canonicalUnit is not None
                                   else self._unit)
            if self._canonicalUnit not in self._units:
                raise ValueError(
                    "canonicalUnit {!r} is not one of {}".format(
                        self._canonicalUnit, self._units))
        else:
            if unit is not None or canonicalUnit is not None \
                    or unitConverter is not None:
                raise ValueError(
                    "unit/unitConverter/canonicalUnit require units=(...)")
            self._unit = None
            self._canonicalUnit = None
        self._unitConverter = unitConverter
        self._suffix = suffix
        self._errorText = None
        self._updatingDisplay = False

        self._editor = QLineEdit(self)
        self._editor.textChanged.connect(self._onTextChanged)
        self._editor.editingFinished.connect(self._onEditingFinished)

        self._unitSelector = None
        if self._units:
            self._unitSelector = QComboBox(self)
            self._unitSelector.addItems(list(self._units))
            self._unitSelector.setCurrentText(self._unit)
            self._unitSelector.currentTextChanged.connect(self.setUnit)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self._editor)
        if self._unitSelector is not None:
            row.addWidget(self._unitSelector)

        self.setLayout(QVBoxLayout())
        self.layout().setContentsMargins(0, 0, 0, 0)
        self.layout().addLayout(row)

        self._lastValid = self._clamp(float(value))  # canonical units
        self._setDisplayText(self._format(self._lastValid))

    # ---- public interface -------------------------------------------

    def lineEdit(self):
        return self._editor

    def text(self):
        return self._editor.text()

    def setText(self, text):
        self._editor.setText(text)

    def value(self):
        """Canonical value: parsed display text converted to canonical
        units, or the last valid canonical value if text is invalid."""
        parsed = self._parseCanonical(self._editor.text())
        return self._lastValid if parsed is None else parsed

    def setValue(self, value):
        """Set the canonical value and reformat the display."""
        self._lastValid = self._clamp(float(value))
        self._errorText = None
        self._setDisplayText(self._format(self._lastValid))

    def isValid(self):
        parsed = self._parseCanonical(self._editor.text())
        return parsed is not None and not self._outOfRange(parsed)

    def errorText(self):
        """Most recent user-readable parse/range error, or None."""
        return self._errorText

    def minimum(self):
        return self._minimum

    def maximum(self):
        return self._maximum

    def units(self):
        return self._units

    def unit(self):
        return self._unit

    def canonicalUnit(self):
        return self._canonicalUnit

    def unitSelector(self):
        return self._unitSelector

    def setUnit(self, unit):
        """Switch the display unit, preserving the canonical value
        exactly. Any in-progress invalid edit is discarded in favour
        of the last valid value, reformatted in the new unit."""
        if not self._units:
            raise ValueError("this editor has no unit selector")
        if unit not in self._units:
            raise ValueError(
                "unit {!r} is not one of {}".format(unit, self._units))
        if unit == self._unit:
            return
        self._unit = unit
        if self._unitSelector is not None \
                and self._unitSelector.currentText() != unit:
            self._unitSelector.setCurrentText(unit)
        self._errorText = None
        self._setDisplayText(self._format(self._lastValid))
        self.unitChanged.emit(unit)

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

    def _convert(self, number, fromUnit, toUnit):
        if fromUnit is None or fromUnit == toUnit or self._unitConverter is None:
            return float(number)
        return float(self._unitConverter(number, fromUnit, toUnit))

    def _activeSuffix(self):
        if self._units:
            return self._unit
        return self._suffix

    def _format(self, canonical):
        display = self._convert(canonical, self._canonicalUnit, self._unit)
        # Shortest round-trip decimal, without a trailing ".0".
        text = repr(float(display))
        if text.endswith(".0"):
            text = text[:-2]
        suffix = self._activeSuffix()
        if suffix:
            text = "{} {}".format(text, suffix)
        return text

    def _setDisplayText(self, text):
        self._updatingDisplay = True
        try:
            self._editor.setText(text)
        finally:
            self._updatingDisplay = False

    def _parse(self, text):
        """Parse display-unit text; return (value|None, error|None)."""
        stripped = text.strip()
        suffix = self._activeSuffix()
        if suffix and stripped.endswith(suffix):
            stripped = stripped[:-len(suffix)].strip()
        try:
            return parseNumberExpression(stripped), None
        except ValueError as exc:
            return None, str(exc)

    def _parseCanonical(self, text):
        parsed, _error = self._parse(text)
        if parsed is None:
            return None
        try:
            return self._convert(parsed, self._unit, self._canonicalUnit)
        except Exception:
            return None

    def _rangeMessage(self):
        if self._minimum is not None and self._maximum is not None:
            return "Value is outside the allowed range ({} to {}).".format(
                self._minimum, self._maximum)
        if self._minimum is not None:
            return "Value is below the minimum ({}).".format(self._minimum)
        return "Value is above the maximum ({}).".format(self._maximum)

    def _onTextChanged(self, text):
        if self._updatingDisplay:
            return
        parsed, error = self._parse(text)
        canonical = None
        if parsed is not None:
            try:
                canonical = self._convert(parsed, self._unit,
                                          self._canonicalUnit)
            except Exception as exc:  # converter failure = invalid edit
                error = "Unit conversion failed: {}".format(exc)
        if canonical is None or self._outOfRange(canonical):
            self._errorText = error if error is not None \
                else self._rangeMessage()
            return
        self._errorText = None
        if canonical != self._lastValid:
            self._lastValid = canonical
            self.valueChanged.emit(canonical)

    def _onEditingFinished(self):
        parsed = self._parseCanonical(self._editor.text())
        if parsed is None:
            # Keep the parse error visible until the next edit; the
            # restored display is valid but feedback is not erased by
            # our own programmatic setText.
            _value, error = self._parse(self._editor.text())
            if error is not None:
                self._errorText = error
            self._setDisplayText(self._format(self._lastValid))
            return
        self._errorText = None
        clamped = self._clamp(parsed)
        self._setDisplayText(self._format(clamped))
        if clamped != self._lastValid:
            self._lastValid = clamped
            self.valueChanged.emit(clamped)
