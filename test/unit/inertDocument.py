"""
test/unit/inertDocument.py — UX-04 inert document handling integrity.

Synthetic documents only. Verifies the versioned-envelope round trip,
that failed saves preserve the previous document byte-intact (atomic
writes reused from UX-06), and that incompatible formats — malformed
JSON, missing fields, wrong format, unsupported older/newer versions,
type mismatch — fail with specific DocumentError messages.
"""

import copy
import json
import os
import tempfile
import unittest

try:
    from .qtTestBase import HAS_QT
except ImportError:  # direct-module execution fallback
    from qtTestBase import HAS_QT

try:
    from uilib.inertDocument import (
        FORMAT_ID,
        FORMAT_VERSION,
        DocumentError,
        buildEnvelope,
        loadDocument,
        saveDocument,
        validateEnvelope,
    )
except ImportError:  # pragma: no cover - exercised only without PyQt6
    HAS_QT = False


def _sample_data():
    return {
        "title": "Synthetic document",
        "count": 3,
        "ratio": 0.25,
        "enabled": True,
        "missing": None,
        "nested": {"tags": ["alpha", "beta"], "score": 12},
    }


@unittest.skipUnless(HAS_QT, "PyQt6 not available")
class TestDocumentRoundTrip(unittest.TestCase):

    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.dir = self._tmpdir.name
        self.target = os.path.join(self.dir, "doc.json")

    def tearDown(self):
        self._tmpdir.cleanup()

    def _readBytes(self):
        with open(self.target, "rb") as fh:
            return fh.read()

    def test_round_trip_and_envelope_fields(self):
        data = _sample_data()
        saveDocument(self.target, data, docType="note")
        raw = json.loads(self._readBytes().decode("utf-8"))
        self.assertEqual(raw["format"], FORMAT_ID)
        self.assertEqual(raw["version"], FORMAT_VERSION)
        self.assertEqual(raw["type"], "note")
        self.assertEqual(raw["data"], data)
        self.assertEqual(loadDocument(self.target, expectedType="note"), data)

    def test_default_type_is_generic(self):
        saveDocument(self.target, _sample_data())
        self.assertEqual(loadDocument(self.target), _sample_data())
        self.assertEqual(loadDocument(self.target, expectedType="generic"),
                         _sample_data())

    def test_failed_save_preserves_previous_document(self):
        saveDocument(self.target, _sample_data(), docType="note")
        before = self._readBytes()
        with self.assertRaises(DocumentError):
            saveDocument(self.target, {"bad": {1, 2, 3}}, docType="note")
        self.assertEqual(self._readBytes(), before)  # byte-intact
        self.assertEqual(loadDocument(self.target, expectedType="note"),
                         _sample_data())  # and still loadable

    def test_unwritable_destination_raises_and_preserves_existing(self):
        saveDocument(self.target, _sample_data())
        before = self._readBytes()
        # Destination inside a regular file: the write must fail cleanly.
        blocker = os.path.join(self.target, "child.json")
        with self.assertRaises(DocumentError):
            saveDocument(blocker, _sample_data())
        self.assertEqual(self._readBytes(), before)

    def test_missing_document(self):
        with self.assertRaisesRegex(DocumentError, "does not exist"):
            loadDocument(os.path.join(self.dir, "absent.json"))

    def test_malformed_json_document(self):
        with open(self.target, "w", encoding="utf-8") as fh:
            fh.write("{not json")
        with self.assertRaisesRegex(DocumentError, "malformed"):
            loadDocument(self.target)

    def test_non_object_json_document(self):
        with open(self.target, "w", encoding="utf-8") as fh:
            fh.write("[1, 2, 3]")
        with self.assertRaisesRegex(DocumentError, "JSON object"):
            loadDocument(self.target)

    def test_incompatible_file_written_raw(self):
        with open(self.target, "w", encoding="utf-8") as fh:
            json.dump({"format": "some-other-format", "version": 1,
                       "type": "note", "data": {}}, fh)
        with self.assertRaisesRegex(DocumentError, "Incompatible document format"):
            loadDocument(self.target)

    def test_type_mismatch(self):
        saveDocument(self.target, _sample_data(), docType="note")
        with self.assertRaisesRegex(DocumentError, "type mismatch"):
            loadDocument(self.target, expectedType="memo")

    def test_newer_version_rejected_unless_supported(self):
        envelope = buildEnvelope(_sample_data(), version=FORMAT_VERSION + 41)
        with open(self.target, "w", encoding="utf-8") as fh:
            json.dump(envelope, fh)
        with self.assertRaisesRegex(DocumentError, "newer than this component supports"):
            loadDocument(self.target)
        loaded = loadDocument(
            self.target, supportedVersions=(FORMAT_VERSION, FORMAT_VERSION + 41))
        self.assertEqual(loaded, _sample_data())

    def test_older_version_rejected_when_not_supported(self):
        saveDocument(self.target, _sample_data())  # written as v1
        with self.assertRaisesRegex(DocumentError, "not supported"):
            loadDocument(self.target, supportedVersions=(FORMAT_VERSION + 1,))


@unittest.skipUnless(HAS_QT, "PyQt6 not available")
class TestEnvelopeValidation(unittest.TestCase):

    def test_validate_returns_isolated_copy(self):
        payload = buildEnvelope(_sample_data(), docType="note")
        before = copy.deepcopy(payload)
        data = validateEnvelope(payload, expectedType="note")
        self.assertEqual(data, _sample_data())
        data["nested"]["score"] = 999  # must not reach the payload
        self.assertEqual(payload, before)

    def test_missing_fields_listed(self):
        with self.assertRaisesRegex(DocumentError, "missing required field"):
            validateEnvelope({"format": FORMAT_ID})
        with self.assertRaisesRegex(DocumentError, "version, type, data"):
            validateEnvelope({"format": FORMAT_ID})

    def test_wrong_format_named(self):
        payload = buildEnvelope(_sample_data())
        payload["format"] = "other-thing"
        with self.assertRaisesRegex(DocumentError, "'other-thing'"):
            validateEnvelope(payload)

    def test_malformed_version_values(self):
        for bad in ("1", True, 0, -2, 1.5, None):
            payload = buildEnvelope(_sample_data())
            payload["version"] = bad
            with self.subTest(version=bad):
                with self.assertRaises(DocumentError):
                    validateEnvelope(payload)

    def test_non_mapping_data_rejected(self):
        payload = buildEnvelope(_sample_data())
        payload["data"] = [1, 2, 3]
        with self.assertRaisesRegex(DocumentError, "data must be a mapping"):
            validateEnvelope(payload)

    def test_non_mapping_payload_rejected(self):
        with self.assertRaises(DocumentError):
            validateEnvelope([1, 2, 3])

    def test_build_envelope_validation(self):
        with self.assertRaises(DocumentError):
            buildEnvelope([1, 2, 3])
        with self.assertRaises(DocumentError):
            buildEnvelope(_sample_data(), docType="")
        with self.assertRaises(DocumentError):
            buildEnvelope(_sample_data(), docType="   ")
        with self.assertRaises(DocumentError):
            buildEnvelope(_sample_data(), version=0)
        with self.assertRaises(DocumentError):
            validateEnvelope(buildEnvelope(_sample_data()), supportedVersions=())

    def test_expected_type_validation(self):
        with self.assertRaises(DocumentError):
            validateEnvelope(buildEnvelope(_sample_data()), expectedType="")


if __name__ == "__main__":
    unittest.main()
