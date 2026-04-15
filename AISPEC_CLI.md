# aispec-run — AISpec Reference CLI Executor

**Version**: 0.1 · **Date**: 2026-04-14 · **License**: Public Domain / CC0

This document specifies the command-line interface for a conformant AISpec executor. Any tool claiming AISpec conformance MUST implement this interface exactly as described.

The reference implementation is named `aispec-run`. On Windows, `ai.exe` is the equivalent. Both MUST behave identically for all arguments defined here.

---

## SYNOPSIS

```
aispec-run <spec-file> [options]
aispec-run --validate <spec-file>
aispec-run --explain <spec-file>
aispec-run --list-phases <spec-file>
aispec-run --manifest <manifest-file> --phase uninstall
```

---

## POSITIONAL ARGUMENTS

### `<spec-file>`

Path to a `.aispec` file, or a URL to a remote `.aispec` file.

```bash
aispec-run myapp.aispec
aispec-run /etc/aispec/myapp.aispec
aispec-run https://get.example.com/myapp.aispec
```

When a URL is provided:
1. Download the spec to a secure temp location
2. If `--spec-hash` is provided, verify before reading
3. Proceed as if the file were local
4. Delete the temp file on exit

---

## OPTIONS

### Execution Control

#### `--phase <phase>`
Execute a specific lifecycle phase instead of the default (DETECT → auto).

```bash
aispec-run myapp.aispec --phase install
aispec-run myapp.aispec --phase repair
aispec-run myapp.aispec --phase upgrade
aispec-run myapp.aispec --phase uninstall
```

Valid values: `install`, `repair`, `upgrade`, `uninstall`

If `--phase` is omitted, the executor runs DETECT and selects the appropriate phase automatically:
- `NOT_INSTALLED` → `install`
- `INSTALLED_CURRENT` → exit 3 (already installed)
- `INSTALLED_OLDER` → `upgrade`
- `INSTALLED_NEWER` → exit 14 (downgrade blocked) unless `--allow-downgrade`
- `INSTALLED_DAMAGED` → `repair`

If the requested phase is not declared in `LIFECYCLE_PHASES`, the executor MUST refuse and exit 1.

---

#### `--silent`
Run in unattended/silent mode. No interactive prompts. All variables must be resolved via `--vars`, environment, or `SILENT_VAR` declarations.

```bash
aispec-run myapp.aispec --silent --vars myapp.vars
```

In silent mode:
- `PROMPT` steps are skipped (user data is preserved unless `SILENT_VAR: REMOVE_USER_DATA=true`)
- `PROCESS_CHECK` with `ON_RUNNING: PROMPT` becomes ABORT unless `--force-quit` is set
- Pre-execution summary is written to audit log as JSON, not displayed
- All output is machine-readable JSON (see `--output-format`)

---

#### `--vars <file>`
Path to a `.aispec.vars` file containing pre-declared variable values for silent mode.

```bash
aispec-run myapp.aispec --silent --vars /etc/aispec/myapp.vars
```

Format of `.aispec.vars`:
```
INSTALL_DIR=C:\Program Files\MyApp
SERVER_URL=https://internal.corp.example.com
DISABLE_AUTOUPDATE=true
```

One `KEY=VALUE` per line. Lines beginning with `#` are comments.

Variable resolution order (highest to lowest priority):
1. `AISPEC_VAR_<NAME>` environment variable
2. `--vars` file
3. `SILENT_VAR:` declaration in spec
4. `DEFAULT:` in VARIABLE block
5. Interactive prompt (unavailable in `--silent` — ABORT if reached)

---

#### `--set <NAME>=<VALUE>`
Set a single variable from the command line. May be repeated.

```bash
aispec-run myapp.aispec --set INSTALL_DIR="D:\Apps\MyApp" --set SERVER_PORT=9090
```

`--set` overrides `--vars` file values. Cannot be used to set `{{SECRET:name}}` variables (use environment variable `AISPEC_SECRET_<NAME>` instead).

---

#### `--secret <NAME>`
Prompt for a secret variable by name, reading from stdin (masked). For use in pipelines or scripts that cannot use interactive prompts.

```bash
aispec-run myapp.aispec --secret db_password
# Prompts: Enter db_password: [masked input]
```

Alternatively, set `AISPEC_SECRET_<NAME>` as an environment variable. The executor reads it, uses it, and immediately unsets it from the process environment.

```bash
AISPEC_SECRET_db_password="hunter2" aispec-run myapp.aispec --silent
```

---

#### `--features <list>`
Comma-separated list of features to install. Overrides interactive feature selection and spec defaults.

```bash
aispec-run myapp.aispec --features "Core,Documentation"
aispec-run myapp.aispec --features "Core,Developer Tools,Server Component"
```

Feature names must match exactly as declared in `## FEATURES`. The executor MUST always include all `REQUIRED: true` features regardless of this argument.

---

#### `--allow-downgrade`
Permit installation when DETECT returns `INSTALLED_NEWER`. Without this flag, the executor exits 14.

```bash
aispec-run myapp-4.0.aispec --allow-downgrade
```

When downgrading, the executor MUST warn the user that downgrading may leave the system in an unsupported state and require explicit confirmation (or `--yes` in non-interactive mode).

---

#### `--yes`
Automatically confirm all interactive prompts (equivalent to always pressing Enter/Yes). Use with caution. Combined with `--silent` for fully unattended non-MDM deployments.

```bash
aispec-run myapp.aispec --yes
```

Does not bypass security confirmations (spec integrity failure, signature mismatch). Those always abort.

---

#### `--force-quit`
Terminate running processes identified by `PROCESS_CHECK` blocks instead of prompting. Implies `--yes` for process termination only.

```bash
aispec-run myapp.aispec --phase uninstall --silent --force-quit
```

---

### Verification and Dry Run

#### `--validate`
Parse and validate the spec file without executing any steps. Reports:
- Spec format errors (missing required sections, malformed blocks)
- Unknown keywords
- Missing `HASH:` on DOWNLOAD blocks
- Referenced `{{VARIABLE}}` values not declared in `## VARIABLES`
- `LIFECYCLE_PHASES` vs declared sections consistency
- `## NETWORK` completeness (any URLs in steps not listed in NETWORK)
- Placeholder hashes (warns if HASH value is `sha256:PLACEHOLDER...`)

Exit codes: 0 = valid, 1 = errors found, 2 = warnings only

```bash
aispec-run --validate myapp.aispec
aispec-run --validate myapp.aispec --output-format json
```

---

#### `--explain`
Print a full plain-language pre-execution summary without running anything. Shows:
- Software being installed and version
- All steps with their declared privilege levels
- All features and which are selected by default
- All external network hosts that will be contacted
- Estimated disk space required
- Whether a reboot may be required
- DETECT result (current installation state)

```bash
aispec-run --explain myapp.aispec
aispec-run --explain myapp.aispec --phase upgrade
```

---

#### `--dry-run`
Execute all DETECT and pre-execution logic, collect variables, select features, but do not execute any step that modifies system state. Log what would have happened.

Steps are marked `[DRY RUN — not executed]` in output. VERIFY blocks are skipped. Audit log is written with `dry_run: true` in every entry.

```bash
aispec-run myapp.aispec --dry-run
aispec-run myapp.aispec --dry-run --silent --vars myapp.vars
```

---

#### `--list-phases`
List the lifecycle phases declared in `LIFECYCLE_PHASES` and whether each is present in the spec.

```bash
aispec-run --list-phases myapp.aispec
```

Output:
```
Phases declared in LIFECYCLE_PHASES:
  install    ✓ ## INSTALL section present
  repair     ✓ ## REPAIR section present
  upgrade    ✓ ## UPGRADE section present
  uninstall  ✓ ## UNINSTALL section present
```

---

### Security

#### `--spec-hash <sha256:hex>`
Provide the expected SHA-256 hash of the spec file out-of-band. The executor verifies the spec file against this value before reading any content. Overrides `SPEC_HASH` declared inside the file (useful when you cannot trust the file's own self-declared hash).

```bash
aispec-run myapp.aispec --spec-hash sha256:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
```

If the hash does not match: ABORT. Exit code 4.

---

#### `--sig <file>`
Path to a detached signature file for the spec. Verified against `SPEC_SIGNING_KEY` in `## SECURITY`.

```bash
aispec-run myapp.aispec --sig myapp.aispec.sig
```

---

#### `--trust-key <fingerprint>`
Add a trusted signing key fingerprint for this execution. May be repeated.

```bash
aispec-run myapp.aispec --trust-key 0xABCDEF1234567890
```

---

#### `--no-verify-spec`
Skip spec integrity verification (SPEC_HASH and signature). MUST display a prominent warning. Intended only for development and testing of unsigned specs. MUST NOT be available in Enterprise conformance builds.

```bash
aispec-run myapp.aispec --no-verify-spec
# WARNING: Spec integrity verification disabled. Never use in production.
```

---

#### `--no-network`
Block all network access. Spec MUST use an offline bundle for all downloads, or execution aborts. Steps requiring network that have no offline fallback fail with exit code 10.

```bash
aispec-run myapp.aispec --no-network --offline-bundle /media/usb/myapp-bundle.zip
```

---

#### `--offline-bundle <path>`
Path to an offline bundle archive. Overrides `BUNDLE_PATH` in `## OFFLINE_BUNDLE`.

```bash
aispec-run myapp.aispec --offline-bundle /Volumes/USB/myapp-4.2.1-bundle.zip
```

---

### Audit and Logging

#### `--audit-dir <path>`
Directory where audit log files are written. Overrides `LOG_DESTINATION` in `## AUDIT`.

```bash
aispec-run myapp.aispec --audit-dir /var/log/aispec
aispec-run myapp.aispec --silent --audit-dir C:\ProgramData\AISpec\Audit
```

The executor creates the directory if it does not exist (with appropriate permissions). Audit files are named `<spec-name>-<timestamp>.audit.jsonl`.

---

#### `--no-audit`
Disable audit log writing. MUST NOT be available in Enterprise conformance builds. Intended only for development.

```bash
aispec-run myapp.aispec --no-audit
# WARNING: Audit logging disabled.
```

---

#### `--siem <url>`
Override `SIEM_WEBHOOK` from `## AUDIT`. Deliver audit entries to this URL.

```bash
aispec-run myapp.aispec --siem https://siem.corp.example.com/ingest
```

---

#### `--manifest-dir <path>`
Directory where the `.aispec.manifest` file is written after successful install. Default: same directory as the spec file, or `~/.aispec/manifests/` if the spec is read-only.

```bash
aispec-run myapp.aispec --manifest-dir /var/lib/aispec/manifests
```

---

#### `--sbom-dir <path>`
Directory where the `.aispec.sbom.json` file is written. Default: same as `--manifest-dir`.

```bash
aispec-run myapp.aispec --sbom-dir /var/lib/aispec/sbom
```

---

### Output

#### `--output-format <format>`
Control output format. Default: `human` in interactive mode, `json` in silent mode.

Values:
- `human` — plain language, colored terminal output
- `json` — machine-readable JSON, one object per event, written to stdout
- `jsonl` — newline-delimited JSON (same schema as audit log)

```bash
aispec-run myapp.aispec --output-format json | jq '.event'
```

JSON output schema (one object per line):
```json
{
  "event": "step_begin|step_complete|step_failed|verify_pass|verify_fail|recover_begin|rollback_begin|install_complete|install_failed",
  "step": "INSTALL.2",
  "step_name": "Run installer silently",
  "privilege": "admin",
  "platform": "windows",
  "timestamp": "2026-04-14T10:32:01.123Z",
  "detail": "Human-readable description",
  "exit_code": 0
}
```

---

#### `--verbose`
Show full command output for each step. Default is to show only the step name and result.

---

#### `--quiet`
Suppress all output except errors and the final result line. Compatible with `--output-format json`.

---

#### `--color <auto|always|never>`
Control ANSI color output. Default: `auto` (enabled when stdout is a TTY).

---

### Manifest Operations

#### `--manifest <file>`
Path to a `.aispec.manifest` file. Used with `--phase uninstall` when the original spec file is unavailable — the executor uses the manifest to determine what to remove.

```bash
aispec-run --manifest ~/.aispec/manifests/myapp.aispec.manifest --phase uninstall
```

When `--manifest` is provided without a spec file, the executor performs a manifest-driven uninstall: removes every recorded file, registry entry, service, shortcut, env var, cert, and firewall rule from the manifest. Does not require the original spec.

---

#### `--show-manifest <file>`
Print the contents of a manifest file in human-readable format.

```bash
aispec-run --show-manifest ~/.aispec/manifests/myapp.aispec.manifest
```

---

### Version and Help

#### `--version`
Print executor version, supported AISpec spec version range, and conformance level.

```
aispec-run 1.0.0
AISpec spec versions: 0.1 - 0.3
Conformance level: Enterprise
Platform: darwin/arm64
```

#### `--help`
Print usage summary.

#### `--help-spec`
Print a reference guide to the `.aispec` file format (sections, keywords, variables).

---

## EXIT CODES

The executor MUST return exactly these exit codes. No other values are permitted.

| Code | Name | Meaning |
|---|---|---|
| 0 | SUCCESS | Phase completed successfully |
| 1 | FAILURE | Phase failed; see audit log for details |
| 2 | MISSING_VAR | Required variable not resolved in silent mode |
| 3 | ALREADY_INSTALLED | DETECT found INSTALLED_CURRENT; nothing done |
| 4 | SPEC_INTEGRITY_FAIL | SPEC_HASH or signature verification failed |
| 5 | DOWNLOAD_INTEGRITY_FAIL | File hash or signature mismatch |
| 6 | PRIVILEGE_DENIED | Required privilege level could not be obtained |
| 7 | PREREQUISITE_FAIL | Required prerequisite could not be satisfied |
| 8 | TRANSACTION_ROLLBACK | Install began but rolled back cleanly |
| 9 | VALIDATION_FAIL | Post-install VALIDATE check failed with ABORT |
| 10 | OFFLINE_BUNDLE_REQUIRED | Step needs offline bundle; none present |
| 11 | REPAIR_COMPLETE | Repair phase completed successfully |
| 12 | UPGRADE_COMPLETE | Upgrade phase completed successfully |
| 13 | UNINSTALL_COMPLETE | Uninstall phase completed successfully |
| 14 | DOWNGRADE_BLOCKED | INSTALLED_NEWER detected; --allow-downgrade not set |
| 15 | PHASE_NOT_SUPPORTED | Requested phase not in LIFECYCLE_PHASES |
| 16 | CONFORMANCE_INSUFFICIENT | Spec requires higher conformance than executor provides |
| 17 | CAPABILITY_MISSING | Spec requires AI capability executor does not have |
| 64 | USAGE_ERROR | Invalid arguments or missing required argument |
| 65 | SPEC_PARSE_ERROR | Spec file could not be parsed (malformed) |
| 66 | SPEC_NOT_FOUND | Spec file not found at given path or URL |

---

## ENVIRONMENT VARIABLES

The executor reads these environment variables:

| Variable | Purpose |
|---|---|
| `AISPEC_VAR_<NAME>` | Pre-set spec variable value (highest priority) |
| `AISPEC_SECRET_<NAME>` | Secret variable value — read once, immediately unset from env |
| `AISPEC_AUDIT_DIR` | Default audit log directory |
| `AISPEC_MANIFEST_DIR` | Default manifest directory |
| `AISPEC_SBOM_DIR` | Default SBOM output directory |
| `AISPEC_SIEM_ENDPOINT` | SIEM webhook URL (overrides spec if set) |
| `AISPEC_OFFLINE_BUNDLE_PATH` | Path to offline bundle archive |
| `AISPEC_CONFORMANCE` | Override conformance level check: `basic`, `standard`, `enterprise` |
| `AISPEC_NO_COLOR` | Set to any value to disable color output |
| `HTTPS_PROXY` / `HTTP_PROXY` | Proxy for all spec downloads (honored automatically) |
| `NO_PROXY` | Hosts exempt from proxy |

---

## CONFIGURATION FILE

The executor reads a global config file at:
- **macOS/Linux**: `~/.aispec/config` or `/etc/aispec/config`
- **Windows**: `%APPDATA%\AISpec\config` or `%ProgramData%\AISpec\config`

Format (INI-style):
```ini
[executor]
conformance = enterprise
default_audit_dir = /var/log/aispec
default_manifest_dir = /var/lib/aispec/manifests
default_sbom_dir = /var/lib/aispec/sbom
color = auto
output_format = human

[security]
require_signed_specs = true
trusted_keys = 0xABCDEF1234567890, 0x0987654321FEDCBA
allow_no_verify_spec = false

[proxy]
https_proxy =
no_proxy = localhost,127.0.0.1
```

Command-line arguments always override config file settings.

---

## USAGE EXAMPLES

### Interactive install
```bash
aispec-run chrome_enterprise.aispec
```

### Silent enterprise deploy
```bash
aispec-run chrome_enterprise.aispec \
  --silent \
  --phase install \
  --vars /etc/aispec/chrome.vars \
  --audit-dir /var/log/aispec \
  --manifest-dir /var/lib/aispec/manifests \
  --sbom-dir /var/lib/aispec/sbom \
  --siem https://siem.corp.example.com/ingest
```

### Intune Win32 install command
```
ai.exe execute chrome_enterprise.aispec --silent --vars "%ProgramData%\AISpec\chrome.vars" --audit-dir "%ProgramData%\AISpec\Audit"
```

### Validate spec before deploying
```bash
aispec-run --validate chrome_enterprise.aispec --output-format json
```

### Explain what will happen
```bash
aispec-run --explain chrome_enterprise.aispec --phase upgrade
```

### Uninstall without the original spec
```bash
aispec-run --manifest ~/.aispec/manifests/chrome_enterprise.aispec.manifest --phase uninstall --silent
```

### Offline air-gap install
```bash
aispec-run myapp.aispec \
  --no-network \
  --offline-bundle /media/usb/myapp-4.2.1-bundle.zip \
  --spec-hash sha256:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 \
  --silent \
  --vars /media/usb/myapp.vars
```

### Dry run to preview changes
```bash
aispec-run myapp.aispec --dry-run --explain
```

### Feature selection
```bash
aispec-run myapp.aispec --features "Core,Server Component" --silent --vars myapp.vars
```

---

## CONFORMANCE REQUIREMENTS BY LEVEL

### AISpec Basic
Must implement:
- `<spec-file>` positional argument
- `--phase install`
- `--silent`, `--vars`, `--set`
- `--validate`
- `--audit-dir`
- `--output-format human|json`
- Exit codes 0-10
- `--version`, `--help`

### AISpec Standard
Everything in Basic, plus:
- `--phase repair|upgrade|uninstall`
- `--explain`, `--dry-run`, `--list-phases`
- `--manifest`, `--show-manifest`, `--manifest-dir`
- `--sbom-dir`
- `--features`
- `--force-quit`
- `--no-network`, `--offline-bundle`
- Exit codes 11-14

### AISpec Enterprise
Everything in Standard, plus:
- `--siem`
- `--spec-hash`, `--sig`, `--trust-key`
- `--secret`
- `--allow-downgrade`
- `AISPEC_SECRET_<NAME>` environment variable handling with immediate unset
- Config file support
- Exit codes 15-66
- `--no-verify-spec` MUST be absent or disabled in enterprise builds
- `--no-audit` MUST be absent or disabled in enterprise builds

---

## IMPLEMENTATION NOTES

### AI Model Integration

`aispec-run` is not a standalone binary in the traditional sense — it is an interface specification for an AI agent executor. Implementations may be:

1. **Embedded AI** — a local AI model (e.g. Ollama, llama.cpp) with the AISpec executor system prompt baked in, wrapped in a CLI
2. **Cloud AI** — a thin CLI wrapper that sends the spec + context to a cloud AI API (Claude, GPT-4, Gemini) and streams the execution back
3. **Hybrid** — uses cloud AI for reasoning under failure and local execution for all file/registry/service operations

All three are conformant provided they implement the executor contract from `## AI_CONTRACT` in the standard.

### Security Boundary

The CLI process itself handles:
- File I/O (downloads, file copies, manifest writing, audit log writing)
- Process execution (running installers, shell commands)
- Registry operations (Windows)
- Service management

The AI model handles:
- Reading and interpreting the spec
- Decision-making (which steps to run, how to handle failures)
- Generating plain-language summaries and explanations
- Reasoning under failure (diagnosing errors, proposing remediations)

This separation means the AI model never has direct filesystem or registry access — it instructs the executor process, which performs the actual operations. The executor process enforces all security constraints regardless of AI model output.

### Audit Log Integrity

The executor process (not the AI model) is responsible for writing audit log entries. The AI cannot instruct the executor to skip or modify a log entry. This is a hard architectural boundary that makes the audit trail trustworthy even if the AI model were compromised or manipulated.
