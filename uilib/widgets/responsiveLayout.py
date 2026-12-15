"""
Standalone generic responsive layout and readable numeric text (UX-09).

Inventory of the existing behaviour this complements (verified on
``dev`` before adding anything): across ``uilib/widgets`` there are
no ``setMinimumWidth``/``setMinimumHeight``/``setMinimumSize`` calls,
no ``resizeEvent`` overrides, and no ``minimumSizeHint`` overrides;
``QSizePolicy`` is used only for a spacer and one label
(``collectionEditor``), and the two ``QFormLayout`` uses are static —
label-beside-field at every width. Numeric fields therefore squeeze
or clip silently at narrow window widths, and nothing ties a field's
minimum width to its font (display scaling / larger text).

This module demonstrates the generic remedy on synthetic widgets
only — displayed text and widget behaviour are preserved, and no
motor editors or domain fields are involved:

- Font-metric readable minima: :func:`readableMinimumWidth` computes
  the width a field needs for a given number of characters in its
  *current* font (so larger fonts / display scaling grow it
  automatically), and :func:`applyReadableMinimum` installs it as a
  floor without lowering any existing minimum.
- :func:`textClipped` detects single-line ``QLabel`` text that does
  not fit its contents rect — the clipping failure mode above made
  observable (line editors scroll natively instead of clipping).
- :class:`ResponsiveStackForm`: label/field rows that sit side by
  side at wide widths and stack (label above field) below a
  breakpoint width, switching live on resize. Label buddies
  (click-to-focus + accessible association, cf. UX-05 ``labelFor``)
  and tab order survive relayout, and optional per-field readable
  minima keep values legible in stacked mode.

Nothing here is wired into the application editors (follow-up).
"""

from PyQt6.QtGui import QFontMetricsF
from PyQt6.QtWidgets import (
    QGridLayout,
    QLabel,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from .editorHelp import HelpError, labelFor

__all__ = [
    "ResponsiveError",
    "ResponsiveStackForm",
    "applyReadableMinimum",
    "readableMinimumWidth",
    "textClipped",
    "textWidthPx",
]


class ResponsiveError(ValueError):
    """Invalid widget, character count, breakpoint, or form row."""


def _checkWidget(widget):
    if not isinstance(widget, QWidget):
        raise ResponsiveError(
            "widget must be a QWidget, got {}".format(type(widget).__name__))
    return widget


def _checkChars(chars):
    if isinstance(chars, bool) or not isinstance(chars, int) or chars < 1:
        raise ResponsiveError(
            "chars must be a positive integer, got {!r}".format(chars))
    return chars


def textWidthPx(widget, text):
    """Pixel width of ``text`` rendered in ``widget``'s current font."""
    _checkWidget(widget)
    if not isinstance(text, str):
        raise ResponsiveError(
            "text must be str, got {}".format(type(text).__name__))
    return int(round(QFontMetricsF(widget.font()).horizontalAdvance(text)))


def readableMinimumWidth(widget, chars):
    """Width ``widget`` needs to show ``chars`` digits without clipping.

    Based on the widget's current font metrics (representation glyph
    ``"0"`` repeated ``chars`` times) plus frame allowance, so the
    minimum scales automatically with font size / display scaling.
    """
    _checkWidget(widget)
    _checkChars(chars)
    textWidth = QFontMetricsF(widget.font()).horizontalAdvance("0" * chars)
    frame = widget.style().pixelMetric(
        QStyle.PixelMetric.PM_DefaultFrameWidth, None, widget)
    return int(round(textWidth)) + 2 * frame


def applyReadableMinimum(widget, chars):
    """Floor ``widget``'s minimum width at :func:`readableMinimumWidth`.

    Never lowers an existing larger minimum. Returns the computed
    readable width (which may be below the widget's previous minimum).
    Re-apply after changing the widget font if the floor should track
    the new size.
    """
    needed = readableMinimumWidth(widget, chars)
    if needed > widget.minimumWidth():
        widget.setMinimumWidth(needed)
    return needed


def textClipped(label):
    """True when single-line ``label`` text exceeds its contents width.

    Intended for plain ``QLabel``s (line editors scroll instead of
    clipping). Empty text never clips.
    """
    if not isinstance(label, QLabel):
        raise ResponsiveError(
            "label must be a QLabel, got {}".format(type(label).__name__))
    text = label.text()
    if not text:
        return False
    return textWidthPx(label, text) > label.contentsRect().width()


class _Row(QWidget):
    """One label/field pair; cell placement flips label-beside/stacked.

    A single persistent grid layout is used and the widgets are moved
    between cells on switch — replacing the layout object is rejected
    by current Qt bindings and would churn buddies/tab order.
    """

    def __init__(self, label, field, parent=None):
        super().__init__(parent)
        self.label = label
        self.field = field
        self.stacked = False
        self._layout = QGridLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._place()

    def _place(self):
        self._layout.removeWidget(self.label)
        self._layout.removeWidget(self.field)
        if self.stacked:
            self._layout.addWidget(self.label, 0, 0)
            self._layout.addWidget(self.field, 1, 0)
        else:
            self._layout.addWidget(self.label, 0, 0)
            self._layout.addWidget(self.field, 0, 1)

    def setStacked(self, stacked):
        if stacked != self.stacked:
            self.stacked = stacked
            self._place()


class ResponsiveStackForm(QWidget):
    """Label/field form that stacks rows below ``breakpointWidth``.

    Wide: each row is label-beside-field. Narrow (``width()`` below the
    breakpoint): each row stacks label above field. Switching happens
    live in :meth:`resizeEvent`; buddies and tab order are preserved
    across switches. ``addRow(..., minChars=N)`` additionally floors
    the field's minimum width at its readable width for N digits.
    """

    def __init__(self, parent=None, breakpointWidth=420):
        super().__init__(parent)
        if (isinstance(breakpointWidth, bool)
                or not isinstance(breakpointWidth, int) or breakpointWidth < 1):
            raise ResponsiveError(
                "breakpointWidth must be a positive integer, got {!r}".format(
                    breakpointWidth))
        self._breakpoint = breakpointWidth
        self._stacked = False
        self._rows = []
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)

    def breakpointWidth(self):
        return self._breakpoint

    def isStacked(self):
        return self._stacked

    def rowCount(self):
        return len(self._rows)

    def fields(self):
        return [row.field for row in self._rows]

    def labels(self):
        return [row.label for row in self._rows]

    def addRow(self, labelText, field, minChars=None):
        """Append a buddied label/field row; returns the field."""
        _checkWidget(field)
        if minChars is not None:
            applyReadableMinimum(field, minChars)
        try:
            label = labelFor(labelText, field, parent=self)
        except HelpError as exc:
            raise ResponsiveError(str(exc)) from exc
        row = _Row(label, field, parent=self)
        row.setStacked(self._stacked)
        self._rows.append(row)
        self._layout.addWidget(row)
        return field

    def resizeEvent(self, event):
        super().resizeEvent(event)
        stacked = self.width() < self._breakpoint
        if stacked != self._stacked:
            self._stacked = stacked
            for row in self._rows:
                row.setStacked(stacked)
