"""
AISpec manifest tracker.

Records every system change made during installation so the uninstall phase
can cleanly reverse them — even if the original spec file is unavailable.

The manifest is the ground truth of what was actually installed. It differs
from the spec's declared UNINSTALL section in one important way: the manifest
records what ACTUALLY happened, not what was planned. If a step partially
failed and recovered via a different path, the manifest reflects reality.

Format: YAML-like key-value pairs, one change per record block.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class ManifestEntry:
    type: str           # file | directory | registry | service | shortcut | env_var | cert | firewall | process_killed
    action: str         # created | modified | deleted (relative to pre-install state)
    path: str           # canonical path or key
    platform: str = ""
    detail: str = ""    # e.g. original value for env_var modifications
    timestamp: str = ""
    step: str = ""      # e.g. "INSTALL.3"


@dataclass
class Manifest:
    spec_name: str
    spec_version: str
    publisher: str
    product_code: str
    upgrade_code: str
    installed_version: str
    install_timestamp: str = ""
    platform: str = ""
    entries: list[ManifestEntry] = field(default_factory=list)

    def record(
        self,
        type: str,
        action: str,
        path: str,
        platform: str = "",
        detail: str = "",
        step: str = "",
    ) -> None:
        self.entries.append(ManifestEntry(
            type=type,
            action=action,
            path=path,
            platform=platform,
            detail=detail,
            timestamp=_now_iso(),
            step=step,
        ))

    def record_file(self, path: str, step: str = "") -> None:
        self.record("file", "created", path, step=step)

    def record_directory(self, path: str, step: str = "") -> None:
        self.record("directory", "created", path, step=step)

    def record_registry(self, key: str, detail: str = "", step: str = "") -> None:
        self.record("registry", "created", key, detail=detail, step=step)

    def record_service(self, name: str, step: str = "") -> None:
        self.record("service", "created", name, step=step)

    def record_env_var(self, name: str, original_value: str = "", step: str = "") -> None:
        self.record("env_var", "modified", name, detail=original_value, step=step)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2)

    @classmethod
    def load(cls, path: Path) -> "Manifest":
        with path.open(encoding="utf-8") as f:
            d = json.load(f)
        entries = [ManifestEntry(**e) for e in d.pop("entries", [])]
        m = cls(**d)
        m.entries = entries
        return m

    def summary(self) -> str:
        """Human-readable summary for --show-manifest."""
        lines = [
            f"AISpec Manifest",
            f"  Package:   {self.spec_name} {self.installed_version}",
            f"  Publisher: {self.publisher}",
            f"  Installed: {self.install_timestamp}",
            f"  Platform:  {self.platform}",
            f"  Changes:   {len(self.entries)}",
            "",
        ]
        type_groups: dict[str, list[ManifestEntry]] = {}
        for e in self.entries:
            type_groups.setdefault(e.type, []).append(e)

        for t, entries in type_groups.items():
            lines.append(f"  {t.upper()} ({len(entries)})")
            for e in entries[:10]:  # cap display at 10 per type
                lines.append(f"    {e.action}: {e.path}")
            if len(entries) > 10:
                lines.append(f"    ... and {len(entries) - 10} more")
            lines.append("")

        return "\n".join(lines)


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + "Z"
