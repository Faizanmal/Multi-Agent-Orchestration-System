"""Canonical path resolution constrained to an explicit tenant-owned root."""

from pathlib import Path


def normalize_scoped_path(
    value: str, root: str | Path, *, must_exist: bool = True
) -> Path:
    raw = Path(value)
    if ".." in raw.parts:
        raise ValueError("Path traversal is not permitted.")
    resolved_root = Path(root).resolve()
    candidate = (resolved_root / raw if not raw.is_absolute() else raw).resolve(
        strict=must_exist
    )
    if not candidate.is_relative_to(resolved_root):
        raise ValueError("Path is outside the permitted directory.")
    return candidate
