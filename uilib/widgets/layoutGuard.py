"""
Standalone generic single-layout guard (UX-07).

Upstream background (checked 2026-12-15): reilleya/openMotor#20
"Fix 'Attempting to add layout to motorEditor...'" is still OPEN
(reported 2019: the warning appears at every startup). The companion
terminology item #178 ("forward"/"aft" instead of "top"/"bottom")
is also OPEN, and its implementing PR #193 ("Change UI to use
forward and aft", one file) is still OPEN, unmerged and dirty
upstream — recorded here for status only and deliberately not
duplicated in this repository.

Inventory of the current ``dev`` code behind the warning: the
promoted ``motorEditor`` widget in
``uilib/views/forms/MainWindow.ui`` contains an empty inner
``QVBoxLayout`` (``verticalLayout_3``), so the generated ui setup
assigns a layout to it, while ``CollectionEditor.__init__``
unconditionally calls ``setLayout(QVBoxLayout())`` on the same
widget. Whichever assignment runs second triggers Qt's
"Attempting to set/add QLayout ... which already has a layout"
warning (reproduced synthetically in the UX-07 tests; the generated
``*_ui.py`` modules are produced at packaging time by
pyqt_distutils ``build_ui`` and are not present in the repo).

This module is the scoped generic correction, demonstrated on
synthetic widgets only: :func:`ensureLayout` installs a layout only
when the widget has none, otherwise it adopts the existing layout
and disposes of the redundant one without Qt warnings. The
follow-up that removes the empty layout element from
``MainWindow.ui`` (and/or adopts this helper in
``CollectionEditor``) is intentionally not applied here.
"""

from PyQt6.QtWidgets import QLayout, QWidget

__all__ = [
    "LayoutGuardError",
    "ensureLayout",
    "existingLayout",
    "hasLayout",
]


class LayoutGuardError(ValueError):
    """Invalid widget or layout passed to the layout guard."""


def _checkWidget(widget):
    if not isinstance(widget, QWidget):
        raise LayoutGuardError(
            "widget must be a QWidget, got {}".format(type(widget).__name__))
    return widget


def existingLayout(widget):
    """The widget's current layout, or ``None`` if it has none."""
    return _checkWidget(widget).layout()


def hasLayout(widget):
    """True when ``widget`` already has a layout installed."""
    return existingLayout(widget) is not None


def ensureLayout(widget, layout):
    """Install ``layout`` on ``widget`` unless it already has one.

    Returns the widget's layout afterwards: the pre-existing layout
    when one was already present (the redundant ``layout`` is then
    unparented and scheduled for deletion, so no Qt double-layout
    warning is emitted), otherwise the newly installed ``layout``.
    First layout wins; callers that need specific layout properties
    (margins, spacing) should install that layout first.
    """
    _checkWidget(widget)
    if not isinstance(layout, QLayout):
        raise LayoutGuardError(
            "layout must be a QLayout, got {}".format(type(layout).__name__))
    current = widget.layout()
    if current is layout:
        return current
    if current is not None:
        layout.setParent(None)
        layout.deleteLater()
        return current
    widget.setLayout(layout)
    return layout
