"""
test/unit/errorPresentation.py — UX-03 actionable generic errors.

Headless (Qt offscreen), mock operations only — no solver states or
diagnostics. Verifies that failures (e.g. an unsuccessful preference
save, a malformed inert document) present a plain-language summary a
user can act on, keep raw exception text out of the summary, preserve
full technical details in the log call and the (collapsed) details
area, and support retry-to-success feedback.
"""

import json
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PyQt6.QtWidgets import QApplication

    from uilib.widgets.errorPresentation import (
        ErrorReport,
        ErrorStatusWidget,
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


SECRET = "boom-token-xyz"


def _raised(exc):
    """Raise and return ``exc`` so it carries a real traceback."""
    try:
        raise exc
    except Exception as caught:
        return caught


@unittest.skipUnless(HAS_QT, "PyQt6 not available")
class TestErrorReportCore(unittest.TestCase):

    def test_permission_summary_is_actionable_and_hides_raw_text(self):
        exc = _raised(PermissionError(SECRET))
        report = ErrorReport.fromException(exc, operation="Saving preferences")
        self.assertIn("Saving preferences", report.summary)
        self.assertIn("permission was denied", report.summary)
        self.assertIn("try again", report.summary)
        self.assertNotIn(SECRET, report.summary)  # raw text stays in details
        self.assertIn("PermissionError", report.details)
        self.assertIn(SECRET, report.details)
        self.assertIn("Traceback (most recent call last)", report.details)

    def test_missing_file_summary(self):
        report = ErrorReport.fromException(
            _raised(FileNotFoundError(SECRET)), operation="Loading document")
        self.assertIn("wasn't found", report.summary)
        self.assertNotIn(SECRET, report.summary)

    def test_unusable_location_summary(self):
        for exc_type in (IsADirectoryError, NotADirectoryError):
            report = ErrorReport.fromException(
                _raised(exc_type(SECRET)), operation="Saving document")
            self.assertIn("isn't usable", report.summary, exc_type.__name__)

    def test_malformed_data_summary(self):
        try:
            json.loads("{not json")
        except Exception as caught:
            report = ErrorReport.fromException(caught, operation="Loading document")
        self.assertIn("damaged or malformed", report.summary)
        self.assertIn("JSONDecodeError", report.details)

    def test_generic_failure_summary(self):
        report = ErrorReport.fromException(
            _raised(RuntimeError(SECRET)), operation="Saving Preferences")
        self.assertTrue(report.summary.startswith("Something went wrong during"))
        self.assertIn("saving preferences", report.summary)
        self.assertNotIn(SECRET, report.summary)

    def test_to_log_text_preserves_everything(self):
        report = ErrorReport.fromException(
            _raised(PermissionError(SECRET)),
            operation="Saving preferences", severity="warning")
        log_text = report.toLogText()
        self.assertIn("Operation: Saving preferences", log_text)
        self.assertIn("Severity: warning", log_text)
        self.assertIn(SECRET, log_text)
        self.assertIn("PermissionError", log_text)

    def test_report_validation(self):
        with self.assertRaises(ValueError):
            ErrorReport(summary="")
        with self.assertRaises(ValueError):
            ErrorReport(summary="   ")
        with self.assertRaises(ValueError):
            ErrorReport(summary="x", severity="fatal")
        with self.assertRaises(ValueError):
            ErrorReport(summary="x", details=5)
        with self.assertRaises(TypeError):
            ErrorReport.fromException("not an exception")
        with self.assertRaises(TypeError):
            # BaseException-only types are not presentable failures.
            ErrorReport.fromException(KeyboardInterrupt())


@unittest.skipUnless(HAS_QT, "PyQt6 not available")
class TestErrorStatusWidget(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _ensure_app()

    def setUp(self):
        self.logRecords = []
        self.widget = ErrorStatusWidget(
            log=lambda level, msg: self.logRecords.append((level, msg)))
        # Not shown here: the widget starts hidden and becomes visible
        # only when a report is presented.
        QApplication.processEvents()

    def tearDown(self):
        self.widget.close()
        self.widget.deleteLater()
        QApplication.processEvents()

    def test_initially_hidden_without_report(self):
        self.assertFalse(self.widget.hasReport())
        self.assertFalse(self.widget.isVisible())
        self.assertIsNone(self.widget.currentReport())

    def test_show_report_summary_severity_and_collapsed_details(self):
        report = ErrorReport.fromException(
            _raised(PermissionError(SECRET)), operation="Saving preferences")
        self.widget.showReport(report)
        QApplication.processEvents()
        self.assertTrue(self.widget.isVisible())
        self.assertEqual(self.widget.summaryLabel().text(), report.summary)
        self.assertNotIn(SECRET, self.widget.summaryLabel().text())
        self.assertFalse(self.widget.detailsEdit().isVisible())  # collapsed
        self.assertEqual(self.widget.detailsEdit().toPlainText(), report.details)
        self.assertTrue(self.widget.detailsButton().isEnabled())

        self.widget.detailsButton().click()  # expand
        QApplication.processEvents()
        self.assertTrue(self.widget.detailsEdit().isVisible())
        self.assertEqual(self.widget.detailsButton().text(), "Hide technical details")

    def test_report_is_forwarded_to_log_with_details(self):
        self.widget.showException(
            _raised(PermissionError(SECRET)), operation="Saving preferences")
        self.assertEqual(len(self.logRecords), 1)
        level, message = self.logRecords[0]
        self.assertEqual(level, "error")
        self.assertIn(SECRET, message)  # technical detail preserved in log
        self.assertIn("permission was denied", message)

    def test_dismiss_clears_and_emits(self):
        dismissed = []
        self.widget.dismissed.connect(lambda: dismissed.append(True))
        self.widget.showReport(ErrorReport(summary="Plain summary"))
        self.widget.dismissButton().click()
        QApplication.processEvents()
        self.assertFalse(self.widget.hasReport())
        self.assertFalse(self.widget.isVisible())
        self.assertEqual(dismissed, [True])

    def test_retry_button_only_with_callback(self):
        self.widget.showReport(ErrorReport(summary="s"))
        self.assertFalse(self.widget.retryButton().isVisible())
        self.widget.showReport(ErrorReport(summary="s"), retry=lambda: None)
        self.assertTrue(self.widget.retryButton().isVisible())

    def test_run_with_feedback_success(self):
        recovered = []
        self.widget.recovered.connect(lambda: recovered.append(True))
        ok, value = self.widget.runWithFeedback("Saving preferences", lambda: 42)
        self.assertEqual((ok, value), (True, 42))
        self.assertFalse(self.widget.hasReport())
        self.assertEqual(recovered, [])  # nothing to recover from
        self.assertEqual(self.logRecords, [])

    def test_run_with_feedback_failure_via_mock_save(self):
        def failing_save():
            raise PermissionError(SECRET)

        ok, value = self.widget.runWithFeedback("Saving preferences", failing_save)
        self.assertEqual((ok, value), (False, None))
        self.assertTrue(self.widget.hasReport())
        summary = self.widget.summaryLabel().text()
        self.assertIn("permission was denied", summary)
        self.assertNotIn(SECRET, summary)
        self.assertIn(SECRET, self.widget.detailsEdit().toPlainText())
        self.assertEqual(len(self.logRecords), 1)
        self.assertEqual(self.logRecords[0][0], "error")

    def test_retry_recovers_and_clears(self):
        calls = []

        def flaky_save():
            calls.append(1)
            if len(calls) == 1:
                raise PermissionError(SECRET)
            return "saved"

        recovered = []
        self.widget.recovered.connect(lambda: recovered.append(True))
        ok, _ = self.widget.runWithFeedback("Saving preferences", flaky_save)
        self.assertFalse(ok)
        self.widget.retryButton().click()
        QApplication.processEvents()
        self.assertEqual(len(calls), 2)
        self.assertFalse(self.widget.hasReport())
        self.assertFalse(self.widget.isVisible())
        self.assertEqual(recovered, [True])

    def test_retry_failure_keeps_new_report(self):
        def always_fails():
            raise PermissionError(SECRET)

        self.widget.runWithFeedback("Saving preferences", always_fails)
        first = self.widget.currentReport()
        self.widget.retryButton().click()
        QApplication.processEvents()
        self.assertTrue(self.widget.hasReport())
        self.assertIsNotNone(self.widget.currentReport())
        self.assertIn("permission was denied",
                      self.widget.currentReport().summary)
        self.assertIsNot(self.widget.currentReport(), first)  # fresh report

    def test_malformed_inert_document_mock(self):
        def load_doc():
            return json.loads("{broken json")

        ok, _ = self.widget.runWithFeedback("Loading document", load_doc)
        self.assertFalse(ok)
        self.assertIn("damaged or malformed", self.widget.summaryLabel().text())
        self.assertIn("JSONDecodeError", self.widget.detailsEdit().toPlainText())

    def test_custom_severity_passed_to_log(self):
        def bad_data():
            raise ValueError("bad data")

        ok, _ = self.widget.runWithFeedback(
            "Loading document", bad_data, severity="warning")
        self.assertFalse(ok)
        self.assertEqual(self.logRecords[0][0], "warning")
        self.assertEqual(self.widget.severityLabel().text(), "WARNING")
        self.assertEqual(self.widget.currentReport().severity, "warning")

    def test_keyboard_interrupt_propagates_without_report(self):
        def interrupted():
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            self.widget.runWithFeedback("Saving preferences", interrupted)
        self.assertFalse(self.widget.hasReport())
        self.assertEqual(self.logRecords, [])

    def test_invalid_arguments_raise(self):
        with self.assertRaises(ValueError):
            ErrorStatusWidget(log="not callable")
        with self.assertRaises(ValueError):
            self.widget.showReport("not a report")
        with self.assertRaises(ValueError):
            self.widget.showReport(ErrorReport(summary="s"), retry=5)


if __name__ == "__main__":
    unittest.main()
