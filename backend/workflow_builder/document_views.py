"""Workspace-scoped document workflow endpoints with mock-only export."""

import base64
import hashlib
import json
import mimetypes
import uuid
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, NotFound, PermissionDenied
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from authentication.models import Workspace, WorkspaceMembership
from billing.usage import QuotaExceeded, admit_storage_bytes
from orchestration_contracts.models import Artifact

from .document_workflow import (
    SAMPLE_INVOICE,
    decrypt_payload,
    document_workflow_template,
    encrypt_payload,
    ensure_encryption_configured,
    process_document,
)
from .models import DocumentExportReceipt, DocumentWorkflowCase, DocumentWorkflowEvent


class DocumentEncryptionUnavailable(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "Encrypted document storage is unavailable."
    default_code = "document_encryption_unavailable"


def _role(request, workspace_id):
    membership = WorkspaceMembership.objects.filter(
        workspace_id=workspace_id, user=request.user
    ).first()
    if not membership:
        raise PermissionDenied("Workspace membership is required.")
    return membership.role


def _workspace(request, *, write=False):
    workspace_id = request.headers.get("X-Workspace-ID") or request.data.get(
        "workspace_id"
    )
    if not workspace_id:
        return None, Response(
            {"error": "Select a workspace."}, status=status.HTTP_400_BAD_REQUEST
        )
    try:
        workspace = Workspace.objects.get(pk=workspace_id)
    except (Workspace.DoesNotExist, ValueError):
        return None, Response(
            {"error": "Workspace not found."}, status=status.HTTP_404_NOT_FOUND
        )
    role = _role(request, workspace.pk)
    if write and role not in {"admin", "member"}:
        return None, Response(
            {"error": "Editor access is required."}, status=status.HTTP_403_FORBIDDEN
        )
    return workspace, None


def _append_event(case, event_type, actor, details=None):
    sequence = (
        case.events.order_by("-sequence").values_list("sequence", flat=True).first()
        or 0
    ) + 1
    return DocumentWorkflowEvent.objects.create(
        case=case,
        sequence=sequence,
        event_type=event_type,
        actor=actor,
        details=details or {},
    )


def _key_digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _meter_case_payload_delta(case, ciphertext, revision):
    delta = len(ciphertext) - len(case.encrypted_payload)
    if delta > 0:
        admit_storage_bytes(
            case.workspace_id,
            event_key=f"document-revision:{case.pk}:{revision}",
            byte_count=delta,
        )
    elif delta < 0:
        from billing.usage import release_storage_bytes

        release_storage_bytes(
            case.workspace_id,
            event_key=f"document-revision-release:{case.pk}:{revision}",
            byte_count=-delta,
        )
    return ciphertext


def _case_data(case, *, include_text=True, duplicate=False):
    try:
        payload = decrypt_payload(case.encrypted_payload)
    except Exception as exc:
        raise DocumentEncryptionUnavailable() from exc
    export_data = {
        name: field.get("value") for name, field in payload.get("fields", {}).items()
    }
    export_digest = hashlib.sha256(
        json.dumps(
            export_data, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
    ).hexdigest()
    export_rows = []
    for receipt in case.export_receipts.all():
        receipt_body = dict(receipt.receipt)
        recorded_receipt_digest = receipt_body.pop("receipt_sha256", "")
        receipt_digest = hashlib.sha256(
            json.dumps(receipt_body, sort_keys=True, separators=(",", ":")).encode(
                "utf-8"
            )
        ).hexdigest()
        export_rows.append(
            {
                "mode": receipt.mode,
                "status": receipt.status,
                "payload_sha256": receipt.payload_sha256,
                "receipt": receipt.receipt,
                "data": export_data,
                "verification": {
                    "payload_digest_matches": export_digest == receipt.payload_sha256,
                    "receipt_digest_matches": receipt_digest == recorded_receipt_digest,
                },
                "created_at": receipt.created_at,
            }
        )
    data = {
        "id": str(case.pk),
        "workspace_id": str(case.workspace_id),
        "status": case.status,
        "revision": case.revision,
        "schema": payload.get("schema", "invoice.v1"),
        "schema_version": case.schema_version,
        "source": {
            "filename": payload.get("source_filename", case.source_filename),
            "content_type": case.source_content_type,
            "bytes": case.source_bytes,
            "sha256": case.source_sha256,
            "artifact_kind": "source_document",
        },
        "fields": payload.get("fields", {}),
        "issues": payload.get("issues", []),
        "safety": payload.get("safety", {}),
        "measurement": payload.get("measurement", {}),
        "corrections": payload.get("corrections", []),
        "review": payload.get("review"),
        "events": [
            {
                "sequence": event.sequence,
                "type": event.event_type,
                "actor_id": str(event.actor_id) if event.actor_id else None,
                "details": event.details,
                "created_at": event.created_at,
            }
            for event in case.events.all()
        ],
        "exports": export_rows,
        "duplicate": duplicate,
    }
    if include_text:
        data["source_text"] = payload.get("text", "")
    return data


class DocumentWorkflowViewSet(viewsets.ViewSet):
    permission_classes = (IsAuthenticated,)
    parser_classes = (MultiPartParser, FormParser, JSONParser)

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not getattr(settings, "DOCUMENT_WORKFLOW_ENABLED", False):
            raise NotFound("Document workflow is not enabled.")

    def list(self, request):
        workspace, error = _workspace(request)
        if error:
            return error
        rows = DocumentWorkflowCase.objects.filter(workspace=workspace)[:100]
        case_rows = []
        try:
            for row in rows:
                payload = decrypt_payload(row.encrypted_payload)
                case_rows.append(
                    {
                        "id": str(row.pk),
                        "filename": payload.get("source_filename", row.source_filename),
                        "sha256": row.source_sha256,
                        "status": row.status,
                        "created_at": row.created_at,
                    }
                )
        except Exception as exc:
            raise DocumentEncryptionUnavailable() from exc
        return Response({"template": document_workflow_template(), "cases": case_rows})

    def create(self, request):
        workspace, error = _workspace(request, write=True)
        if error:
            return error
        idem = request.headers.get("Idempotency-Key", "").strip()
        if not idem or len(idem) > 255:
            return Response(
                {"error": "Idempotency-Key is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        idem_digest = _key_digest(idem)
        sample = str(request.data.get("sample", "")).lower() in {"1", "true", "yes"}
        uploaded = request.FILES.get("file")
        if not sample and not uploaded:
            return Response(
                {"error": "Upload a PDF, DOCX, TXT, PNG or JPEG document."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if sample:
            raw, filename, content_type = (
                SAMPLE_INVOICE,
                "sample-invoice.txt",
                "text/plain",
            )
        else:
            if uploaded.size > 20 * 1024 * 1024:
                return Response(
                    {"error": "Document exceeds the 20 MiB limit."},
                    status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                )
            raw, filename = (
                uploaded.read(20 * 1024 * 1024 + 1),
                uploaded.name.replace("\\", "/").rsplit("/", 1)[-1][:255],
            )
            content_type = (
                mimetypes.guess_type(filename)[0] or "application/octet-stream"
            )
            if len(raw) > 20 * 1024 * 1024:
                return Response(
                    {"error": "Document exceeds the 20 MiB limit."},
                    status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                )
        digest = hashlib.sha256(raw).hexdigest()
        prior = DocumentWorkflowCase.objects.filter(
            workspace=workspace, idempotency_key=idem_digest
        ).first()
        if prior:
            if prior.source_sha256 != digest:
                return Response(
                    {"error": "Idempotency key was already used for another document."},
                    status=status.HTTP_409_CONFLICT,
                )
            return Response(
                _case_data(prior, duplicate=True), status=status.HTTP_200_OK
            )
        prior = DocumentWorkflowCase.objects.filter(
            workspace=workspace, source_sha256=digest
        ).first()
        if prior:
            return Response(
                _case_data(prior, duplicate=True), status=status.HTTP_200_OK
            )
        try:
            ensure_encryption_configured()
            payload, case_status, elapsed_ms, digest = process_document(
                raw, filename, content_type
            )
            payload["source_filename"] = filename
            ciphertext = encrypt_payload(payload)
        except RuntimeError:
            return Response(
                {"error": "Encrypted document storage is unavailable."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        try:
            with transaction.atomic():
                Workspace.objects.select_for_update().get(pk=workspace.pk)
                case = DocumentWorkflowCase(
                    workspace=workspace,
                    created_by=request.user,
                    idempotency_key=idem_digest,
                    source_sha256=digest,
                    source_filename=f"document-{digest[:12]}.{(filename.rsplit('.', 1)[-1].lower() if '.' in filename and filename.rsplit('.', 1)[-1].lower() in {'pdf', 'docx', 'txt', 'png', 'jpg', 'jpeg'} else 'bin')}",
                    source_content_type=content_type[:128],
                    source_bytes=len(raw),
                    encrypted_payload=ciphertext,
                    status=case_status,
                    processing_ms=elapsed_ms,
                    retention_until=timezone.now()
                    + timedelta(
                        days=int(
                            getattr(settings, "DOCUMENT_WORKFLOW_RETENTION_DAYS", 30)
                        )
                    ),
                )
                admit_storage_bytes(
                    workspace.pk,
                    event_key=f"document-case:{case.pk}",
                    byte_count=len(ciphertext),
                )
                case.save(force_insert=True)
                Artifact.objects.create(
                    workspace=workspace,
                    kind="source_document",
                    content_type=content_type[:128],
                    storage_key=f"document-workflow:{case.pk}:encrypted-payload",
                    checksum_sha256=digest,
                    metadata={
                        "case_id": str(case.pk),
                        "encryption_version": case.encryption_version,
                        "retention_until": case.retention_until.isoformat(),
                    },
                )
                _append_event(
                    case,
                    "document_received",
                    request.user,
                    {"bytes": len(raw), "sha256": digest, "sample": sample},
                )
                _append_event(
                    case,
                    "file_validation_completed",
                    request.user,
                    {"valid": case_status != "unreadable", "status": case_status},
                )
                _append_event(
                    case,
                    (
                        "ocr_parse_completed"
                        if payload.get("text")
                        else "ocr_parse_unavailable"
                    ),
                    request.user,
                    {
                        "pages": payload.get("pages", 0),
                        "issues": payload.get("issues", []),
                    },
                )
                if payload.get("text"):
                    Artifact.objects.create(
                        workspace=workspace,
                        kind="extraction",
                        content_type="application/json",
                        storage_key=f"document-workflow:{case.pk}:encrypted-payload",
                        checksum_sha256=hashlib.sha256(
                            json.dumps(
                                payload.get("fields", {}), sort_keys=True
                            ).encode()
                        ).hexdigest(),
                        metadata={
                            "case_id": str(case.pk),
                            "schema": "invoice.v1",
                            "revision": case.revision,
                        },
                    )
                    _append_event(
                        case,
                        "extraction_completed",
                        request.user,
                        {
                            "field_count": len(payload.get("fields", {})),
                            "issue_count": len(payload.get("issues", [])),
                            "suspicious": bool(
                                payload.get("safety", {}).get("suspicious")
                            ),
                        },
                    )
                else:
                    _append_event(
                        case, "extraction_failed", request.user, {"status": case_status}
                    )
                _append_event(
                    case,
                    "quality_validation_completed",
                    request.user,
                    {
                        "valid": not payload.get("issues"),
                        "issues": payload.get("issues", []),
                    },
                )
                _append_event(case, "review_ready", request.user, {"required": True})
        except QuotaExceeded as exc:
            return Response(
                {
                    "error": "Workspace storage limit reached.",
                    "metric": exc.metric,
                    "used": exc.used,
                    "limit": exc.limit,
                },
                status=status.HTTP_402_PAYMENT_REQUIRED,
            )
        except IntegrityError:
            existing = (
                DocumentWorkflowCase.objects.filter(workspace=workspace)
                .filter(idempotency_key=idem_digest)
                .first()
                or DocumentWorkflowCase.objects.filter(
                    workspace=workspace, source_sha256=digest
                ).first()
            )
            if existing:
                return Response(
                    _case_data(existing, duplicate=True), status=status.HTTP_200_OK
                )
            return Response(
                {"error": "Document intake could not be recorded."},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(_case_data(case), status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["get"], url_path=r"(?P<case_id>[0-9a-f-]+)")
    def retrieve_case(self, request, case_id=None):
        workspace, error = _workspace(request)
        if error:
            return error
        case = get_object_or_404(
            DocumentWorkflowCase.objects.filter(workspace=workspace), pk=case_id
        )
        return Response(_case_data(case))

    @action(detail=False, methods=["post"], url_path=r"(?P<case_id>[0-9a-f-]+)/retry")
    def retry(self, request, case_id=None):
        workspace, error = _workspace(request, write=True)
        if error:
            return error
        idem = request.headers.get("Idempotency-Key", "").strip()
        if not idem or len(idem) > 255:
            return Response(
                {"error": "Idempotency-Key is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        idem_digest = _key_digest(idem)
        with transaction.atomic():
            case = get_object_or_404(
                DocumentWorkflowCase.objects.select_for_update().filter(
                    workspace=workspace
                ),
                pk=case_id,
            )
            if case.events.filter(
                event_type="retry_requested", details__idempotency_key=idem_digest
            ).exists():
                return Response(_case_data(case, duplicate=True))
            if case.status not in {"unreadable", "partial_extraction"}:
                return Response(
                    {"error": "Only unreadable or partial cases can be retried."},
                    status=status.HTTP_409_CONFLICT,
                )
            try:
                prior_payload = decrypt_payload(case.encrypted_payload)
                raw = base64.b64decode(prior_payload["source_base64"], validate=True)
                original_filename = prior_payload.get(
                    "source_filename", case.source_filename
                )
                payload, case_status, elapsed_ms, _digest = process_document(
                    raw, original_filename, case.source_content_type
                )
                payload["source_filename"] = original_filename
                case.encrypted_payload = _meter_case_payload_delta(
                    case, encrypt_payload(payload), case.revision + 1
                )
            except QuotaExceeded as exc:
                return Response(
                    {
                        "error": "Workspace storage limit reached.",
                        "metric": exc.metric,
                        "used": exc.used,
                        "limit": exc.limit,
                    },
                    status=status.HTTP_402_PAYMENT_REQUIRED,
                )
            except Exception:  # noqa: BLE001
                return Response(
                    {"error": "Encrypted document retry failed."},
                    status=status.HTTP_503_SERVICE_UNAVAILABLE,
                )
            case.status, case.processing_ms = case_status, elapsed_ms
            case.revision += 1
            case.save(
                update_fields=[
                    "encrypted_payload",
                    "status",
                    "processing_ms",
                    "revision",
                    "updated_at",
                ]
            )
            _append_event(
                case,
                "retry_requested",
                request.user,
                {
                    "idempotency_key": idem_digest,
                    "revision": case.revision,
                    "status": case_status,
                },
            )
            _append_event(
                case,
                "extraction_completed" if payload.get("text") else "extraction_failed",
                request.user,
                {"issue_count": len(payload.get("issues", []))},
            )
            if payload.get("text"):
                Artifact.objects.create(
                    workspace=workspace,
                    kind="extraction",
                    content_type="application/json",
                    storage_key=f"document-workflow:{case.pk}:encrypted-payload",
                    checksum_sha256=hashlib.sha256(
                        json.dumps(payload.get("fields", {}), sort_keys=True).encode()
                    ).hexdigest(),
                    metadata={
                        "case_id": str(case.pk),
                        "schema": "invoice.v1",
                        "revision": case.revision,
                    },
                )
        return Response(_case_data(case))

    @action(detail=False, methods=["patch"], url_path=r"(?P<case_id>[0-9a-f-]+)/review")
    def review(self, request, case_id=None):
        workspace, error = _workspace(request, write=True)
        if error:
            return error
        with transaction.atomic():
            case = get_object_or_404(
                DocumentWorkflowCase.objects.select_for_update().filter(
                    workspace=workspace
                ),
                pk=case_id,
            )
            if case.export_receipts.exists():
                return Response(
                    {
                        "error": "This reviewed version already has an export receipt; create a new intake for changes."
                    },
                    status=status.HTTP_409_CONFLICT,
                )
            if case.status in {"rejected", "exported", "unreadable"}:
                return Response(
                    {"error": "This document cannot be reviewed in its current state."},
                    status=status.HTTP_409_CONFLICT,
                )
            payload = decrypt_payload(case.encrypted_payload)
            action_name = request.data.get("action", "approve")
            if action_name == "reject":
                case.status = "rejected"
                payload["review"] = {
                    "decision": "rejected",
                    "reviewer_id": str(request.user.pk),
                    "reason": str(request.data.get("reason", ""))[:500],
                    "at": timezone.now().isoformat(),
                }
                event_type = "review_rejected"
            elif action_name == "approve":
                corrections = request.data.get("corrections", {})
                allowed = {
                    "vendor",
                    "invoice_number",
                    "invoice_date",
                    "total",
                    "line_items",
                }
                if not isinstance(corrections, dict) or not set(corrections).issubset(
                    allowed
                ):
                    return Response(
                        {"error": "Corrections must use the invoice.v1 field names."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                correction_rows = payload.setdefault("corrections", [])
                for field_name, value in corrections.items():
                    if field_name == "line_items":
                        valid = (
                            isinstance(value, list)
                            and len(value) <= 200
                            and all(
                                isinstance(row, dict)
                                and isinstance(row.get("description"), str)
                                and isinstance(row.get("amount"), str)
                                for row in value
                            )
                        )
                    else:
                        valid = isinstance(value, str) and len(value) <= 1000
                    if not valid:
                        return Response(
                            {"error": f"Invalid correction for {field_name}."},
                            status=status.HTTP_400_BAD_REQUEST,
                        )
                    field = payload["fields"][field_name]
                    correction_rows.append(
                        {
                            "field": field_name,
                            "before": field.get("value"),
                            "after": value,
                            "reviewer_id": str(request.user.pk),
                            "at": timezone.now().isoformat(),
                        }
                    )
                    field.update(
                        {
                            "value": value,
                            "state": "corrected",
                            "confidence": "human_corrected",
                        }
                    )
                payload["review"] = {
                    "decision": "approved",
                    "reviewer_id": str(request.user.pk),
                    "at": timezone.now().isoformat(),
                }
                case.status = "reviewed"
                event_type = "review_approved"
            else:
                return Response(
                    {"error": "Action must be approve or reject."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            try:
                case.encrypted_payload = _meter_case_payload_delta(
                    case, encrypt_payload(payload), case.revision + 1
                )
            except RuntimeError as exc:
                raise DocumentEncryptionUnavailable() from exc
            except QuotaExceeded as exc:
                return Response(
                    {
                        "error": "Workspace storage limit reached.",
                        "metric": exc.metric,
                        "used": exc.used,
                        "limit": exc.limit,
                    },
                    status=status.HTTP_402_PAYMENT_REQUIRED,
                )
            case.revision += 1
            case.save(
                update_fields=["encrypted_payload", "status", "revision", "updated_at"]
            )
            if action_name == "approve":
                values = {
                    name: field.get("value")
                    for name, field in payload.get("fields", {}).items()
                }
                Artifact.objects.create(
                    workspace=workspace,
                    kind="reviewed_extraction",
                    content_type="application/json",
                    storage_key=f"document-workflow:{case.pk}:encrypted-payload",
                    checksum_sha256=hashlib.sha256(
                        json.dumps(
                            values,
                            sort_keys=True,
                            separators=(",", ":"),
                            ensure_ascii=False,
                        ).encode("utf-8")
                    ).hexdigest(),
                    metadata={
                        "case_id": str(case.pk),
                        "schema": "invoice.v1",
                        "revision": case.revision,
                    },
                )
            _append_event(
                case,
                event_type,
                request.user,
                {
                    "revision": case.revision,
                    "corrected_fields": (
                        sorted(request.data.get("corrections", {}).keys())
                        if action_name == "approve"
                        else []
                    ),
                },
            )
        return Response(_case_data(case))

    @action(detail=False, methods=["post"], url_path=r"(?P<case_id>[0-9a-f-]+)/export")
    def export(self, request, case_id=None):
        workspace, error = _workspace(request, write=True)
        if error:
            return error
        case = get_object_or_404(
            DocumentWorkflowCase.objects.filter(workspace=workspace), pk=case_id
        )
        if request.data.get("mode", "mock_read_only") != "mock_read_only":
            return Response(
                {
                    "error": "Production connector export is disabled here; it requires an exact approved EffectIntent and connection policy."
                },
                status=status.HTTP_409_CONFLICT,
            )
        idem = request.headers.get("Idempotency-Key", "").strip()
        if not idem or len(idem) > 255:
            return Response(
                {"error": "Idempotency-Key is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        idem_digest = _key_digest(idem)
        with transaction.atomic():
            case = DocumentWorkflowCase.objects.select_for_update().get(
                workspace=workspace, pk=case.pk
            )
            existing = DocumentExportReceipt.objects.filter(
                case=case, idempotency_key=idem_digest
            ).first()
            if existing:
                try:
                    payload = decrypt_payload(case.encrypted_payload)
                except Exception as exc:
                    raise DocumentEncryptionUnavailable() from exc
                export_data = {
                    name: field.get("value")
                    for name, field in payload.get("fields", {}).items()
                }
                return Response(
                    {
                        "receipt": existing.receipt,
                        "data": export_data,
                        "duplicate": True,
                        "effect_status": "proposed",
                    }
                )
            if case.status != "reviewed":
                return Response(
                    {"error": "Review and approve the extraction before exporting."},
                    status=status.HTTP_409_CONFLICT,
                )
            try:
                payload = decrypt_payload(case.encrypted_payload)
            except Exception as exc:
                raise DocumentEncryptionUnavailable() from exc
            export_data = {
                name: field.get("value")
                for name, field in payload.get("fields", {}).items()
            }
            encoded = json.dumps(
                export_data, sort_keys=True, separators=(",", ":"), ensure_ascii=False
            )
            digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
            receipt_body = {
                "receipt_id": str(uuid.uuid4()),
                "case_id": str(case.pk),
                "mode": "mock_read_only",
                "effect_status": "proposed",
                "external_write": False,
                "payload_sha256": digest,
                "created_at": timezone.now().isoformat(),
            }
            receipt_body["receipt_sha256"] = hashlib.sha256(
                json.dumps(receipt_body, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest()
            receipt = DocumentExportReceipt.objects.create(
                case=case,
                idempotency_key=idem_digest,
                mode="mock_read_only",
                status="mock_receipt_created",
                payload_sha256=digest,
                receipt=receipt_body,
                created_by=request.user,
            )
            _append_event(
                case,
                "mock_export_receipt_created",
                request.user,
                {
                    "receipt_id": receipt_body["receipt_id"],
                    "payload_sha256": digest,
                    "external_write": False,
                },
            )
        return Response(
            {
                "receipt": receipt.receipt,
                "data": export_data,
                "duplicate": False,
                "effect_status": "proposed",
            },
            status=status.HTTP_201_CREATED,
        )
