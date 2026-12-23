"""Bounded document intake and optional fail-closed ClamAV scanning."""

from __future__ import annotations

import io
import os
import socket
import struct
import zipfile
from pathlib import Path

MAX_DOCUMENT_BYTES = 20 * 1024 * 1024
MAX_DOCUMENT_PAGES = 200
MAX_ZIP_ENTRIES = 2000
MAX_ZIP_EXPANDED_BYTES = 100 * 1024 * 1024
MAX_ZIP_RATIO = 100


def read_bounded(data) -> bytes:
    if isinstance(data, bytes):
        raw = data
    elif hasattr(data, "read") and hasattr(data, "seek"):
        position = data.tell()
        try:
            data.seek(0)
            raw = data.read(MAX_DOCUMENT_BYTES + 1)
        finally:
            data.seek(position)
    elif isinstance(data, str):
        raise ValueError(
            "Document path inputs are disabled; upload document bytes instead."
        )
    else:
        raise TypeError("Unsupported document input.")
    if len(raw) > MAX_DOCUMENT_BYTES:
        raise ValueError("Document exceeds the byte limit.")
    return raw


def validate_and_scan(data, extension: str) -> bytes:
    raw = read_bounded(data)
    extension = extension.lower().lstrip(".")
    if extension == "pdf":
        if not raw.startswith(b"%PDF-"):
            raise ValueError("Document content does not match its declared type.")
    elif extension == "docx":
        _validate_zip(raw, require_docx=True)
    elif extension == "txt":
        try:
            raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("Text document is not valid UTF-8.") from exc
    elif extension in {"png", "jpg", "jpeg"}:
        from PIL import Image

        expected = "PNG" if extension == "png" else "JPEG"
        try:
            image = Image.open(io.BytesIO(raw))
            if image.format != expected:
                raise ValueError("Document content does not match its declared type.")
            if image.width * image.height > 40_000_000:
                raise ValueError("Image exceeds the pixel limit.")
            image.verify()
        except (OSError, Image.DecompressionBombError) as exc:
            raise ValueError("Image document is corrupt or unreadable.") from exc
    else:
        raise ValueError("Document type is not supported.")
    _clamav_scan(raw)
    return raw


def _validate_zip(raw: bytes, *, require_docx: bool) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            entries = archive.infolist()
            if len(entries) > MAX_ZIP_ENTRIES:
                raise ValueError("Archive contains too many entries.")
            expanded = sum(item.file_size for item in entries)
            if expanded > MAX_ZIP_EXPANDED_BYTES:
                raise ValueError("Archive expands beyond the document limit.")
            for item in entries:
                if (
                    item.file_size > 0
                    and item.file_size / max(item.compress_size, 1) > MAX_ZIP_RATIO
                ):
                    raise ValueError("Archive compression ratio exceeds the limit.")
                if (
                    Path(item.filename).is_absolute()
                    or ".." in Path(item.filename).parts
                ):
                    raise ValueError("Archive contains an unsafe path.")
            if require_docx and not {
                "[Content_Types].xml",
                "word/document.xml",
            }.issubset(archive.namelist()):
                raise ValueError("ZIP content is not a valid DOCX document.")
    except zipfile.BadZipFile as exc:
        raise ValueError("Document archive is invalid.") from exc


def _clamav_scan(raw: bytes) -> None:
    required = os.getenv("DOCUMENT_CLAMD_REQUIRED", "false").lower() == "true"
    host = os.getenv("CLAMD_HOST", "")
    port = int(os.getenv("CLAMD_PORT", "3310"))
    if not host:
        if required:
            raise ValueError("Malware scanner is required but unavailable.")
        return
    with socket.create_connection((host, port), timeout=3) as client:
        client.settimeout(5)
        client.sendall(b"zINSTREAM\0")
        for offset in range(0, len(raw), 64 * 1024):
            chunk = raw[offset : offset + 64 * 1024]
            client.sendall(struct.pack("!I", len(chunk)) + chunk)
        client.sendall(struct.pack("!I", 0))
        response = client.recv(1024).decode("utf-8", errors="replace")
    if "OK" not in response or "FOUND" in response:
        raise ValueError("Document failed malware scanning.")
