"""Protect final evaluation against a pending or mismatched data decision.

This records the team's provenance decision; it does not establish legal
permission independently. The supplied basis must be reviewed by the team.
"""
from hashlib import sha256
from pathlib import Path
import json


def file_sha256(path: Path) -> str:
    h = sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def validate_dataset_decision(manifest_path: Path, docs_path: Path, chunks_path: Path, *, purpose: str) -> dict:
    if purpose not in ("development", "final"):
        raise ValueError("unsupported dataset purpose")
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise ValueError("dataset decision manifest must be an object")
    if manifest.get("purpose") != purpose or manifest.get("decision_status") != "confirmed":
        raise ValueError("final dataset decision is pending or development-only" if purpose == "final" else "development dataset decision is pending or does not match purpose")
    for key in ("dataset_id", "source_description", "permission_basis"):
        value = manifest.get(key)
        if not isinstance(value, str) or not value.strip() or value.strip().startswith("["):
            raise ValueError(f"dataset decision must document {key}")
    for label, path in (("docs_sha256", docs_path), ("chunks_sha256", chunks_path)):
        if manifest.get(label) != file_sha256(path):
            raise ValueError(f"dataset decision fingerprint mismatch: {label}")
    return manifest


def validate_final_dataset(manifest_path: Path, docs_path: Path, chunks_path: Path) -> dict:
    return validate_dataset_decision(manifest_path, docs_path, chunks_path, purpose="final")
