"""
AISpec audit log writer.

Produces hash-chained JSONL audit entries as specified in the standard.
The executor process — not the AI model — calls these functions directly.
This architectural separation ensures the audit trail is trustworthy even
if the AI model is manipulated by spec content.

Chain structure: each entry's 'prev_hash' field contains the SHA-256 hash
of the previous entry's JSON line (excluding newline). An empty string
signals the first entry. The chain can be verified offline by any tool
that can compute SHA-256.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class AuditEntry:
    event: str                          # see EVENT_* constants below
    timestamp: str = ""
    spec_name: str = ""
    spec_version: str = ""
    phase: str = ""
    step: str = ""                      # e.g. "INSTALL.2"
    step_name: str = ""
    platform: str = ""
    privilege: str = ""
    detail: str = ""
    exit_code: Optional[int] = None
    dry_run: bool = False
    prev_hash: str = ""                 # SHA-256 of previous entry JSON line
    entry_hash: str = ""                # SHA-256 of this entry JSON line (set after serialisation)


# Event constants
EVENT_EXECUTOR_START = "executor_start"
EVENT_SPEC_VERIFIED = "spec_verified"
EVENT_DETECT_COMPLETE = "detect_complete"
EVENT_STEP_BEGIN = "step_begin"
EVENT_STEP_COMPLETE = "step_complete"
EVENT_STEP_FAILED = "step_failed"
EVENT_STEP_SKIPPED = "step_skipped"
EVENT_VERIFY_PASS = "verify_pass"
EVENT_VERIFY_FAIL = "verify_fail"
EVENT_RECOVER_BEGIN = "recover_begin"
EVENT_ROLLBACK_BEGIN = "rollback_begin"
EVENT_ROLLBACK_COMPLETE = "rollback_complete"
EVENT_PHASE_COMPLETE = "phase_complete"
EVENT_PHASE_FAILED = "phase_failed"
EVENT_DOWNLOAD_BEGIN = "download_begin"
EVENT_DOWNLOAD_COMPLETE = "download_complete"
EVENT_DOWNLOAD_FAILED = "download_failed"
EVENT_HASH_VERIFIED = "hash_verified"
EVENT_HASH_MISMATCH = "hash_mismatch"
EVENT_PRIVILEGE_ESCALATION = "privilege_escalation"


class AuditLog:
    """
    Write hash-chained JSONL audit entries to a file and optionally a SIEM webhook.

    Usage:
        log = AuditLog(spec_name="chrome", log_path=Path("/var/log/aispec/chrome-20260414.audit.jsonl"))
        log.write(EVENT_STEP_BEGIN, step="INSTALL.1", step_name="Download Chrome")
    """

    def __init__(
        self,
        spec_name: str,
        spec_version: str = "",
        log_path: Optional[Path] = None,
        siem_url: Optional[str] = None,
        dry_run: bool = False,
        enabled: bool = True,
    ):
        self.spec_name = spec_name
        self.spec_version = spec_version
        self.siem_url = siem_url
        self.dry_run = dry_run
        self.enabled = enabled
        self._prev_hash = ""
        self._log_path = log_path
        self._file = None

        if enabled and log_path:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            self._file = log_path.open("a", encoding="utf-8")

    def write(
        self,
        event: str,
        phase: str = "",
        step: str = "",
        step_name: str = "",
        platform: str = "",
        privilege: str = "",
        detail: str = "",
        exit_code: Optional[int] = None,
    ) -> AuditEntry:
        if not self.enabled:
            return AuditEntry(event=event)

        entry = AuditEntry(
            event=event,
            timestamp=_now_iso(),
            spec_name=self.spec_name,
            spec_version=self.spec_version,
            phase=phase,
            step=step,
            step_name=step_name,
            platform=platform,
            privilege=privilege,
            detail=detail,
            exit_code=exit_code,
            dry_run=self.dry_run,
            prev_hash=self._prev_hash,
        )

        # Serialise without entry_hash, then compute hash
        d = asdict(entry)
        d.pop("entry_hash")
        line = json.dumps(d, separators=(",", ":"))
        entry_hash = hashlib.sha256(line.encode()).hexdigest()
        entry.entry_hash = entry_hash

        # Re-serialise with hash included
        d["entry_hash"] = entry_hash
        final_line = json.dumps(d, separators=(",", ":"))

        if self._file:
            self._file.write(final_line + "\n")
            self._file.flush()

        if self.siem_url:
            _post_siem(self.siem_url, final_line)

        self._prev_hash = entry_hash
        return entry

    def close(self) -> None:
        if self._file:
            self._file.close()
            self._file = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + "Z"


def _post_siem(url: str, json_line: str) -> None:
    """Fire-and-forget POST to SIEM webhook. Failures are logged to stderr, never abort."""
    try:
        import urllib.request
        req = urllib.request.Request(
            url,
            data=json_line.encode(),
            headers={"Content-Type": "application/x-ndjson"},
            method="POST",
        )
        urllib.request.urlopen(req, timeout=5)
    except Exception as e:
        print(f"[audit] SIEM webhook failed: {e}", file=sys.stderr)


def verify_chain(log_path: Path) -> tuple[bool, list[str]]:
    """
    Verify the hash chain integrity of an audit log file.
    Returns (ok, list_of_errors).
    """
    errors: list[str] = []
    prev_hash = ""

    with log_path.open(encoding="utf-8") as f:
        for lineno, raw_line in enumerate(f, 1):
            raw_line = raw_line.rstrip("\n")
            try:
                d = json.loads(raw_line)
            except json.JSONDecodeError as e:
                errors.append(f"Line {lineno}: JSON parse error: {e}")
                continue

            claimed_entry_hash = d.pop("entry_hash", "")
            claimed_prev_hash = d.get("prev_hash", "")

            if claimed_prev_hash != prev_hash:
                errors.append(
                    f"Line {lineno}: prev_hash mismatch (expected {prev_hash!r}, got {claimed_prev_hash!r})"
                )

            # Recompute entry hash (without entry_hash field)
            recomputed_line = json.dumps(d, separators=(",", ":"))
            computed_hash = hashlib.sha256(recomputed_line.encode()).hexdigest()

            if computed_hash != claimed_entry_hash:
                errors.append(
                    f"Line {lineno}: entry_hash mismatch — entry has been tampered with"
                )

            prev_hash = claimed_entry_hash or computed_hash

    return len(errors) == 0, errors
