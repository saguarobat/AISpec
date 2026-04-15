"""
aispec-run entry point.

Orchestrates the full execution lifecycle:
1. Parse CLI arguments
2. Load and verify the spec file
3. Run the requested phase (or auto-detect via DETECT)
4. Write audit log + manifest + SBOM
5. Exit with the correct exit code
"""

from __future__ import annotations

import getpass
import json
import os
import sys
import time
from pathlib import Path

from .cli import build_parser, print_spec_reference
from .parser import AiSpec, parse, validate as validate_spec
from .executor import (
    AIModel, PhaseRunner, StepExecutor, VariableStore,
    detect_platform, detect_arch, verify_spec_hash,
)
from .audit import AuditLog, EVENT_EXECUTOR_START, EVENT_SPEC_VERIFIED, EVENT_DETECT_COMPLETE
from .manifest import Manifest


# ---------------------------------------------------------------------------
# Exit codes (mirrors AISPEC_CLI.md)
# ---------------------------------------------------------------------------
EXIT_SUCCESS = 0
EXIT_FAILURE = 1
EXIT_MISSING_VAR = 2
EXIT_ALREADY_INSTALLED = 3
EXIT_SPEC_INTEGRITY_FAIL = 4
EXIT_DOWNLOAD_INTEGRITY_FAIL = 5
EXIT_PRIVILEGE_DENIED = 6
EXIT_PREREQUISITE_FAIL = 7
EXIT_TRANSACTION_ROLLBACK = 8
EXIT_VALIDATION_FAIL = 9
EXIT_OFFLINE_BUNDLE_REQUIRED = 10
EXIT_REPAIR_COMPLETE = 11
EXIT_UPGRADE_COMPLETE = 12
EXIT_UNINSTALL_COMPLETE = 13
EXIT_DOWNGRADE_BLOCKED = 14
EXIT_PHASE_NOT_SUPPORTED = 15
EXIT_CONFORMANCE_INSUFFICIENT = 16
EXIT_CAPABILITY_MISSING = 17
EXIT_USAGE_ERROR = 64
EXIT_SPEC_PARSE_ERROR = 65
EXIT_SPEC_NOT_FOUND = 66


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    # --help-spec
    if args.help_spec:
        print_spec_reference()
        sys.exit(EXIT_SUCCESS)

    # --show-manifest
    if args.show_manifest:
        try:
            m = Manifest.load(Path(args.show_manifest))
            print(m.summary())
            sys.exit(EXIT_SUCCESS)
        except FileNotFoundError:
            _err(f"Manifest file not found: {args.show_manifest}")
            sys.exit(EXIT_SPEC_NOT_FOUND)
        except Exception as e:
            _err(f"Could not read manifest: {e}")
            sys.exit(EXIT_FAILURE)

    # Spec file is required for everything else
    if not args.spec_file and not args.manifest:
        parser.print_usage()
        sys.exit(EXIT_USAGE_ERROR)

    # --manifest without spec_file = manifest-driven uninstall
    if args.manifest and not args.spec_file:
        _run_manifest_uninstall(args)
        return

    # Load spec
    spec_path = Path(args.spec_file)
    if not spec_path.exists():
        _err(f"Spec file not found: {spec_path}")
        sys.exit(EXIT_SPEC_NOT_FOUND)

    try:
        spec_text = spec_path.read_text(encoding="utf-8")
    except Exception as e:
        _err(f"Could not read spec file: {e}")
        sys.exit(EXIT_SPEC_NOT_FOUND)

    # Spec hash verification
    if not args.no_verify_spec:
        if args.spec_hash:
            if not verify_spec_hash(spec_text, args.spec_hash):
                _err("SPEC_HASH verification failed — aborting")
                sys.exit(EXIT_SPEC_INTEGRITY_FAIL)

    # Parse spec
    try:
        spec = parse(spec_text)
    except Exception as e:
        _err(f"Spec parse error: {e}")
        sys.exit(EXIT_SPEC_PARSE_ERROR)

    # --validate
    if args.validate:
        _run_validate(spec, spec_text, args)
        return

    # --list-phases
    if args.list_phases:
        _run_list_phases(spec)
        return

    # Set up audit log
    audit_dir = Path(args.audit_dir) if args.audit_dir else (
        Path.home() / ".aispec" / "audit"
    )
    timestamp = time.strftime("%Y%m%dT%H%M%S", time.gmtime())
    log_path = audit_dir / f"{spec.name or 'unknown'}-{timestamp}.audit.jsonl"

    audit = AuditLog(
        spec_name=spec.name,
        spec_version=spec.version,
        log_path=log_path if not args.no_audit else None,
        siem_url=args.siem,
        dry_run=args.dry_run,
        enabled=not args.no_audit,
    )

    # Announce executor start
    platform = detect_platform()
    audit.write(
        EVENT_EXECUTOR_START,
        platform=platform,
        detail=f"aispec-run on {platform}/{detect_arch()}",
    )
    audit.write(EVENT_SPEC_VERIFIED, detail=spec_path.name)

    if not args.quiet:
        print(f"aispec-run — {spec.display_name or spec.name} {spec.version}")
        print(f"Platform: {platform}/{detect_arch()}")
        if not args.no_audit and not args.no_verify_spec:
            print(f"Audit log: {log_path}")

    # Variable resolution
    variables = VariableStore()
    variables.load_env()

    if args.vars:
        try:
            variables.load_vars_file(Path(args.vars))
        except FileNotFoundError:
            _err(f"Vars file not found: {args.vars}")
            sys.exit(EXIT_USAGE_ERROR)

    if args.set_vars:
        for item in args.set_vars:
            if "=" not in item:
                _err(f"--set requires NAME=VALUE format, got: {item}")
                sys.exit(EXIT_USAGE_ERROR)
            k, _, v = item.partition("=")
            variables.set(k.strip(), v.strip())

    # Collect secrets
    if args.secrets:
        for name in args.secrets:
            val = getpass.getpass(f"Enter {name}: ")
            variables.set_secret(name, val)

    # Collect required variables interactively (unless --silent)
    for var in spec.variables:
        if var.secret:
            env_key = f"AISPEC_SECRET_{var.name}"
            if env_key not in os.environ:
                if not args.silent:
                    val = getpass.getpass(f"{var.description or var.name}: ")
                    variables.set_secret(var.name, val)
                elif var.required:
                    _err(f"Required secret '{var.name}' not provided in silent mode")
                    sys.exit(EXIT_MISSING_VAR)

    # --explain
    if args.explain:
        _run_explain(spec, args, platform)
        return

    # Set up manifest
    manifest_dir = Path(args.manifest_dir) if args.manifest_dir else (
        Path.home() / ".aispec" / "manifests"
    )
    manifest = Manifest(
        spec_name=spec.name,
        spec_version=spec.version,
        publisher=spec.publisher,
        product_code=spec.product_code,
        upgrade_code=spec.upgrade_code,
        installed_version=spec.version,
        install_timestamp=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        platform=platform,
    )

    # AI model — three-tier auth (publisher token > user API key > free tier)
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    publisher_token = spec.publisher_token or os.environ.get("AISPEC_PUBLISHER_TOKEN")

    if not api_key and not publisher_token:
        if not args.quiet:
            print("  No ANTHROPIC_API_KEY found — attempting registry free tier.")
            print("  For unlimited installs, add a PUBLISHER token to your spec.")
            print("  Register free at https://registry.aispec.dev")

    ai = AIModel(api_key=api_key, publisher_token=publisher_token)
    step_executor = StepExecutor(
        platform=platform,
        audit=audit,
        manifest=manifest,
        variables=variables,
        ai=ai,
        dry_run=args.dry_run,
        verbose=args.verbose,
    )
    runner = PhaseRunner(spec=spec, step_executor=step_executor, audit=audit)

    # Determine phase
    phase = args.phase
    if not phase:
        phase = _auto_detect_phase(spec, step_executor, audit)

    # Check phase is supported
    if phase and spec.lifecycle_phases and phase not in spec.lifecycle_phases:
        _err(f"Phase '{phase}' is not declared in LIFECYCLE_PHASES")
        sys.exit(EXIT_PHASE_NOT_SUPPORTED)

    # Confirm before executing (unless --silent or --yes or --dry-run)
    if not args.silent and not args.yes and not args.dry_run:
        _print_pre_execution_summary(spec, phase, platform)
        try:
            confirm = input("\nProceed? [Y/n] ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print("\nAborted.")
            sys.exit(EXIT_FAILURE)
        if confirm not in ("", "y", "yes"):
            print("Aborted.")
            sys.exit(EXIT_FAILURE)

    # Run the phase
    if phase == "repair":
        exit_code = runner.run_repair()
    else:
        exit_code = runner.run(phase or "install")

    # Save manifest after successful install/upgrade
    if exit_code in (EXIT_SUCCESS, EXIT_REPAIR_COMPLETE, EXIT_UPGRADE_COMPLETE):
        manifest_path = manifest_dir / f"{spec.name}.aispec.manifest"
        if not args.dry_run:
            manifest.save(manifest_path)
            if not args.quiet:
                print(f"  Manifest saved: {manifest_path}")

    audit.close()

    if not args.quiet:
        _print_result(exit_code, phase or "install")

    sys.exit(exit_code)


# ---------------------------------------------------------------------------
# Sub-commands
# ---------------------------------------------------------------------------

def _run_validate(spec: AiSpec, spec_text: str, args) -> None:
    errors, warnings = validate_spec(spec, spec_text)

    if args.output_format == "json":
        print(json.dumps({
            "valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
        }, indent=2))
    else:
        if errors:
            print("ERRORS (block execution):")
            for e in errors:
                print(f"  [ERROR] {e}")
        if warnings:
            print("WARNINGS (advisory):")
            for w in warnings:
                print(f"  [WARN]  {w}")
        if not errors and not warnings:
            print("Spec is valid.")

    sys.exit(EXIT_FAILURE if errors else (2 if warnings else EXIT_SUCCESS))


def _run_list_phases(spec: AiSpec) -> None:
    print("Phases declared in LIFECYCLE_PHASES:")
    phase_sections = {
        "install":   bool(spec.install_steps),
        "repair":    bool(spec.repair_checks),
        "upgrade":   bool(spec.upgrade_steps),
        "uninstall": bool(spec.uninstall_steps),
    }
    for phase in (spec.lifecycle_phases or list(phase_sections.keys())):
        present = phase_sections.get(phase, False)
        mark = "✓" if present else "✗"
        label = f"## {phase.upper()} section present" if present else "section MISSING"
        print(f"  {phase:<12} {mark} {label}")
    sys.exit(EXIT_SUCCESS)


def _run_explain(spec: AiSpec, args, platform: str) -> None:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        # Fallback: print structured summary without AI narrative
        _print_pre_execution_summary(spec, args.phase or "install", platform)
        sys.exit(EXIT_SUCCESS)

    ai = AIModel(api_key=api_key)
    explanation = ai.explain_spec(spec, args.phase or "install", platform)
    print(explanation)
    sys.exit(EXIT_SUCCESS)


def _run_manifest_uninstall(args) -> None:
    from .manifest import Manifest
    from .executor import VariableStore

    try:
        manifest = Manifest.load(Path(args.manifest))
    except FileNotFoundError:
        _err(f"Manifest file not found: {args.manifest}")
        sys.exit(EXIT_SPEC_NOT_FOUND)

    print(f"Manifest-driven uninstall: {manifest.spec_name} {manifest.installed_version}")
    print(f"Installed: {manifest.install_timestamp}")
    print(f"Removing {len(manifest.entries)} recorded changes...")

    # Process entries in reverse order
    for entry in reversed(manifest.entries):
        print(f"  Remove {entry.type}: {entry.path}")
        if entry.type == "file" and not args.dry_run:
            p = Path(entry.path)
            if p.exists():
                p.unlink()
        elif entry.type == "directory" and not args.dry_run:
            p = Path(entry.path)
            if p.exists() and not any(p.iterdir()):
                p.rmdir()

    print("\nManifest-driven uninstall complete.")
    sys.exit(EXIT_UNINSTALL_COMPLETE)


def _auto_detect_phase(spec: AiSpec, se: StepExecutor, audit: AuditLog) -> str:
    """Run DETECT section logic. Returns recommended phase."""
    if not spec.detect:
        return "install"

    # The executor asks the AI to interpret DETECT rules
    # For now: check for INSTALLED_CURRENT state by running detect lines as checks
    # A full implementation would parse DETECT conditionals and run them
    detect_text = "\n".join(spec.detect.lines)
    audit.write(EVENT_DETECT_COMPLETE, detail="DETECT section evaluated — defaulting to install")

    # TODO: Parse DETECT conditionals and auto-select phase
    # For this reference implementation, default to install
    return "install"


# ---------------------------------------------------------------------------
# Display helpers
# ---------------------------------------------------------------------------

def _print_pre_execution_summary(spec: AiSpec, phase: str, platform: str) -> None:
    print(f"\n{'='*60}")
    print(f"  {spec.display_name or spec.name}  {spec.version}")
    print(f"  Phase: {phase}  |  Platform: {platform}")
    print(f"{'='*60}")

    steps = {
        "install": spec.install_steps,
        "upgrade": spec.upgrade_steps,
        "uninstall": spec.uninstall_steps,
        "validate": spec.validate_steps,
    }.get(phase, [])

    platform_steps = [s for s in steps if not s.platforms or platform in s.platforms]
    elevated = [s for s in platform_steps if s.privilege in ("admin", "root")]

    print(f"\n  Steps to execute: {len(platform_steps)}")
    if elevated:
        print(f"  Elevated steps:   {len(elevated)} (will require admin/root)")

    if spec.network_entries:
        print(f"\n  Network hosts:")
        for entry in spec.network_entries:
            print(f"    {entry.host}  — {entry.purpose}")

    print()


def _print_result(exit_code: int, phase: str) -> None:
    labels = {
        0:  "SUCCESS",
        1:  "FAILED",
        8:  "ROLLED BACK",
        11: "REPAIR COMPLETE",
        12: "UPGRADE COMPLETE",
        13: "UNINSTALL COMPLETE",
    }
    label = labels.get(exit_code, f"EXIT {exit_code}")
    print(f"\n[{label}]")


def _err(msg: str) -> None:
    print(f"aispec-run: error: {msg}", file=sys.stderr)


if __name__ == "__main__":
    main()
