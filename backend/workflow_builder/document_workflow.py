"""Local, review-first invoice intake. Document text is never sent to a model."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import time

from cryptography.fernet import Fernet, MultiFernet
from django.conf import settings

INVOICE_SCHEMA_VERSION = 1
MAX_TEXT_CHARS = 2_000_000
MAX_OCR_PAGES = 25
MAX_OCR_SECONDS = 45
OCR_PAGE_TIMEOUT_SECONDS = 8


def _fernet() -> MultiFernet:
    configured = getattr(settings, "DOCUMENT_WORKFLOW_FERNET_KEYS", "") or os.getenv(
        "DOCUMENT_WORKFLOW_FERNET_KEYS", ""
    )
    keys = [
        value.strip().encode("ascii")
        for value in configured.split(",")
        if value.strip()
    ]
    if not keys:
        raise RuntimeError("Encrypted document storage is not configured.")
    try:
        return MultiFernet([Fernet(key) for key in keys])
    except Exception as exc:
        raise RuntimeError("Encrypted document storage is not configured.") from exc


def ensure_encryption_configured() -> None:
    _fernet()


def encrypt_payload(payload: dict) -> bytes:
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode(
        "utf-8"
    )
    return _fernet().encrypt(body)


def decrypt_payload(ciphertext: bytes) -> dict:
    return json.loads(_fernet().decrypt(bytes(ciphertext)).decode("utf-8"))


def rotate_ciphertext(ciphertext: bytes) -> bytes:
    """Decrypt with any configured key and re-encrypt with the first key."""
    return _fernet().rotate(bytes(ciphertext))


def _span_field(
    text: str, patterns: list[str]
) -> tuple[str | None, tuple[int, int] | None]:
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
        if match:
            value = match.group(1).strip().strip(" :\t")
            return (value or None), match.span(1)
    return None, None


def _field(
    text: str, digest: str, value: str | None, span: tuple[int, int] | None
) -> dict:
    if value is None or span is None:
        return {
            "value": None,
            "state": "unknown",
            "confidence": "unknown",
            "provenance": None,
        }
    start, end = span
    return {
        "value": value,
        "state": "proposed",
        # This is an evidence label, not a calibrated probability.
        "confidence": "source_text_match",
        "provenance": {
            "artifact_sha256": digest,
            "text_range": {"start": start, "end": end},
            "snippet": text[max(0, start - 55) : min(len(text), end + 55)],
        },
    }


def extract_invoice(text: str, digest: str) -> tuple[dict, list[str]]:
    vendor, vendor_span = _span_field(
        text, [r"(?:vendor|supplier|seller|from)\s*:\s*([^\n\r]+)"]
    )
    number, number_span = _span_field(
        text,
        [
            r"(?:invoice\s*(?:number|no\.?|#)|inv\s*#)\s*[:#]?\s*([A-Z0-9][A-Z0-9/-]{1,40})"
        ],
    )
    date, date_span = _span_field(
        text,
        [
            r"(?:invoice\s*)?date\s*:\s*([0-9]{1,4}[/-][0-9]{1,2}[/-][0-9]{1,4}|[A-Za-z]{3,9}\s+[0-9]{1,2},?\s+[0-9]{4})"
        ],
    )
    total, total_span = _span_field(
        text,
        [
            r"(?:grand\s+)?(?:invoice\s+)?(?:total|amount\s+due)\s*:?\s*((?:USD\s*)?[$€£]?\s*[0-9][0-9,]*(?:\.[0-9]{2})?)"
        ],
    )
    line_items = []
    for match in re.finditer(
        r"(?m)^\s*(?:[-*]\s*)?([^\n|]{2,80}?)\s*(?:\||\s{2,})\s*(?:USD\s*)?([$€£]?\s*[0-9][0-9,]*\.\d{2})\s*$",
        text,
    ):
        description = match.group(1).strip()
        if description and not re.search(
            r"total|amount due", description, re.IGNORECASE
        ):
            line_items.append(
                {
                    "description": description,
                    "amount": match.group(2).strip(),
                    "confidence": "source_text_match",
                    "provenance": {
                        "artifact_sha256": digest,
                        "text_range": {"start": match.start(), "end": match.end()},
                        "snippet": match.group(0).strip(),
                    },
                }
            )
        if len(line_items) >= 200:
            break
    fields = {
        "vendor": _field(text, digest, vendor, vendor_span),
        "invoice_number": _field(text, digest, number, number_span),
        "invoice_date": _field(text, digest, date, date_span),
        "total": _field(text, digest, total, total_span),
        "line_items": {
            "value": line_items,
            "state": "proposed" if line_items else "unknown",
            "confidence": "source_text_match" if line_items else "unknown",
            "provenance": [item["provenance"] for item in line_items],
        },
    }
    issues = [
        f"missing_{name}"
        for name in ("vendor", "invoice_number", "invoice_date", "total")
        if fields[name]["state"] == "unknown"
    ]
    if not line_items:
        issues.append("line_items_not_found")
    values = {name: field["value"] for name, field in fields.items()}
    from jsonschema import Draft202012Validator

    schema = {
        "type": "object",
        "required": ["vendor", "invoice_number", "invoice_date", "total", "line_items"],
        "properties": {
            "vendor": {"type": ["string", "null"]},
            "invoice_number": {"type": ["string", "null"]},
            "invoice_date": {"type": ["string", "null"]},
            "total": {"type": ["string", "null"]},
            "line_items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["description", "amount"],
                    "properties": {
                        "description": {"type": "string"},
                        "amount": {"type": "string"},
                    },
                },
            },
        },
        "additionalProperties": False,
    }
    if list(Draft202012Validator(schema).iter_errors(values)):
        issues.append("schema_validation_failed")
    return fields, issues


def _extract_text(raw: bytes, extension: str) -> tuple[str, int, list[str]]:
    issues = []
    page_count = 1
    if extension == "txt":
        return raw.decode("utf-8"), 1, issues
    if extension in {"png", "jpg", "jpeg"}:
        import pytesseract
        from PIL import Image

        image = Image.open(io.BytesIO(raw)).convert("RGB")
        try:
            return (
                pytesseract.image_to_string(image, timeout=OCR_PAGE_TIMEOUT_SECONDS),
                1,
                issues,
            )
        except Exception:  # noqa: BLE001
            return "", 1, ["ocr_unavailable"]
    if extension == "docx":
        from docx import Document

        doc = Document(io.BytesIO(raw))
        paragraph_count = len(doc.paragraphs)
        table_row_count = sum(len(table.rows) for table in doc.tables)
        page_break_count = sum(
            len(
                paragraph._p.xpath(
                    ".//w:br[@w:type='page'] | .//w:lastRenderedPageBreak"
                )
            )
            for paragraph in doc.paragraphs
        )
        if paragraph_count + table_row_count > 20_000 or page_break_count > 200:
            raise ValueError("Document exceeds the page or structure limit.")
        parts = [p.text for p in doc.paragraphs if p.text]
        parts.extend(
            " | ".join(cell.text for cell in row.cells)
            for table in doc.tables
            for row in table.rows
        )
        text = "\n".join(parts)
        if len(text) > MAX_TEXT_CHARS:
            issues.append("text_truncated")
        return text[:MAX_TEXT_CHARS], max(1, page_break_count + 1), issues
    if extension != "pdf":
        raise ValueError("Unsupported document type.")
    try:
        from pypdf import PdfReader
    except ImportError:
        try:
            import pypdfium2 as pdfium
            import pytesseract
        except ImportError as exc:
            raise ValueError(
                "PDF parsing and OCR dependencies are unavailable."
            ) from exc
        rendered = pdfium.PdfDocument(raw)
        if len(rendered) > 200:
            rendered.close()
            raise ValueError("Document exceeds the page limit.")
        try:
            started = time.monotonic()
            texts = []
            for index in range(len(rendered)):
                if (
                    index >= MAX_OCR_PAGES
                    or time.monotonic() - started >= MAX_OCR_SECONDS
                ):
                    issues.append("ocr_page_limit")
                    texts.append("")
                    continue
                texts.append(
                    pytesseract.image_to_string(
                        rendered[index].render(scale=1.5).to_pil(),
                        timeout=OCR_PAGE_TIMEOUT_SECONDS,
                    )
                )
        except Exception:  # noqa: BLE001
            issues.append("ocr_unavailable")
            texts = [""]
        page_count = len(rendered)
        rendered.close()
        return "\n\n".join(texts), page_count, issues

    reader = PdfReader(io.BytesIO(raw), strict=False)
    if reader.is_encrypted:
        raise ValueError("Password-protected PDFs cannot be processed.")
    page_count = len(reader.pages)
    if page_count > 200:
        raise ValueError("Document exceeds the page limit.")
    texts = []
    render_doc = None
    ocr_started = time.monotonic()
    ocr_pages = 0
    for index, page in enumerate(reader.pages):
        page_text = page.extract_text() or ""
        if not page_text.strip():
            if (
                ocr_pages >= MAX_OCR_PAGES
                or time.monotonic() - ocr_started >= MAX_OCR_SECONDS
            ):
                issues.append("ocr_page_limit")
                texts.append("")
                continue
            try:
                import pypdfium2 as pdfium
                import pytesseract

                if render_doc is None:
                    render_doc = pdfium.PdfDocument(raw)
                image = render_doc[index].render(scale=1.5).to_pil()
                page_text = pytesseract.image_to_string(
                    image, timeout=OCR_PAGE_TIMEOUT_SECONDS
                )
                ocr_pages += 1
            except Exception:  # noqa: BLE001
                issues.append("ocr_unavailable")
        texts.append(page_text)
    if render_doc is not None:
        render_doc.close()
    text = "\n\n".join(texts)
    return text, page_count, issues


def process_document(
    raw: bytes, filename: str, content_type: str = ""
) -> tuple[dict, str, int, str]:
    """Validate, locally OCR/parse, and return encrypted payload fields."""
    from security.documents import validate_and_scan
    from security.injection import classify_untrusted_input

    started = time.monotonic()
    digest = hashlib.sha256(raw).hexdigest()
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    payload = {
        "source_base64": base64.b64encode(raw).decode("ascii"),
        "source_filename": filename,
        "text": "",
        "fields": {},
        "issues": [],
        "safety": {"suspicious": False, "reasons": []},
    }
    status = "needs_review"
    try:
        raw = validate_and_scan(raw, extension)
        text, pages, issues = _extract_text(raw, extension)
        truncated = len(text) > MAX_TEXT_CHARS
        text = text[:MAX_TEXT_CHARS]
        fields, quality_issues = extract_invoice(text, digest)
        reasons = list(classify_untrusted_input(text))
        payload.update(
            {
                "text": text,
                "fields": fields,
                "issues": issues
                + quality_issues
                + (["text_truncated"] if truncated else []),
                "pages": pages,
                "safety": {
                    "suspicious": bool(reasons),
                    "reasons": reasons,
                    "document_content_is_untrusted": True,
                },
                "schema": "invoice.v1",
            }
        )
        if not text.strip():
            status = "partial_extraction"
            payload["issues"].append("no_text_extracted")
        elif payload["issues"]:
            status = "partial_extraction"
    except Exception as exc:  # noqa: BLE001
        status = "unreadable"
        # Do not echo parser errors, file contents, or exception details to clients.
        payload["issues"] = ["file_validation_or_parse_failed", type(exc).__name__]
    elapsed = int((time.monotonic() - started) * 1000)
    payload["measurement"] = {
        "time_to_first_value_ms": elapsed,
        "processing_cost": {
            "classification": "measured_provider_charge",
            "value": 0,
            "unit": "USD",
            "basis": "local parsing; no AI provider call",
        },
        "infrastructure_cost": {"classification": "unknown", "value": None},
    }
    return payload, status, elapsed, digest


def document_workflow_template() -> dict:
    """Publishable guided template definition; its dedicated runner owns execution."""
    return {
        "workflow_kind": "document_intake_invoice_v1",
        "version": 1,
        "title": "Review and export an invoice",
        "description": "Upload or use the sample invoice, validate and extract locally, review every proposed field, then create a read-only mock export receipt.",
        "schema": {
            "type": "object",
            "required": [
                "vendor",
                "invoice_number",
                "invoice_date",
                "total",
                "line_items",
            ],
            "properties": {
                "vendor": {"type": ["string", "null"]},
                "invoice_number": {"type": ["string", "null"]},
                "invoice_date": {"type": ["string", "null"]},
                "total": {"type": ["string", "null"]},
                "line_items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "required": ["description", "amount"],
                        "properties": {
                            "description": {"type": "string"},
                            "amount": {"type": "string"},
                        },
                    },
                },
            },
        },
        "steps": [
            {"id": "intake", "type": "document_intake", "retry": "idempotent_upload"},
            {
                "id": "validation",
                "type": "file_validation",
                "limits": {"bytes": 20971520, "pages": 200},
            },
            {
                "id": "ocr_parse",
                "type": "ocr_parse",
                "provider": "local_tesseract_pypdfium2",
            },
            {
                "id": "extract",
                "type": "structured_extract",
                "schema": "invoice.v1",
                "external_ai": False,
            },
            {"id": "quality", "type": "schema_quality_validation"},
            {"id": "review", "type": "human_review", "required": True},
            {"id": "export", "type": "mock_read_only_export", "connector_write": False},
        ],
    }


SAMPLE_INVOICE = b"""Invoice\nVendor: Cedar Peak Supplies\nInvoice Number: CPS-2026-0718\nInvoice Date: 2026-11-20\n\nDescription                         Amount\nField notebooks                    $48.00\nArchival pens                      $22.50\n\nInvoice Total: $70.50\n"""
