"""
Standalone generic actionable error presentation (UX-03).

Inventory of the existing behaviour this complements (verified on
``dev`` before adding anything):

- ``app.outputException(exception, text)`` logs the exception and shows
  a *modal* ``QMessageBox`` with ``text`` as the heading and only
  ``str(exception)`` as informative text. There is no traceback, no
  retry affordance, no copyable/selectable details, and the blocking
  ``exec()`` makes it untestable headlessly. ``outputMessage`` is the
  same pattern for plain messages.
- Full tracebacks reach the user only via ``uilib.logger``'s uncaught
  exception hook, which writes the log file and exits — technical
  detail is preserved in a file the user cannot connect to the error
  they just saw.
- ``SimulationAlertsDialog`` presents simulation-result alerts; it is
  solver-output-specific and out of scope here.
- No tests cover any of this presentation path.

This module demonstrates the generic counterpart on mock operations
only — no solver states or diagnostics:

- :class:`ErrorReport` separates a plain-language ``summary`` (what
  the user needs to know/do) from technical ``details`` (exception
  type, message, traceback). :meth:`ErrorReport.fromException` builds
  the summary from the exception type (permission denied, missing
  file, malformed data, ...) while keeping the raw exception text
  exclusively in the details.
- :class:`ErrorStatusWidget` is a non-modal inline status area: it
  shows severity + summary, keeps details collapsed behind a toggle
  (selectable plain text), offers Dismiss and optional Retry actions,
  and forwards every report to an injected ``log(level, message)``
  callable so technical details reach the log exactly as presented.
  ``runWithFeedback(operation, fn)`` runs a mock operation and turns
  failures into reports with wired-up retry.

Nothing here is wired into the application (follow-up); in particular
``app.outputException`` and the logger are untouched.
"""

import json
import traceback
from dataclasses import dataclass

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

__all__ = [
    "SEVERITIES",
    "ErrorReport",
    "ErrorStatusWidget",
]

SEVERITIES = ("info", "warning", "error")

_MALFORMED_TYPES = (json.JSONDecodeError, UnicodeDecodeError)


def _summaryFor(exc, operation):
    op = operation if operation else "The operation"
    if isinstance(exc, PermissionError):
        return ("{} couldn't be completed because permission was denied. "
                "Check the destination's permissions, then try again.").format(op)
    if isinstance(exc, FileNotFoundError):
        return ("{} couldn't be completed because something needed wasn't "
                "found. Check the location, then try again.").format(op)
    if isinstance(exc, (IsADirectoryError, NotADirectoryError)):
        return ("{} couldn't be completed because the location isn't usable "
                "as given. Choose a different location, then try again.").format(op)
    if isinstance(exc, _MALFORMED_TYPES):
        return ("{} couldn't be completed because the data appears damaged "
                "or malformed. The technical details may help identify "
                "the problem.").format(op)
    if isinstance(exc, OSError):
        return ("{} couldn't be completed due to a file or system problem. "
                "Check the location, then try again.").format(op)
    return "Something went wrong during {}.".format(
        operation.lower() if operation else "the operation")


@dataclass(frozen=True)
class ErrorReport:
    """One presentable failure: plain-language summary + technical details."""

    summary: str
    details: str = ""
    severity: str = "error"
    operation: str = ""

    def __post_init__(self):
        if not isinstance(self.summary, str) or not self.summary.strip():
            raise ValueError("Error summary must be non-empty text")
        if not isinstance(self.details, str):
            raise ValueError("Error details must be text")
        if not isinstance(self.operation, str):
            raise ValueError("Error operation must be text")
        if self.severity not in SEVERITIES:
            raise ValueError(
                "Severity must be one of {}, got {!r}".format(SEVERITIES, self.severity))

    @classmethod
    def fromException(cls, exc, operation="", severity="error"):
        """Build a report from exception ``exc`` (raw text stays in details)."""
        if not isinstance(exc, Exception):
            raise TypeError(
                "exc must be an Exception, got {}".format(type(exc).__name__))
        if not isinstance(operation, str):
            raise ValueError("operation must be text")
        details = "".join(
            traceback.format_exception(type(exc), exc, exc.__traceback__)).strip()
        return cls(
            summary=_summaryFor(exc, operation),
            details=details,
            severity=severity,
            operation=operation,
        )

    def toLogText(self):
        """Full technical text for the log: context, severity, details."""
        lines = []
        if self.operation:
            lines.append("Operation: {}".format(self.operation))
        lines.append("Severity: {}".format(self.severity))
        lines.append("Summary: {}".format(self.summary))
        if self.details:
            lines.append("Details:\n{}".format(self.details))
        return "\n".join(lines)


class ErrorStatusWidget(QWidget):
    """Non-modal inline status area for one :class:`ErrorReport` at a time.

    The summary is always visible (selectable text, accessible name);
    technical details sit collapsed behind a toggle button. Every
    shown report is forwarded to the injected ``log(level, message)``
    callable (level is the report severity) so the log preserves the
    technical details. Dismiss hides the widget; Retry (shown only
    when a retry callback is supplied) re-runs it and emits
    :signal:`recovered` on success.
    """

    dismissed = pyqtSignal()
    recovered = pyqtSignal()

    def __init__(self, parent=None, log=None):
        super().__init__(parent)
        if log is not None and not callable(log):
            raise ValueError("log must be callable(level, message) or None")
        self._log = log
        self._report = None
        self._retry = None

        self._severityLabel = QLabel("")
        self._severityLabel.setAccessibleName("Severity")
        self._summaryLabel = QLabel("")
        self._summaryLabel.setWordWrap(True)
        self._summaryLabel.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByKeyboard
            | Qt.TextInteractionFlag.TextSelectableByMouse)
        self._summaryLabel.setAccessibleName("Error summary")

        self._detailsEdit = QPlainTextEdit()
        self._detailsEdit.setReadOnly(True)
        self._detailsEdit.setVisible(False)
        self._detailsEdit.setAccessibleName("Technical details")

        self._detailsButton = QPushButton("Show technical details")
        self._detailsButton.clicked.connect(self._toggleDetails)
        self._retryButton = QPushButton("Retry")
        self._retryButton.clicked.connect(self._onRetry)
        self._dismissButton = QPushButton("Dismiss")
        self._dismissButton.clicked.connect(self._onDismiss)

        buttonRow = QHBoxLayout()
        buttonRow.addWidget(self._detailsButton)
        buttonRow.addWidget(self._retryButton)
        buttonRow.addWidget(self._dismissButton)
        buttonRow.addStretch(1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._severityLabel)
        layout.addWidget(self._summaryLabel)
        layout.addWidget(self._detailsEdit)
        layout.addLayout(buttonRow)
        self.setVisible(False)

    # ---- accessors (spin-box-like test/caller surface) ---------------------

    def summaryLabel(self):
        return self._summaryLabel

    def severityLabel(self):
        return self._severityLabel

    def detailsEdit(self):
        return self._detailsEdit

    def retryButton(self):
        return self._retryButton

    def dismissButton(self):
        return self._dismissButton

    def detailsButton(self):
        return self._detailsButton

    def currentReport(self):
        return self._report

    def hasReport(self):
        return self._report is not None

    # ---- presentation ---------------------------------------------------------

    def showReport(self, report, retry=None):
        if not isinstance(report, ErrorReport):
            raise ValueError(
                "report must be an ErrorReport, got {}".format(type(report).__name__))
        if retry is not None and not callable(retry):
            raise ValueError("retry must be callable or None")
        self._report = report
        self._retry = retry
        self._severityLabel.setText(report.severity.upper())
        self._summaryLabel.setText(report.summary)
        self._detailsEdit.setPlainText(report.details)
        self._detailsEdit.setVisible(False)
        self._detailsButton.setText("Show technical details")
        self._detailsButton.setEnabled(bool(report.details))
        self._retryButton.setVisible(retry is not None)
        if self._log is not None:
            self._log(report.severity, report.toLogText())
        self.setVisible(True)

    def showException(self, exc, operation="", severity="error", retry=None):
        report = ErrorReport.fromException(exc, operation=operation, severity=severity)
        self.showReport(report, retry=retry)
        return report

    def clear(self):
        self._report = None
        self._retry = None
        self._summaryLabel.setText("")
        self._severityLabel.setText("")
        self._detailsEdit.setPlainText("")
        self.setVisible(False)

    def _toggleDetails(self):
        visible = not self._detailsEdit.isVisible()
        self._detailsEdit.setVisible(visible)
        self._detailsButton.setText(
            "Hide technical details" if visible else "Show technical details")

    def _onDismiss(self):
        self.clear()
        self.dismissed.emit()

    def _onRetry(self):
        if self._retry is not None:
            self._retry()

    # ---- mock-operation runner ---------------------------------------------------

    def runWithFeedback(self, operation, fn, severity="error"):
        """Run ``fn()``; on failure show a report with retry wired up.

        Returns ``(True, result)`` on success (status cleared) and
        ``(False, None)`` on failure. Only ``Exception`` is caught —
        ``KeyboardInterrupt``/``SystemExit`` propagate untouched.
        """
        try:
            result = fn()
        except Exception as exc:
            self.showException(
                exc, operation=operation, severity=severity,
                retry=lambda: self.runWithFeedback(operation, fn, severity=severity))
            return False, None
        hadReport = self._report is not None
        self.clear()
        if hadReport:
            self.recovered.emit()
        return True, result
