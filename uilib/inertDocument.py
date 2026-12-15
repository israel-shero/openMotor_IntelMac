"""
Standalone generic inert-document handling (UX-04).

Inventory of the existing file handling this complements (verified on
``dev`` before adding anything):

- ``uilib.fileIO.saveFile`` writes a YAML ``{version, type, data}``
  envelope with a direct ``open(path, 'w')`` — **not atomic**: a
  serialization or I/O failure mid-write truncates the previous file.
  ``loadFile`` validates required fields, document type, and version
  (future versions are rejected; past versions go through a
  motor-coupled migration chain keyed by the app ``fileTypes`` enum).
- ``FileManager.save``/``load`` handle motor configurations only and
  surface failures through the modal ``outputException`` popup.
- Regression coverage is effectively absent: the only ``loadFile``
  user under ``test/`` is the manual ``test/compare.py`` script.
- UX-06 (merged) added generic atomic JSON writes
  (``uilib.widgets.workspaceRecovery.atomicWriteJson``) and UX-02 a
  notes-envelope for record annotations. This module reuses the
  atomic writes — it does not duplicate them — and adds the missing
  document-level semantics on top: a format-identified, versioned
  envelope with clear incompatible-format errors.

Demonstrated here, on synthetic inert documents only:

- A failed save (unserializable data, unwritable destination) leaves
  the previous document byte-intact and still loadable.
- Incompatible documents fail clearly and distinctly: malformed JSON,
  missing envelope fields, wrong format identifier, unsupported
  (older or newer) version, and document-type mismatch each produce a
  specific :class:`DocumentError` message.

No motor files, model schemas, operational exports, or physical
quantities are involved, and nothing is wired into the application.
"""

import copy
import json
import os
from collections.abc import Mapping

from .widgets.workspaceRecovery import WorkspaceError, atomicWriteJson

__all__ = [
    "FORMAT_ID",
    "FORMAT_VERSION",
    "DocumentError",
    "buildEnvelope",
    "loadDocument",
    "saveDocument",
    "validateEnvelope",
]

FORMAT_ID = "inert-document"
FORMAT_VERSION = 1

_REQUIRED_FIELDS = ("format", "version", "type", "data")


class DocumentError(ValueError):
    """Invalid document data, incompatible format, or persistence failure."""


def _checkData(data):
    if not isinstance(data, Mapping):
        raise DocumentError(
            "Document data must be a mapping, got {}".format(type(data).__name__))
    return data


def _checkDocType(docType):
    if not isinstance(docType, str) or not docType.strip():
        raise DocumentError("Document type must be non-empty text")
    return docType


def _checkVersionNumber(version, what="Format version"):
    if isinstance(version, bool) or not isinstance(version, int) or version < 1:
        raise DocumentError(
            "{} must be a positive integer, got {!r}".format(what, version))
    return version


def _checkSupported(supportedVersions):
    try:
        versions = tuple(supportedVersions)
    except TypeError as exc:
        raise DocumentError(
            "supportedVersions must be an iterable of integers: {}".format(exc)) from exc
    if not versions:
        raise DocumentError("supportedVersions must not be empty")
    for version in versions:
        _checkVersionNumber(version, "Supported version")
    return versions


def _pathString(path):
    try:
        result = os.fspath(path)
    except TypeError as exc:
        raise DocumentError("Path must be a filesystem path: {}".format(exc)) from exc
    if not isinstance(result, str):
        raise DocumentError("Path must be text, got {}".format(type(result).__name__))
    return result


def buildEnvelope(data, docType="generic", version=FORMAT_VERSION):
    """Return a new format envelope wrapping a deep copy of ``data``."""
    _checkData(data)
    _checkDocType(docType)
    _checkVersionNumber(version)
    return {
        "format": FORMAT_ID,
        "version": version,
        "type": docType,
        "data": copy.deepcopy(dict(data)),
    }


def validateEnvelope(payload, expectedType=None, supportedVersions=(FORMAT_VERSION,)):
    """Validate a parsed JSON payload and return its document data.

    Returns a deep copy of the ``data`` mapping. Every incompatibility
    — non-object payload, missing fields, wrong format identifier,
    unsupported version (older or newer than ``supportedVersions``),
    type mismatch, non-mapping data — raises :class:`DocumentError`
    with a specific message.
    """
    supported = _checkSupported(supportedVersions)
    if expectedType is not None:
        _checkDocType(expectedType)
    if not isinstance(payload, Mapping):
        raise DocumentError(
            "Document must be a JSON object, got {}".format(type(payload).__name__))
    missing = [field for field in _REQUIRED_FIELDS if field not in payload]
    if missing:
        raise DocumentError(
            "Not an inert document: missing required field(s): {}".format(
                ", ".join(missing)))
    foundFormat = payload["format"]
    if foundFormat != FORMAT_ID:
        raise DocumentError(
            "Incompatible document format {!r}: expected {!r}. "
            "This file was not created as an inert document.".format(
                foundFormat, FORMAT_ID))
    version = _checkVersionNumber(payload["version"])
    if version not in supported:
        supportedText = ", ".join("v{}".format(v) for v in supported)
        if version > max(supported):
            raise DocumentError(
                "Document version v{} is newer than this component supports "
                "(supported: {}). Save it again with a supporting version.".format(
                    version, supportedText))
        raise DocumentError(
            "Document version v{} is not supported (supported: {}).".format(
                version, supportedText))
    foundType = payload["type"]
    if not isinstance(foundType, str) or not foundType.strip():
        raise DocumentError(
            "Document type must be non-empty text, got {!r}".format(foundType))
    if expectedType is not None and foundType != expectedType:
        raise DocumentError(
            "Document type mismatch: expected {!r}, found {!r}.".format(
                expectedType, foundType))
    data = _checkData(payload["data"])
    return copy.deepcopy(dict(data))


def saveDocument(path, data, docType="generic"):
    """Save inert ``data`` as a versioned document at ``path``.

    Writes go through the UX-06 atomic JSON writer (serialize first,
    then temp-file + replace), so a failed save raises
    :class:`DocumentError` and leaves any previous document at
    ``path`` byte-intact.
    """
    envelope = buildEnvelope(data, docType=docType)
    try:
        atomicWriteJson(path, envelope)
    except WorkspaceError as exc:
        raise DocumentError(
            "Document could not be saved to {}: {}".format(path, exc)) from exc


def loadDocument(path, expectedType=None, supportedVersions=(FORMAT_VERSION,)):
    """Load and validate the inert document at ``path``; return its data.

    Missing, malformed, and incompatible files each raise
    :class:`DocumentError` with a specific message (see
    :func:`validateEnvelope`).
    """
    target = _pathString(path)
    try:
        with open(target, "rb") as fh:
            raw = fh.read()
    except FileNotFoundError as exc:
        raise DocumentError("Document does not exist: {}".format(target)) from exc
    except OSError as exc:
        raise DocumentError(
            "Document could not be read from {}: {}".format(target, exc)) from exc
    try:
        payload = json.loads(raw.decode("utf-8"))
    except ValueError as exc:
        raise DocumentError(
            "Document at {} is malformed (not valid JSON): {}".format(target, exc)) from exc
    return validateEnvelope(
        payload, expectedType=expectedType, supportedVersions=supportedVersions)
