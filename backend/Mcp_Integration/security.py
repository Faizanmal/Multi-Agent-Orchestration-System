"""Safe MCP payloads for logs, persistence and API responses."""


def sanitize_payload(value):
    sensitive = (
        "token",
        "secret",
        "password",
        "api_key",
        "authorization",
        "cookie",
        "credential",
    )
    if isinstance(value, dict):
        return {
            key: (
                "[REDACTED]"
                if any(part in str(key).lower() for part in sensitive)
                else sanitize_payload(item)
            )
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [sanitize_payload(item) for item in value]
    return value
