"""
CLI argument parser for aispec-run.
Implements the interface defined in AISPEC_CLI.md exactly.
"""

from __future__ import annotations

import argparse
import sys

from aispec_run import __version__, __spec_versions__, __conformance__


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="aispec-run",
        description="AISpec reference executor — AI-powered cross-platform software installer",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Exit codes:
  0   SUCCESS                 Phase completed successfully
  1   FAILURE                 Phase failed
  2   MISSING_VAR             Required variable not resolved in silent mode
  3   ALREADY_INSTALLED       DETECT found INSTALLED_CURRENT; nothing done
  4   SPEC_INTEGRITY_FAIL     SPEC_HASH or signature verification failed
  5   DOWNLOAD_INTEGRITY_FAIL File hash or signature mismatch
  6   PRIVILEGE_DENIED        Required privilege level could not be obtained
  7   PREREQUISITE_FAIL       Required prerequisite could not be satisfied
  8   TRANSACTION_ROLLBACK    Install began but rolled back cleanly
  9   VALIDATION_FAIL         Post-install VALIDATE check failed with ABORT
  10  OFFLINE_BUNDLE_REQUIRED Step needs offline bundle; none present
  11  REPAIR_COMPLETE         Repair phase completed successfully
  12  UPGRADE_COMPLETE        Upgrade phase completed successfully
  13  UNINSTALL_COMPLETE      Uninstall phase completed successfully
  14  DOWNGRADE_BLOCKED       INSTALLED_NEWER detected; --allow-downgrade not set
  15  PHASE_NOT_SUPPORTED     Requested phase not in LIFECYCLE_PHASES
  64  USAGE_ERROR             Invalid arguments
  65  SPEC_PARSE_ERROR        Spec file could not be parsed
  66  SPEC_NOT_FOUND          Spec file not found
""",
    )

    # Positional
    p.add_argument(
        "spec_file",
        nargs="?",
        metavar="<spec-file>",
        help="Path or URL to a .aispec file",
    )

    # Execution control
    exec_group = p.add_argument_group("execution control")
    exec_group.add_argument(
        "--phase",
        choices=["install", "repair", "upgrade", "uninstall"],
        metavar="<phase>",
        help="Execute a specific lifecycle phase (default: auto-detect via DETECT)",
    )
    exec_group.add_argument(
        "--silent",
        action="store_true",
        help="Unattended mode — no interactive prompts",
    )
    exec_group.add_argument(
        "--vars",
        metavar="<file>",
        help="Path to .aispec.vars file for silent-mode variable pre-population",
    )
    exec_group.add_argument(
        "--set",
        action="append",
        metavar="NAME=VALUE",
        dest="set_vars",
        help="Set a variable value (may be repeated)",
    )
    exec_group.add_argument(
        "--secret",
        action="append",
        metavar="<name>",
        dest="secrets",
        help="Prompt for a secret variable by name (may be repeated)",
    )
    exec_group.add_argument(
        "--features",
        metavar="<list>",
        help="Comma-separated list of feature names to install",
    )
    exec_group.add_argument(
        "--allow-downgrade",
        action="store_true",
        help="Permit installation when DETECT returns INSTALLED_NEWER",
    )
    exec_group.add_argument(
        "--yes",
        action="store_true",
        help="Auto-confirm all interactive prompts",
    )
    exec_group.add_argument(
        "--force-quit",
        action="store_true",
        help="Terminate running processes identified by PROCESS_CHECK instead of prompting",
    )

    # Verify / dry run
    check_group = p.add_argument_group("verification and dry run")
    check_group.add_argument(
        "--validate",
        action="store_true",
        help="Validate spec format without executing",
    )
    check_group.add_argument(
        "--explain",
        action="store_true",
        help="Print plain-language pre-execution summary without running",
    )
    check_group.add_argument(
        "--dry-run",
        action="store_true",
        help="Execute pre-execution logic but do not modify system state",
    )
    check_group.add_argument(
        "--list-phases",
        action="store_true",
        help="List lifecycle phases declared in spec",
    )

    # Security
    sec_group = p.add_argument_group("security")
    sec_group.add_argument(
        "--spec-hash",
        metavar="sha256:<hex>",
        help="Expected SHA-256 hash of spec file (out-of-band verification)",
    )
    sec_group.add_argument(
        "--sig",
        metavar="<file>",
        help="Path to detached signature file",
    )
    sec_group.add_argument(
        "--trust-key",
        action="append",
        metavar="<fingerprint>",
        dest="trust_keys",
        help="Add a trusted signing key fingerprint (may be repeated)",
    )
    sec_group.add_argument(
        "--no-verify-spec",
        action="store_true",
        help="Skip spec integrity verification (development only — never production)",
    )
    sec_group.add_argument(
        "--no-network",
        action="store_true",
        help="Block all network access — requires offline bundle",
    )
    sec_group.add_argument(
        "--offline-bundle",
        metavar="<path>",
        help="Path to offline bundle archive",
    )

    # Audit and logging
    audit_group = p.add_argument_group("audit and logging")
    audit_group.add_argument(
        "--audit-dir",
        metavar="<path>",
        help="Directory for audit log files",
    )
    audit_group.add_argument(
        "--no-audit",
        action="store_true",
        help="Disable audit logging (development only)",
    )
    audit_group.add_argument(
        "--siem",
        metavar="<url>",
        help="SIEM webhook URL for audit events",
    )
    audit_group.add_argument(
        "--manifest-dir",
        metavar="<path>",
        help="Directory for manifest files",
    )
    audit_group.add_argument(
        "--sbom-dir",
        metavar="<path>",
        help="Directory for SBOM output files",
    )

    # Manifest operations
    manifest_group = p.add_argument_group("manifest operations")
    manifest_group.add_argument(
        "--manifest",
        metavar="<file>",
        help="Path to .aispec.manifest file (for manifest-driven uninstall)",
    )
    manifest_group.add_argument(
        "--show-manifest",
        metavar="<file>",
        help="Print manifest contents and exit",
    )

    # Output
    out_group = p.add_argument_group("output")
    out_group.add_argument(
        "--output-format",
        choices=["human", "json", "jsonl"],
        default=None,
        metavar="<format>",
        help="Output format: human (default), json, jsonl",
    )
    out_group.add_argument(
        "--verbose",
        action="store_true",
        help="Show full command output for each step",
    )
    out_group.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress all output except errors and final result",
    )
    out_group.add_argument(
        "--color",
        choices=["auto", "always", "never"],
        default="auto",
        help="ANSI color control (default: auto)",
    )

    # Version/help
    p.add_argument(
        "--version",
        action="version",
        version=(
            f"aispec-run {__version__}\n"
            f"AISpec spec versions: {__spec_versions__[0]} - {__spec_versions__[-1]}\n"
            f"Conformance level: {__conformance__}\n"
        ),
    )
    p.add_argument(
        "--help-spec",
        action="store_true",
        help="Print .aispec format reference guide",
    )

    return p


def print_spec_reference() -> None:
    print("""
AISpec Format Reference
=======================

A .aispec file is a Markdown document with reserved ## SECTION headers.

Sections (in order):
  ## IDENTITY      — name, version, platforms, product/upgrade codes
  ## SECURITY      — spec hash, signing key, privilege summary
  ## NETWORK       — every external host declared upfront
  ## VARIABLES     — user-collected values, defaults, silent overrides
  ## DETECT        — installed? current? older? damaged?
  ## PREREQUISITES — dependencies
  ## FEATURES      — optional components
  ## INSTALL       — ordered steps with VERIFY/RECOVER/ROLLBACK_ACTION
  ## CONFIGURE     — post-install configuration
  ## REPAIR        — CHECK/RESTORE blocks
  ## UPGRADE       — version migration steps
  ## UNINSTALL     — full removal
  ## VALIDATE      — post-install compliance checks
  ## SBOM          — SPDX-2.3 software bill of materials
  ## AUDIT         — hash-chained log config, SIEM webhook
  ## DEPLOY        — Intune/Jamf/SCCM/Ansible integration
  ## TROUBLESHOOT  — common failure scenarios
  ## AI_NOTES      — behavioral guidance for executor AI

Step format:
  STEP N: Step name [optional-platform-tag]
    PRIVILEGE: user|admin|root
    ACTION:
      DOWNLOAD: https://...
      DEST: {{TEMPDIR}}/file.ext
      HASH: sha256:<hex>
      RUN [windows]: msiexec.exe /i file.msi /quiet
      RUN [macos]:   installer -pkg file.pkg -target /
    VERIFY: condition description
    RECOVER: what to do if verify fails
    ROLLBACK_ACTION: command to undo this step

Variable syntax:
  {{VAR_NAME}}        — replaced with collected/default value
  {{SECRET:name}}     — secret value, never written to logs
  {{PLATFORM}}        — current platform (windows/macos/linux)
  {{ARCH}}            — cpu architecture (x86_64/arm64)
  {{TEMPDIR}}         — platform temp directory
  {{HOMEDIR}}         — current user home directory

For full specification: https://github.com/aispec/aispec/blob/main/AISPEC_STANDARD.md
""")
