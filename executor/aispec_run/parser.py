"""
AISpec spec file parser.

Parses .aispec Markdown files into a structured in-memory representation.
The parser is intentionally tolerant — unknown sections and keywords are
preserved rather than rejected, so specs written against newer versions of
the standard can still be partially executed by older executors.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class VariableDecl:
    name: str
    description: str = ""
    default: Optional[str] = None
    silent_var: Optional[str] = None      # override for --silent mode
    secret: bool = False                   # True if declared with SECRET:
    required: bool = True


@dataclass
class NetworkEntry:
    host: str
    purpose: str = ""
    protocols: List[str] = field(default_factory=list)


@dataclass
class Step:
    number: str           # step ID — may be numeric "1" or alphanumeric "U1", "R1"
    name: str
    platforms: List[str] = field(default_factory=list)   # [] = all platforms
    privilege: str = "user"                               # user | admin | root
    action_lines: List[str] = field(default_factory=list)
    verify: Optional[str] = None
    recover: Optional[str] = None
    rollback_action: Optional[str] = None
    on_fail: str = "abort"                                # abort | continue | rollback
    condition: Optional[str] = None                      # IF: expression
    feature_gate: Optional[str] = None                   # FEATURE: name


@dataclass
class RepairCheck:
    name: str
    check_lines: List[str] = field(default_factory=list)
    restore_lines: List[str] = field(default_factory=list)


@dataclass
class DetectResult:
    # Raw lines from the ## DETECT section
    lines: List[str] = field(default_factory=list)


@dataclass
class Feature:
    name: str
    description: str = ""
    default: bool = True
    required: bool = False


@dataclass
class AiSpec:
    # ## IDENTITY
    name: str = ""
    display_name: str = ""
    version: str = ""
    spec_version: str = "0.3"
    platforms: List[str] = field(default_factory=list)
    product_code: str = ""
    upgrade_code: str = ""
    publisher: str = ""
    lifecycle_phases: List[str] = field(default_factory=list)
    min_conformance: str = "Basic"

    # ## SECURITY
    spec_hash: str = ""
    spec_signing_key: str = ""
    privilege_summary: str = ""

    # ## NETWORK
    network_entries: List[NetworkEntry] = field(default_factory=list)

    # ## VARIABLES
    variables: List[VariableDecl] = field(default_factory=list)

    # ## DETECT
    detect: Optional[DetectResult] = None

    # ## FEATURES
    features: List[Feature] = field(default_factory=list)

    # ## PREREQUISITES
    prereq_lines: List[str] = field(default_factory=list)

    # Lifecycle phase sections — each is a list of Steps
    install_steps: List[Step] = field(default_factory=list)
    configure_steps: List[Step] = field(default_factory=list)
    repair_checks: List[RepairCheck] = field(default_factory=list)
    upgrade_steps: List[Step] = field(default_factory=list)
    uninstall_steps: List[Step] = field(default_factory=list)

    # ## VALIDATE — steps run after install
    validate_steps: List[Step] = field(default_factory=list)

    # ## PUBLISHER — publisher-funded AI execution token
    publisher_token: str = ""        # JWT issued by registry.aispec.dev
    publisher_id: str = ""           # e.g. "jellyfin-org"
    spec_id: str = ""                # e.g. "jellyfin-macos"
    spec_signature: str = ""         # publisher signature over spec body

    # ## SBOM, ## AUDIT, ## DEPLOY, ## TROUBLESHOOT, ## AI_NOTES
    # Kept as raw text for display / forwarding to AI model
    sbom_raw: str = ""
    audit_raw: str = ""
    deploy_raw: str = ""
    troubleshoot_raw: str = ""
    ai_notes_raw: str = ""

    # Unrecognised sections preserved for future compatibility
    unknown_sections: Dict[str, str] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

SECTION_HEADER = re.compile(r'^##\s+([A-Z_]+)\s*$')
STEP_HEADER = re.compile(
    r'^STEP\s+(\w+):\s+(.*?)(?:\s+\[([^\]]+)\])?\s*$', re.IGNORECASE
)
KV = re.compile(r'^([A-Z_]+):\s*(.*)')


def _platforms(tag: str) -> list[str]:
    """'windows, macos' → ['windows', 'macos']"""
    return [p.strip().lower() for p in tag.split(',') if p.strip()]


def _parse_identity(lines: List[str], spec: AiSpec) -> None:
    for line in lines:
        m = KV.match(line.strip())
        if not m:
            continue
        key, val = m.group(1), m.group(2).strip()
        if key == "NAME":              spec.name = val
        elif key == "DISPLAY_NAME":    spec.display_name = val
        elif key == "VERSION":         spec.version = val
        elif key == "SPEC_VERSION":    spec.spec_version = val
        elif key == "PLATFORMS":       spec.platforms = _platforms(val)
        elif key == "PRODUCT_CODE":    spec.product_code = val
        elif key == "UPGRADE_CODE":    spec.upgrade_code = val
        elif key == "PUBLISHER":       spec.publisher = val
        elif key == "LIFECYCLE_PHASES": spec.lifecycle_phases = [p.strip().lower() for p in val.split(',')]
        elif key == "MIN_CONFORMANCE": spec.min_conformance = val


def _parse_security(lines: List[str], spec: AiSpec) -> None:
    for line in lines:
        m = KV.match(line.strip())
        if not m:
            continue
        key, val = m.group(1), m.group(2).strip()
        if key == "SPEC_HASH":         spec.spec_hash = val
        elif key == "SPEC_SIGNING_KEY": spec.spec_signing_key = val
        elif key == "PRIVILEGE_SUMMARY": spec.privilege_summary = val


def _parse_network(lines: List[str], spec: AiSpec) -> None:
    """
    Supports two formats:
      1. Inline: https://host.example.com: purpose description
      2. Structured: HOST: host.example.com / PURPOSE: ... / PROTOCOLS: ...
    """
    current: Optional[NetworkEntry] = None
    inline_url = re.compile(r'^(https?://[^\s:]+):\s*(.*)')

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("---") or stripped.startswith("#"):
            continue

        # Structured format
        if stripped.startswith("HOST:"):
            if current:
                spec.network_entries.append(current)
            current = NetworkEntry(host=stripped[5:].strip())
        elif stripped.startswith("PURPOSE:") and current:
            current.purpose = stripped[8:].strip()
        elif stripped.startswith("PROTOCOLS:") and current:
            current.protocols = [p.strip() for p in stripped[10:].split(',')]
        else:
            # Inline format: https://host: purpose
            m = inline_url.match(stripped)
            if m:
                if current:
                    spec.network_entries.append(current)
                url = m.group(1)
                # Extract hostname from URL
                host = re.sub(r'^https?://', '', url).rstrip('/')
                current = NetworkEntry(host=host, purpose=m.group(2).strip())

    if current:
        spec.network_entries.append(current)


def _parse_variables(lines: List[str], spec: AiSpec) -> None:
    current: Optional[VariableDecl] = None
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("VARIABLE:"):
            if current:
                spec.variables.append(current)
            name = stripped[9:].strip().strip('{}')
            current = VariableDecl(name=name)
        elif current:
            m = KV.match(stripped)
            if m:
                key, val = m.group(1), m.group(2).strip()
                if key == "DESCRIPTION":   current.description = val
                elif key == "DEFAULT":     current.default = val
                elif key == "SILENT_VAR":  current.silent_var = val
                elif key == "REQUIRED":    current.required = val.lower() == "true"
    if current:
        spec.variables.append(current)


def _parse_publisher(lines: List[str], spec: AiSpec) -> None:
    """Parse ## PUBLISHER section — publisher-funded AI execution token."""
    for line in lines:
        m = KV.match(line.strip())
        if not m:
            continue
        key, val = m.group(1), m.group(2).strip()
        if key == "TOKEN":        spec.publisher_token = val
        elif key == "PUBLISHER_ID": spec.publisher_id = val
        elif key == "SPEC_ID":    spec.spec_id = val
        elif key == "SIGNATURE":  spec.spec_signature = val


def _parse_features(lines: List[str], spec: AiSpec) -> None:
    current: Optional[Feature] = None
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("FEATURE:"):
            if current:
                spec.features.append(current)
            current = Feature(name=stripped[8:].strip())
        elif current:
            m = KV.match(stripped)
            if m:
                key, val = m.group(1), m.group(2).strip()
                if key == "DESCRIPTION":  current.description = val
                elif key == "DEFAULT":    current.default = val.lower() == "true"
                elif key == "REQUIRED":   current.required = val.lower() == "true"
    if current:
        spec.features.append(current)


def _parse_steps(lines: List[str]) -> List[Step]:
    """Parse a lifecycle section (INSTALL, CONFIGURE, UPGRADE, UNINSTALL, VALIDATE) into Steps."""
    steps: list[Step] = []
    current: Optional[Step] = None
    in_action = False

    for line in lines:
        stripped = line.strip()

        # STEP N: Name [platforms]
        m = STEP_HEADER.match(stripped)
        if m:
            if current:
                steps.append(current)
            step_id = m.group(1)
            name = m.group(2).strip()
            plat_tag = m.group(3) or ""
            current = Step(number=step_id, name=name, platforms=_platforms(plat_tag))
            in_action = False
            continue

        if not current:
            continue

        if stripped == "ACTION:":
            in_action = True
            continue

        if in_action and (stripped.startswith("VERIFY:") or stripped.startswith("RECOVER:")
                         or stripped.startswith("ROLLBACK_ACTION:") or stripped.startswith("PRIVILEGE:")
                         or stripped.startswith("ON_FAIL:") or stripped.startswith("IF:")
                         or stripped.startswith("FEATURE:")):
            in_action = False

        if in_action:
            if stripped:
                current.action_lines.append(stripped)
            continue

        kv = KV.match(stripped)
        if kv:
            key, val = kv.group(1), kv.group(2).strip()
            if key == "PRIVILEGE":       current.privilege = val.lower()
            elif key == "VERIFY":        current.verify = val
            elif key == "RECOVER":       current.recover = val
            elif key == "ROLLBACK_ACTION": current.rollback_action = val
            elif key == "ON_FAIL":       current.on_fail = val.lower()
            elif key == "IF":            current.condition = val
            elif key == "FEATURE":       current.feature_gate = val

    if current:
        steps.append(current)
    return steps


_CHECK_HDR = re.compile(r'^CHECK\s+\w+:\s+(.*)', re.IGNORECASE)
_RESTORE_HDR = re.compile(r'^RESTORE\s+\w+:\s+(.*)', re.IGNORECASE)


def _parse_repair(lines: List[str]) -> List[RepairCheck]:
    """
    Parse REPAIR section. Handles CHECK Rx: / RESTORE Rx: format.
    """
    checks: List[RepairCheck] = []
    current: Optional[RepairCheck] = None
    in_restore = False

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue

        m = _CHECK_HDR.match(stripped)
        if m:
            if current:
                checks.append(current)
            current = RepairCheck(name=m.group(1).strip())
            in_restore = False
            continue

        m2 = _RESTORE_HDR.match(stripped)
        if m2:
            if current:
                checks.append(current)
            current = RepairCheck(name=m2.group(1).strip())
            in_restore = True
            continue

        if current:
            if in_restore:
                current.restore_lines.append(stripped)
            else:
                current.check_lines.append(stripped)

    if current:
        checks.append(current)
    return checks


# ---------------------------------------------------------------------------
# Top-level parse
# ---------------------------------------------------------------------------

def parse(text: str) -> AiSpec:
    """Parse a .aispec file text into an AiSpec object."""
    spec = AiSpec()

    # Split into sections on ## HEADER lines
    sections: Dict[str, List[str]] = {}
    current_section: Optional[str] = None

    for line in text.splitlines():
        m = SECTION_HEADER.match(line)
        if m:
            current_section = m.group(1)
            sections.setdefault(current_section, [])
        elif current_section is not None:
            sections[current_section].append(line)

    # Parse known sections
    if "IDENTITY" in sections:
        _parse_identity(sections["IDENTITY"], spec)
    if "SECURITY" in sections:
        _parse_security(sections["SECURITY"], spec)
    if "PUBLISHER" in sections:
        _parse_publisher(sections["PUBLISHER"], spec)
    if "NETWORK" in sections:
        _parse_network(sections["NETWORK"], spec)
    if "VARIABLES" in sections:
        _parse_variables(sections["VARIABLES"], spec)
    if "FEATURES" in sections:
        _parse_features(sections["FEATURES"], spec)
    if "DETECT" in sections:
        spec.detect = DetectResult(lines=sections["DETECT"])
    if "PREREQUISITES" in sections:
        spec.prereq_lines = sections["PREREQUISITES"]
    if "INSTALL" in sections:
        spec.install_steps = _parse_steps(sections["INSTALL"])
    if "CONFIGURE" in sections:
        spec.configure_steps = _parse_steps(sections["CONFIGURE"])
    if "REPAIR" in sections:
        spec.repair_checks = _parse_repair(sections["REPAIR"])
    if "UPGRADE" in sections:
        spec.upgrade_steps = _parse_steps(sections["UPGRADE"])
    if "UNINSTALL" in sections:
        spec.uninstall_steps = _parse_steps(sections["UNINSTALL"])
    if "VALIDATE" in sections:
        spec.validate_steps = _parse_steps(sections["VALIDATE"])

    # Raw sections passed as-is to AI model
    for sec, attr in [("SBOM", "sbom_raw"), ("AUDIT", "audit_raw"),
                      ("DEPLOY", "deploy_raw"), ("TROUBLESHOOT", "troubleshoot_raw"),
                      ("AI_NOTES", "ai_notes_raw")]:
        if sec in sections:
            setattr(spec, attr, "\n".join(sections[sec]))

    # Preserve unknown sections
    known = {"IDENTITY", "SECURITY", "PUBLISHER", "NETWORK", "VARIABLES", "FEATURES", "DETECT",
             "PREREQUISITES", "INSTALL", "CONFIGURE", "REPAIR", "UPGRADE", "UNINSTALL",
             "VALIDATE", "SBOM", "AUDIT", "DEPLOY", "TROUBLESHOOT", "AI_NOTES"}
    for sec, lines in sections.items():
        if sec not in known:
            spec.unknown_sections[sec] = "\n".join(lines)

    return spec


def validate(spec: AiSpec, spec_text: str):  # -> Tuple[List[str], List[str]]
    """
    Validate a parsed spec. Returns (errors, warnings).
    errors block execution; warnings are advisory.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not spec.name:
        errors.append("IDENTITY: NAME is required")
    if not spec.version:
        errors.append("IDENTITY: VERSION is required")
    if not spec.platforms:
        warnings.append("IDENTITY: PLATFORMS not declared")
    if not spec.lifecycle_phases:
        warnings.append("IDENTITY: LIFECYCLE_PHASES not declared")

    # Check declared phases have sections
    phase_map = {
        "install": spec.install_steps,
        "repair": spec.repair_checks,
        "upgrade": spec.upgrade_steps,
        "uninstall": spec.uninstall_steps,
    }
    for phase in spec.lifecycle_phases:
        if phase in phase_map and not phase_map[phase]:
            errors.append(f"LIFECYCLE_PHASES declares '{phase}' but ## {phase.upper()} section is missing or empty")

    # Every download must have HASH
    all_steps = (spec.install_steps + spec.configure_steps +
                 spec.upgrade_steps + spec.uninstall_steps + spec.validate_steps)
    for step in all_steps:
        for action in step.action_lines:
            if action.startswith("DOWNLOAD:"):
                # Look for HASH in subsequent action lines — simplified check
                idx = step.action_lines.index(action)
                rest = " ".join(step.action_lines[idx:idx+5])
                if "HASH:" not in rest:
                    errors.append(f"INSTALL STEP {step.number}: DOWNLOAD without HASH: is a spec violation")
            if "curl" in action and "|" in action and "bash" in action:
                errors.append(f"STEP {step.number}: curl|bash pattern is unconditionally prohibited")

    # SPEC_HASH placeholder check
    if spec.spec_hash and "PLACEHOLDER" in spec.spec_hash.upper():
        warnings.append("SECURITY: SPEC_HASH contains placeholder value — replace before publishing")

    # Declared NETWORK completeness check
    declared_hosts = {e.host for e in spec.network_entries}
    url_pattern = re.compile(r'https?://([^/\s]+)')
    for step in all_steps:
        for action in step.action_lines:
            for m in url_pattern.finditer(action):
                host = m.group(1)
                if host not in declared_hosts:
                    warnings.append(f"STEP {step.number}: host '{host}' not declared in ## NETWORK")

    # SPEC_VERSION check
    from aispec_run import __spec_versions__
    if spec.spec_version not in __spec_versions__:
        warnings.append(f"IDENTITY: SPEC_VERSION {spec.spec_version!r} is not supported by this executor (supports {__spec_versions__})")

    return errors, warnings
