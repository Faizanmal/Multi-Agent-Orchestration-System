"""Credential storage boundary. Callers receive plaintext only inside this module."""

import base64
import json
import os
import secrets

from cryptography.fernet import Fernet
from django.conf import settings
from django.utils import timezone

from authentication.encryption_utils import encryption_util

from .connection_policy import authorize_connection_tool
from .models import IntegrationConnection


def store_credentials(connection: IntegrationConnection, values: dict) -> None:
    if not isinstance(values, dict):
        raise TypeError("Credentials must be an object.")
    raw = json.dumps(values).encode()
    kms_key = getattr(settings, "CREDENTIALS_KMS_KEY_NAME", "")
    if kms_key:
        data_key = secrets.token_bytes(32)
        wrapped = _kms_crypt(kms_key, "encrypt", data_key)
        ciphertext = Fernet(base64.urlsafe_b64encode(data_key)).encrypt(raw).decode()
        connection.encrypted_credentials = json.dumps(
            {
                "version": 1,
                "wrapped_key": base64.b64encode(wrapped).decode(),
                "ciphertext": ciphertext,
            }
        )
        connection.credential_key_id = kms_key
    else:
        keyring = _fernet_keyring()
        key_id = getattr(settings, "CREDENTIALS_FERNET_KEY_ID", "credentials-v1")
        configured_key = keyring.get(key_id)
        if not configured_key and not settings.DEBUG:
            raise RuntimeError(
                "Credential encryption is not configured; configure a KMS key or dedicated Fernet key."
            )
        if configured_key:
            connection.encrypted_credentials = (
                Fernet(configured_key.encode()).encrypt(raw).decode()
            )
            connection.credential_key_id = key_id
        else:
            # Development compatibility only. Production writes fail closed above.
            connection.encrypted_credentials = encryption_util.encrypt(raw.decode())
            connection.credential_key_id = "django-secret-key-legacy"
    connection.save(
        update_fields=["encrypted_credentials", "credential_key_id", "updated_at"]
    )


def authorized_credentials(
    *,
    connection_id,
    run_workspace_id,
    tool_name,
    action,
    mode="live",
    estimated_cost=None,
    resource=None,
    fields=None,
    risk_level="low",
    run_id=None,
    actor=None,
) -> tuple[IntegrationConnection, dict]:
    connection = authorize_connection_tool(
        connection_id=connection_id,
        run_workspace_id=run_workspace_id,
        tool_name=tool_name,
        action=action,
        mode=mode,
        estimated_cost=estimated_cost,
        resource=resource,
        fields=fields,
        risk_level=risk_level,
        run_id=run_id,
        actor=actor,
    )
    if not connection.encrypted_credentials:
        raise PermissionError("Connection credentials are unavailable.")
    if connection.credential_key_id and connection.credential_key_id.startswith(
        "projects/"
    ):
        envelope = json.loads(connection.encrypted_credentials)
        data_key = _kms_crypt(
            connection.credential_key_id,
            "decrypt",
            base64.b64decode(envelope["wrapped_key"]),
        )
        raw = Fernet(base64.urlsafe_b64encode(data_key)).decrypt(
            envelope["ciphertext"].encode()
        )
        values = json.loads(raw)
    elif connection.credential_key_id == "django-secret-key-legacy":
        values = json.loads(encryption_util.decrypt(connection.encrypted_credentials))
    else:
        configured_key = _fernet_keyring().get(connection.credential_key_id)
        if not configured_key:
            raise RuntimeError("Credential decryption key is unavailable.")
        values = json.loads(
            Fernet(configured_key.encode()).decrypt(
                connection.encrypted_credentials.encode()
            )
        )
    connection.last_used_at = timezone.now()
    connection.save(update_fields=["last_used_at", "updated_at"])
    return connection, values


def revoke_connection(connection: IntegrationConnection) -> None:
    connection.status = "revoked"
    connection.revoked_at = timezone.now()
    connection.encrypted_credentials = ""
    connection.save(
        update_fields=["status", "revoked_at", "encrypted_credentials", "updated_at"]
    )


def rotate_connection_key(
    connection: IntegrationConnection, new_key_name: str = ""
) -> None:
    """Rewrap the DEK or re-encrypt credentials with the configured active key."""
    old_key_name = connection.credential_key_id
    target_key_name = new_key_name or getattr(settings, "CREDENTIALS_KMS_KEY_NAME", "")
    if old_key_name.startswith("projects/") and target_key_name.startswith("projects/"):
        envelope = json.loads(connection.encrypted_credentials)
        data_key = _kms_crypt(
            old_key_name, "decrypt", base64.b64decode(envelope["wrapped_key"])
        )
        wrapped_key = _kms_crypt(target_key_name, "encrypt", data_key)
        envelope["wrapped_key"] = base64.b64encode(wrapped_key).decode()
        connection.encrypted_credentials = json.dumps(envelope)
        connection.credential_key_id = target_key_name
    else:
        keyring = _fernet_keyring()
        old_key = keyring.get(old_key_name)
        target_key_id = getattr(settings, "CREDENTIALS_FERNET_KEY_ID", "credentials-v1")
        target_key = keyring.get(target_key_id)
        if not old_key or not target_key:
            raise RuntimeError(
                "Current and active Fernet keys must be present in the keyring."
            )
        raw = Fernet(old_key.encode()).decrypt(
            connection.encrypted_credentials.encode()
        )
        connection.encrypted_credentials = (
            Fernet(target_key.encode()).encrypt(raw).decode()
        )
        connection.credential_key_id = target_key_id
    connection.save(
        update_fields=["encrypted_credentials", "credential_key_id", "updated_at"]
    )


def _fernet_keyring():
    raw = getattr(settings, "CREDENTIALS_FERNET_KEYS", "") or os.getenv(
        "CREDENTIALS_FERNET_KEYS", ""
    )
    if raw:
        try:
            keys = json.loads(raw)
            if isinstance(keys, dict) and all(
                isinstance(key_id, str) and isinstance(key, str)
                for key_id, key in keys.items()
            ):
                return keys
        except (TypeError, ValueError):
            pass
    single = getattr(settings, "CREDENTIALS_FERNET_KEY", "") or os.getenv(
        "CREDENTIALS_FERNET_KEY", ""
    )
    if single:
        return {
            getattr(settings, "CREDENTIALS_FERNET_KEY_ID", "credentials-v1"): single
        }
    return {}


def _kms_crypt(key_name: str, operation: str, payload: bytes) -> bytes:
    """Wrap or unwrap a per-connection DEK using Google Cloud KMS."""
    import google.auth
    from google.auth.transport.requests import AuthorizedSession

    credentials, _ = google.auth.default(
        scopes=["https://www.googleapis.com/auth/cloud-platform"]
    )
    session = AuthorizedSession(credentials)
    response = session.post(
        f"https://cloudkms.googleapis.com/v1/{key_name}:{operation}",
        json={
            "plaintext" if operation == "encrypt" else "ciphertext": base64.b64encode(
                payload
            ).decode()
        },
        timeout=10,
    )
    response.raise_for_status()
    result_key = "ciphertext" if operation == "encrypt" else "plaintext"
    return base64.b64decode(response.json()[result_key])
