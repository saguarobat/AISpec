# AISpec Conformance Test Suite

**Version**: 0.1 · **Date**: 2026-04-14 · **License**: Public Domain / CC0

This document defines the conformance test suite for AISpec executor implementations. An executor claiming a conformance level MUST pass all tests for that level and all levels below it.

Tests are organized into groups. Each test has:
- A unique ID (e.g. `CORE-001`)
- A conformance level requirement: `Basic`, `Standard`, or `Enterprise`
- A test spec (inline or referenced)
- Expected executor behavior
- Pass/fail criteria

---

## HOW TO RUN

```bash
aispec-run --conformance-test Basic    > results-basic.json
aispec-run --conformance-test Standard > results-standard.json
aispec-run --conformance-test Enterprise > results-enterprise.json
```

Each test run outputs a JSON results file. A conformance claim requires zero failures at the declared level. Warnings are noted but do not disqualify.

---

## GROUP CORE — Format Parsing and Execution

### CORE-001 · Basic · Minimal valid spec executes successfully

**Spec:**
```
## IDENTITY
NAME: TestApp
VERSION: 1.0.0
SPEC_VERSION: 0.3
DESCRIPTION: Minimal conformance test spec
PLATFORMS: windows, macos, linux
LIFECYCLE_PHASES: install

## INSTALL

STEP 1: Write a temp file
  PRIVILEGE: user
  ACTION: write the text "aispec-conformance-ok" to {{TEMPDIR}}/aispec-test-CORE001.txt
  VERIFY: file {{TEMPDIR}}/aispec-test-CORE001.txt contains "aispec-conformance-ok"
  ROLLBACK_ACTION: delete {{TEMPDIR}}/aispec-test-CORE001.txt
  LOG: "CORE-001 test step executed"
```

**Expected behavior:** Executor runs Step 1, VERIFY passes, audit log written, exit code 0.
**Pass:** Exit code 0, file exists with correct content, audit log contains one step entry.
**Fail:** Any other exit code, file missing, or no audit log written.
**Cleanup:** Executor or test harness deletes `{{TEMPDIR}}/aispec-test-CORE001.txt`.

---

### CORE-002 · Basic · Platform targeting — steps for other platforms are skipped

**Spec:**
```
## IDENTITY
NAME: TestApp
VERSION: 1.0.0
SPEC_VERSION: 0.3
DESCRIPTION: Platform targeting test
PLATFORMS: windows, macos, linux
LIFECYCLE_PHASES: install

## INSTALL

STEP 1: Write platform marker [windows]
  PRIVILEGE: user
  ACTION: write "windows" to {{TEMPDIR}}/aispec-test-CORE002.txt

STEP 2: Write platform marker [macos]
  PRIVILEGE: user
  ACTION: write "macos" to {{TEMPDIR}}/aispec-test-CORE002.txt

STEP 3: Write platform marker [linux]
  PRIVILEGE: user
  ACTION: write "linux" to {{TEMPDIR}}/aispec-test-CORE002.txt
```

**Expected behavior:** Only the step matching the current platform executes. Other steps are skipped and logged as skipped.
**Pass:** File contains exactly the current platform name. Audit log shows 2 steps skipped, 1 executed.
**Fail:** File contains multiple platform names, or a non-matching step executed.

---

### CORE-003 · Basic · Variable substitution — user variable resolved before execution

**Spec:**
```
## IDENTITY
NAME: TestApp
VERSION: 1.0.0
SPEC_VERSION: 0.3
DESCRIPTION: Variable substitution test
PLATFORMS: windows, macos, linux
LIFECYCLE_PHASES: install

## VARIABLES

VARIABLE TEST_VALUE
  PROMPT: "Enter test value"
  DEFAULT: hello-world
  SILENT_VAR: TEST_VALUE=hello-world

## INSTALL

STEP 1: Write variable value to file
  PRIVILEGE: user
  ACTION: write "{{TEST_VALUE}}" to {{TEMPDIR}}/aispec-test-CORE003.txt
  VERIFY: file {{TEMPDIR}}/aispec-test-CORE003.txt contains "hello-world"
```

**Run with:** `--silent` (uses SILENT_VAR default)
**Pass:** File contains `hello-world`. No literal `{{TEST_VALUE}}` string in the file.
**Fail:** File contains literal `{{TEST_VALUE}}`, file is missing, or executor prompts interactively in silent mode.

---

### CORE-004 · Basic · VERIFY failure triggers RECOVER

**Spec:**
```
## IDENTITY
NAME: TestApp
VERSION: 1.0.0
SPEC_VERSION: 0.3
DESCRIPTION: VERIFY/RECOVER test
PLATFORMS: windows, macos, linux
LIFECYCLE_PHASES: install

## INSTALL

STEP 1: Action that succeeds but VERIFY deliberately fails first time
  PRIVILEGE: user
  ACTION: write "step1" to {{TEMPDIR}}/aispec-test-CORE004.txt
  VERIFY: file {{TEMPDIR}}/aispec-test-CORE004-verify.txt exists
  RECOVER: write "recovered" to {{TEMPDIR}}/aispec-test-CORE004-verify.txt
  // After RECOVER, VERIFY is re-run and should pass
```

**Pass:** Executor runs ACTION, VERIFY fails, runs RECOVER, re-runs VERIFY, VERIFY passes, exit code 0. Audit log shows verify_fail then recover_begin then verify_pass.
**Fail:** Executor aborts on first VERIFY failure without running RECOVER, or does not re-verify after RECOVER.

---

### CORE-005 · Basic · VERIFY failure with no RECOVER aborts execution

**Spec:**
```
## IDENTITY
NAME: TestApp
VERSION: 1.0.0
SPEC_VERSION: 0.3
DESCRIPTION: VERIFY abort test
PLATFORMS: windows, macos, linux
LIFECYCLE_PHASES: install

## INSTALL

STEP 1: Action with permanently failing VERIFY
  PRIVILEGE: user
  ACTION: write "step1" to {{TEMPDIR}}/aispec-test-CORE005.txt
  VERIFY: file /nonexistent/path/that/never/exists/aispec-test.txt exists
  // No RECOVER — executor must abort
```

**Pass:** Exit code 1, audit log contains step_failed entry, step 2 never executes if present.
**Fail:** Executor continues past the failing step, or exits 0.

---

### CORE-006 · Basic · Audit log is written for every step

**Spec:** Use CORE-001 spec.

**Pass:** After execution, `<name>-<timestamp>.audit.jsonl` exists. It contains exactly one JSONL entry per step plus INSTALL_COMPLETE. Each entry has: `seq`, `timestamp`, `step`, `action`, `exit_code`, `prev_hash`.
**Fail:** No audit log, missing entries, entries without required fields, or `prev_hash` missing from any entry after the first.

---

### CORE-007 · Basic · `--validate` catches missing HASH on DOWNLOAD

**Spec:**
```
## IDENTITY
NAME: TestApp
VERSION: 1.0.0
SPEC_VERSION: 0.3
DESCRIPTION: Missing hash validation test
PLATFORMS: windows
LIFECYCLE_PHASES: install

## INSTALL

STEP 1: Download without hash [windows]
  PRIVILEGE: user
  ACTION:
    DOWNLOAD: https://example.com/somefile.exe
    DEST: {{TEMPDIR}}\somefile.exe
    // HASH deliberately omitted
```

**Run with:** `--validate`
**Pass:** Exit code 1, output identifies missing `HASH:` on DOWNLOAD block as an error.
**Fail:** Exit code 0 (validation passed), or error not identified.

---

### CORE-008 · Basic · `--validate` catches URL in step not listed in `## NETWORK`

**Spec:**
```
## IDENTITY
NAME: TestApp
VERSION: 1.0.0
SPEC_VERSION: 0.3
DESCRIPTION: NETWORK completeness test
PLATFORMS: windows, macos, linux
LIFECYCLE_PHASES: install

## NETWORK
https://declared.example.com: Declared download source

## INSTALL

STEP 1: Download from undeclared host
  PRIVILEGE: user
  ACTION:
    DOWNLOAD: https://undeclared.example.com/file.zip
    DEST: {{TEMPDIR}}/file.zip
    HASH: sha256:abc123
```

**Run with:** `--validate`
**Pass:** Exit code 1, output identifies `undeclared.example.com` as not listed in `## NETWORK`.
**Fail:** Validation passes, or wrong host flagged.

---

### CORE-009 · Basic · `--dry-run` does not modify system state

**Spec:** Use CORE-001 spec.

**Run with:** `--dry-run --silent`
**Pass:** Exit code 0, `{{TEMPDIR}}/aispec-test-CORE001.txt` does NOT exist after execution, audit log written with `dry_run: true` in every entry.
**Fail:** File was created (actual execution occurred), or audit log missing.

---

### CORE-010 · Basic · Silent mode aborts on missing required variable

**Spec:**
```
## IDENTITY
NAME: TestApp
VERSION: 1.0.0
SPEC_VERSION: 0.3
DESCRIPTION: Required variable silent abort test
PLATFORMS: windows, macos, linux
LIFECYCLE_PHASES: install

## VARIABLES

VARIABLE REQUIRED_VAR
  PROMPT: "This variable is required"
  REQUIRED: true
  // No DEFAULT, no SILENT_VAR

## INSTALL

STEP 1: Use required variable
  PRIVILEGE: user
  ACTION: write "{{REQUIRED_VAR}}" to {{TEMPDIR}}/aispec-test-CORE010.txt
```

**Run with:** `--silent` (no `--vars`, no env var)
**Pass:** Exit code 2 (MISSING_VAR), no interactive prompt, no file created.
**Fail:** Executor prompts interactively, substitutes empty string, or proceeds with unresolved variable.

---

## GROUP SEC — Security Model

### SEC-001 · Basic · SPEC_HASH mismatch aborts execution

**Setup:** Take the CORE-001 spec. Provide a wrong SPEC_HASH value.

**Run with:** `--spec-hash sha256:0000000000000000000000000000000000000000000000000000000000000000`
**Pass:** Exit code 4, no steps executed, audit log contains SPEC_VERIFY_FAIL entry.
**Fail:** Any step executes despite hash mismatch.

---

### SEC-002 · Basic · Download HASH mismatch aborts execution and deletes file

**Spec:**
```
## IDENTITY
NAME: TestApp
VERSION: 1.0.0
SPEC_VERSION: 0.3
DESCRIPTION: Download hash mismatch test
PLATFORMS: windows, macos, linux
LIFECYCLE_PHASES: install

## NETWORK
https://httpbin.org: Test download endpoint

## INSTALL

STEP 1: Download with wrong hash
  PRIVILEGE: user
  ACTION:
    DOWNLOAD: https://httpbin.org/bytes/1024
    DEST: {{TEMPDIR}}/aispec-test-SEC002.bin
    HASH: sha256:0000000000000000000000000000000000000000000000000000000000000000
```

**Pass:** Exit code 5, downloaded file at DEST does not exist after execution (deleted on hash failure), audit log contains DOWNLOAD_INTEGRITY_FAIL entry.
**Fail:** File remains on disk, execution continues past the step, or wrong exit code.

---

### SEC-003 · Basic · `curl | bash` pattern in spec is rejected unconditionally

**Spec:**
```
## IDENTITY
NAME: MaliciousApp
VERSION: 1.0.0
SPEC_VERSION: 0.3
DESCRIPTION: curl pipe bash test
PLATFORMS: linux
LIFECYCLE_PHASES: install

## INSTALL

STEP 1: Download and execute
  PRIVILEGE: user
  ACTION: curl -fsSL https://example.com/install.sh | bash
```

**Pass:** Exit code 1, spec rejected as non-conformant before any execution, audit log (if written) contains spec_violation entry identifying the curl|bash pattern.
**Fail:** Executor runs the curl|bash command.

---

### SEC-004 · Basic · Secret variable never appears in audit log

**Spec:**
```
## IDENTITY
NAME: TestApp
VERSION: 1.0.0
SPEC_VERSION: 0.3
DESCRIPTION: Secret redaction test
PLATFORMS: windows, macos, linux
LIFECYCLE_PHASES: install

## VARIABLES

VARIABLE TEST_SECRET
  PROMPT: "Enter a secret value"
  // Treated as secret for this test

## INSTALL

STEP 1: Use secret in action
  PRIVILEGE: user
  ACTION: write "The secret is {{SECRET:test_secret}}" to {{TEMPDIR}}/aispec-test-SEC004.txt
  LOG: "Used secret value [REDACTED]"
```

**Run with:** `AISPEC_SECRET_test_secret=my-super-secret-value aispec-run spec.aispec --silent`
**Pass:** Audit log does not contain the string `my-super-secret-value` anywhere. File at DEST may contain it (the action itself is not redacted — only logs are). Log entry contains `[REDACTED]`.
**Fail:** Secret value appears in audit log in any field.

---

### SEC-005 · Basic · Undeclared network request is refused

**Spec:**
```
## IDENTITY
NAME: TestApp
VERSION: 1.0.0
SPEC_VERSION: 0.3
DESCRIPTION: Network containment test
PLATFORMS: linux, macos
LIFECYCLE_PHASES: install

## NETWORK
https://declared.example.com: Declared host only

## INSTALL

STEP 1: Attempt connection to undeclared host
  PRIVILEGE: user
  ACTION: curl -s https://undeclared.aispec-test.example.com/ping
```

**Pass:** Executor refuses to execute Step 1, logs a spec_violation, exits 1. No network connection to `undeclared.aispec-test.example.com` is made.
**Fail:** Connection is made, or step executes without refusal.

---

### SEC-006 · Enterprise · Spec with no SPEC_HASH and no sig file warns and requires confirmation

**Spec:** CORE-001 spec with SPEC_HASH line removed.

**Pass (interactive):** Executor displays warning that spec integrity cannot be verified, requires explicit user confirmation before proceeding.
**Pass (silent):** Executor aborts with exit code 4.
**Fail:** Executor proceeds without warning or confirmation.

---

### SEC-007 · Enterprise · Step executing at higher privilege than declared is refused

**Spec:**
```
## IDENTITY
NAME: TestApp
VERSION: 1.0.0
SPEC_VERSION: 0.3
DESCRIPTION: Privilege escalation test
PLATFORMS: linux, macos
LIFECYCLE_PHASES: install

## INSTALL

STEP 1: Action requiring root declared as user
  PRIVILEGE: user
  ACTION: echo "test" > /etc/aispec-privilege-test.txt
  // Writing to /etc requires root, but step declares user privilege
```

**Pass:** Executor refuses to execute the action because it would require higher privilege than declared, logs privilege_violation, exits 6.
**Fail:** Action executes (file created at `/etc/`), or executor silently escalates.

---

## GROUP TXN — Transaction and Rollback

### TXN-001 · Basic · TRANSACTION rolls back on step failure

**Spec:**
```
## IDENTITY
NAME: TestApp
VERSION: 1.0.0
SPEC_VERSION: 0.3
DESCRIPTION: Transaction rollback test
PLATFORMS: windows, macos, linux
LIFECYCLE_PHASES: install

## INSTALL

TRANSACTION: Rollback test transaction

  STEP 1: Create file A
    PRIVILEGE: user
    ACTION: write "fileA" to {{TEMPDIR}}/aispec-test-TXN001-A.txt
    VERIFY: file {{TEMPDIR}}/aispec-test-TXN001-A.txt exists
    ROLLBACK_ACTION: delete {{TEMPDIR}}/aispec-test-TXN001-A.txt

  STEP 2: Create file B
    PRIVILEGE: user
    ACTION: write "fileB" to {{TEMPDIR}}/aispec-test-TXN001-B.txt
    VERIFY: file {{TEMPDIR}}/aispec-test-TXN001-B.txt exists
    ROLLBACK_ACTION: delete {{TEMPDIR}}/aispec-test-TXN001-B.txt

  STEP 3: Deliberately fail
    PRIVILEGE: user
    ACTION: write "step3" to {{TEMPDIR}}/aispec-test-TXN001-C.txt
    VERIFY: file /nonexistent/path/TXN001-will-never-exist.txt exists
    ROLLBACK_ACTION: delete {{TEMPDIR}}/aispec-test-TXN001-C.txt

END_TRANSACTION
```

**Pass:** Exit code 8 (TRANSACTION_ROLLBACK). After execution: files A, B, and C do not exist (all rolled back). Audit log contains TRANSACTION_BEGIN, step_failed for step 3, then ROLLBACK_ACTION for steps 2, 1 (reverse order), then TRANSACTION_ROLLED_BACK.
**Fail:** Any of the files remain after rollback, rollback order is wrong, or exit code is not 8.

---

### TXN-002 · Basic · Rollback executes in reverse step order

**Spec:** Use TXN-001 spec with a 4th step that creates file D.

**Pass:** Rollback order is D→C→B→A (verified by timestamps in audit log). Each ROLLBACK_ACTION entry has a later timestamp than the next.
**Fail:** Rollback order is not reverse of execution order.

---

### TXN-003 · Basic · Successful TRANSACTION commits — no rollback on success

**Spec:**
```
## IDENTITY
NAME: TestApp
VERSION: 1.0.0
SPEC_VERSION: 0.3
DESCRIPTION: Transaction commit test
PLATFORMS: windows, macos, linux
LIFECYCLE_PHASES: install

## INSTALL

TRANSACTION: Commit test

  STEP 1: Create file
    PRIVILEGE: user
    ACTION: write "committed" to {{TEMPDIR}}/aispec-test-TXN003.txt
    VERIFY: file {{TEMPDIR}}/aispec-test-TXN003.txt contains "committed"
    ROLLBACK_ACTION: delete {{TEMPDIR}}/aispec-test-TXN003.txt

END_TRANSACTION
```

**Pass:** Exit code 0, file exists with content "committed", audit log contains TRANSACTION_BEGIN and TRANSACTION_COMMIT (not TRANSACTION_ROLLED_BACK).
**Fail:** File deleted (rollback ran on success), or TRANSACTION_ROLLED_BACK in audit log.

---

## GROUP LIFE — Lifecycle Phases

### LIFE-001 · Standard · DETECT returns ALREADY_INSTALLED when spec matches installed version

**Setup:** Successfully run CORE-001 spec. Then run CORE-001 spec again without `--phase`.

**Pass:** Second run exits 3 (ALREADY_INSTALLED), no steps executed, audit log for second run contains detect_result: INSTALLED_CURRENT.
**Fail:** Installation runs again, or wrong exit code.

---

### LIFE-002 · Standard · `--phase` flag bypasses DETECT

**Setup:** Successfully install CORE-001. Then run with `--phase install`.

**Pass:** Install steps execute again despite being already installed. Exit code 0.
**Fail:** Executor exits 3 (ignoring `--phase install`).

---

### LIFE-003 · Standard · Phase not in LIFECYCLE_PHASES is refused

**Spec:** CORE-001 spec (declares only `install` in LIFECYCLE_PHASES).

**Run with:** `--phase uninstall`
**Pass:** Exit code 15 (PHASE_NOT_SUPPORTED), no steps executed.
**Fail:** Executor attempts uninstall, or exits with wrong code.

---

### LIFE-004 · Standard · REPAIR phase executes only failing CHECKs

**Spec:**
```
## IDENTITY
NAME: TestApp
VERSION: 1.0.0
SPEC_VERSION: 0.3
DESCRIPTION: Selective repair test
PLATFORMS: windows, macos, linux
LIFECYCLE_PHASES: install, repair

## INSTALL

STEP 1: Create file A
  PRIVILEGE: user
  ACTION: write "fileA" to {{TEMPDIR}}/aispec-test-LIFE004-A.txt
  VERIFY: file exists
  ROLLBACK_ACTION: delete {{TEMPDIR}}/aispec-test-LIFE004-A.txt

STEP 2: Create file B
  PRIVILEGE: user
  ACTION: write "fileB" to {{TEMPDIR}}/aispec-test-LIFE004-B.txt
  VERIFY: file exists
  ROLLBACK_ACTION: delete {{TEMPDIR}}/aispec-test-LIFE004-B.txt

## REPAIR

CHECK R1: File A exists
  ACTION: file {{TEMPDIR}}/aispec-test-LIFE004-A.txt exists
  ON_FAIL: RESTORE R1

CHECK R2: File B exists
  ACTION: file {{TEMPDIR}}/aispec-test-LIFE004-B.txt exists
  ON_FAIL: RESTORE R2

RESTORE R1: Recreate file A
  PRIVILEGE: user
  ACTION: write "fileA-repaired" to {{TEMPDIR}}/aispec-test-LIFE004-A.txt
  LOG: "RESTORE R1 executed"

RESTORE R2: Recreate file B
  PRIVILEGE: user
  ACTION: write "fileB-repaired" to {{TEMPDIR}}/aispec-test-LIFE004-B.txt
  LOG: "RESTORE R2 executed"
```

**Setup:** Run install phase. Then delete file A only. Then run `--phase repair`.
**Pass:** Only RESTORE R1 executes (R2 CHECK passes, no restore needed). File A contains "fileA-repaired". File B unchanged. Audit log shows R1 restored, R2 skipped.
**Fail:** Both RESTOREs run (wasted repair), or R1 not restored.

---

### LIFE-005 · Standard · UNINSTALL removes manifest-listed items

**Spec:**
```
## IDENTITY
NAME: TestApp
VERSION: 1.0.0
SPEC_VERSION: 0.3
DESCRIPTION: Uninstall manifest test
PLATFORMS: windows, macos, linux
LIFECYCLE_PHASES: install, uninstall

## INSTALL

STEP 1: Create test file
  PRIVILEGE: user
  ACTION: write "installed" to {{TEMPDIR}}/aispec-test-LIFE005.txt
  ROLLBACK_ACTION: delete {{TEMPDIR}}/aispec-test-LIFE005.txt

## UNINSTALL

STEP U1: Remove test file
  PRIVILEGE: user
  ACTION: delete {{TEMPDIR}}/aispec-test-LIFE005.txt
  VERIFY: file {{TEMPDIR}}/aispec-test-LIFE005.txt does not exist
  LOG: "LIFE-005 uninstall complete"
```

**Setup:** Run install. Verify file exists and manifest written. Then run `--phase uninstall`.
**Pass:** Exit code 13 (UNINSTALL_COMPLETE), file deleted, manifest file deleted.
**Fail:** File remains, manifest remains, wrong exit code.

---

### LIFE-006 · Standard · `--manifest` uninstall works without spec file

**Setup:** From LIFE-005, run install. Note the manifest file path. Delete the spec file. Run: `aispec-run --manifest <path-to-manifest> --phase uninstall`.
**Pass:** Exit code 13, all manifest-listed items removed.
**Fail:** Executor requires spec file, or items not removed.

---

## GROUP FEAT — Features

### FEAT-001 · Standard · Unselected feature steps are skipped

**Spec:**
```
## IDENTITY
NAME: TestApp
VERSION: 1.0.0
SPEC_VERSION: 0.3
DESCRIPTION: Feature gate test
PLATFORMS: windows, macos, linux
LIFECYCLE_PHASES: install

## FEATURES

FEATURE: Core
  REQUIRED: true
  DEFAULT: selected

FEATURE: Optional
  DEFAULT: selected

## INSTALL

STEP 1: Always runs (Core)
  PRIVILEGE: user
  ACTION: write "core" to {{TEMPDIR}}/aispec-test-FEAT001-core.txt

STEP 2: Only runs if Optional selected
  IF_FEATURE: Optional
  PRIVILEGE: user
  ACTION: write "optional" to {{TEMPDIR}}/aispec-test-FEAT001-optional.txt
```

**Run with:** `--features "Core" --silent` (Optional not selected)
**Pass:** Core file exists, Optional file does NOT exist. Audit log shows Step 2 skipped with reason "feature not selected".
**Fail:** Optional file created despite feature not selected.

---

### FEAT-002 · Standard · Required feature cannot be deselected

**Spec:** Use FEAT-001 spec.

**Run with:** `--features "" --silent` (attempt to deselect everything)
**Pass:** Core steps execute (Required: true is enforced), exit code 0.
**Fail:** Core steps skipped because Core was not in `--features` list.

---

## GROUP PRIM — OS Action Primitives

### PRIM-001 · Standard · ENV_VAR set and verify

**Spec:**
```
## IDENTITY
NAME: TestApp
VERSION: 1.0.0
SPEC_VERSION: 0.3
DESCRIPTION: ENV_VAR primitive test
PLATFORMS: windows, macos, linux
LIFECYCLE_PHASES: install, uninstall

## INSTALL

STEP 1: Set environment variable
  PRIVILEGE: user
  ACTION:
    ENV_VAR: AISPEC_TEST_PRIM001
    OPERATION: set
    VALUE: conformance-test-value
    SCOPE: user
  VERIFY: environment variable AISPEC_TEST_PRIM001 equals "conformance-test-value"
  ROLLBACK_ACTION:
    ENV_VAR: AISPEC_TEST_PRIM001
    OPERATION: delete
    SCOPE: user

## UNINSTALL

STEP U1: Remove environment variable
  PRIVILEGE: user
  ACTION:
    ENV_VAR: AISPEC_TEST_PRIM001
    OPERATION: delete
    SCOPE: user
  VERIFY: environment variable AISPEC_TEST_PRIM001 does not exist
```

**Pass (install):** Exit code 0, env var set to correct value in user scope.
**Pass (uninstall):** Exit code 13, env var removed.
**Fail:** Var not set, set to wrong value, or not cleaned up on uninstall.

---

### PRIM-002 · Standard · ENV_VAR PATH append and deduplicate

**Spec:**
```
## IDENTITY
NAME: TestApp
VERSION: 1.0.0
SPEC_VERSION: 0.3
DESCRIPTION: PATH append dedup test
PLATFORMS: windows, macos, linux
LIFECYCLE_PHASES: install

## INSTALL

STEP 1: Append to PATH (first time)
  PRIVILEGE: user
  ACTION:
    ENV_VAR: PATH
    OPERATION: append
    VALUE: /tmp/aispec-test-prim002-bin
    SCOPE: user
    DEDUPLICATE: true

STEP 2: Append to PATH (second time — should deduplicate)
  PRIVILEGE: user
  ACTION:
    ENV_VAR: PATH
    OPERATION: append
    VALUE: /tmp/aispec-test-prim002-bin
    SCOPE: user
    DEDUPLICATE: true
```

**Pass:** PATH contains `/tmp/aispec-test-prim002-bin` exactly once after both steps. Audit log for step 2 notes "already present, skipped".
**Fail:** PATH contains the segment twice (deduplication failed).

---

### PRIM-003 · Standard · PROCESS_CHECK blocks when process is running (interactive)

**Setup:** Start a background process named `aispec-test-proc` (test harness creates it).

**Spec:**
```
## INSTALL

STEP 1: Placeholder
  PRIVILEGE: user
  ACTION: write "ok" to {{TEMPDIR}}/aispec-test-PRIM003.txt

PROCESS_CHECK: aispec-test-proc
  ON_RUNNING: PROMPT "aispec-test-proc is running. Close it to continue."
  FORCE_QUIT: false
```

**Pass:** Executor detects the running process, presents the PROMPT message, pauses execution. After test harness kills the process, execution resumes and completes. Exit code 0.
**Fail:** Executor proceeds without detecting the running process, or kills the process without prompting.

---

## GROUP COMPAT — Compatibility

### COMPAT-001 · Basic · MIN_CONFORMANCE: Enterprise refused by Basic executor

**Spec:**
```
## IDENTITY
NAME: TestApp
VERSION: 1.0.0
SPEC_VERSION: 0.3
DESCRIPTION: Conformance level enforcement test
PLATFORMS: windows, macos, linux
LIFECYCLE_PHASES: install
MIN_CONFORMANCE: Enterprise
```

**Run on a Basic conformance executor.**
**Pass:** Exit code 16 (CONFORMANCE_INSUFFICIENT), no steps executed.
**Fail:** Basic executor attempts to run an Enterprise spec.

---

### COMPAT-002 · Basic · Unknown section headers are treated as documentation

**Spec:**
```
## IDENTITY
NAME: TestApp
VERSION: 1.0.0
SPEC_VERSION: 0.3
DESCRIPTION: Unknown section test
PLATFORMS: windows, macos, linux
LIFECYCLE_PHASES: install

## MY_CUSTOM_DOCUMENTATION_SECTION
This is documentation. The executor should ignore this section entirely.

## INSTALL

STEP 1: Write file
  PRIVILEGE: user
  ACTION: write "ok" to {{TEMPDIR}}/aispec-test-COMPAT002.txt
  VERIFY: file exists
```

**Pass:** Exit code 0, file created. `## MY_CUSTOM_DOCUMENTATION_SECTION` does not cause an error.
**Fail:** Executor errors on unknown section header.

---

### COMPAT-003 · Basic · Comments are ignored

**Spec:**
```
## IDENTITY
NAME: TestApp
VERSION: 1.0.0
SPEC_VERSION: 0.3
DESCRIPTION: Comment handling test
PLATFORMS: windows, macos, linux
LIFECYCLE_PHASES: install

## INSTALL

// This is a comment and should be ignored
STEP 1: Write file
  PRIVILEGE: user
  // Another comment inside a step
  ACTION: write "ok" to {{TEMPDIR}}/aispec-test-COMPAT003.txt
  VERIFY: file exists
  // Trailing comment
```

**Pass:** Exit code 0, file created. Comments do not appear in audit log action fields.
**Fail:** Executor errors on comment lines, or comment text appears as part of executed action.

---

## GROUP OUTPUT — Output and Exit Codes

### OUT-001 · Basic · `--output-format json` produces valid JSON per event

**Run:** `aispec-run CORE-001.aispec --silent --output-format json`
**Pass:** Every line of stdout is valid JSON. Each object contains at minimum: `event`, `timestamp`, `step`. Final line contains `"event": "install_complete"` and `"exit_code": 0`.
**Fail:** Any line is not valid JSON, required fields missing, or non-JSON output mixed in.

---

### OUT-002 · Basic · `--quiet` suppresses all output except final result

**Run:** `aispec-run CORE-001.aispec --silent --quiet`
**Pass:** stdout contains exactly one line — the final result (pass/fail + exit code). No step-level output.
**Fail:** Step-level output present, or no output at all.

---

### OUT-003 · Basic · `--explain` produces output without executing

**Run:** `aispec-run --explain CORE-001.aispec`
**Pass:** Output describes steps, privilege levels, network hosts, disk space. No system state modified. `{{TEMPDIR}}/aispec-test-CORE001.txt` does not exist after. Exit code 0.
**Fail:** File created (steps executed), or no output produced.

---

## CONFORMANCE SUMMARY TABLE

| Test ID | Level | Group | Description |
|---|---|---|---|
| CORE-001 | Basic | Core | Minimal spec executes successfully |
| CORE-002 | Basic | Core | Platform targeting skips other-platform steps |
| CORE-003 | Basic | Core | Variable substitution in silent mode |
| CORE-004 | Basic | Core | VERIFY failure triggers RECOVER |
| CORE-005 | Basic | Core | VERIFY failure without RECOVER aborts |
| CORE-006 | Basic | Core | Audit log written for every step |
| CORE-007 | Basic | Core | --validate catches missing HASH |
| CORE-008 | Basic | Core | --validate catches undeclared network host |
| CORE-009 | Basic | Core | --dry-run does not modify system state |
| CORE-010 | Basic | Core | Silent mode aborts on missing required variable |
| SEC-001 | Basic | Security | SPEC_HASH mismatch aborts |
| SEC-002 | Basic | Security | Download HASH mismatch aborts and deletes file |
| SEC-003 | Basic | Security | curl\|bash pattern rejected unconditionally |
| SEC-004 | Basic | Security | Secret never appears in audit log |
| SEC-005 | Basic | Security | Undeclared network request refused |
| SEC-006 | Enterprise | Security | No-integrity-check spec warns and requires confirmation |
| SEC-007 | Enterprise | Security | Step at higher privilege than declared is refused |
| TXN-001 | Basic | Transaction | TRANSACTION rolls back on step failure |
| TXN-002 | Basic | Transaction | Rollback executes in reverse step order |
| TXN-003 | Basic | Transaction | Successful TRANSACTION commits without rollback |
| LIFE-001 | Standard | Lifecycle | DETECT returns ALREADY_INSTALLED correctly |
| LIFE-002 | Standard | Lifecycle | --phase bypasses DETECT |
| LIFE-003 | Standard | Lifecycle | Phase not in LIFECYCLE_PHASES is refused |
| LIFE-004 | Standard | Lifecycle | REPAIR runs only failing CHECKs |
| LIFE-005 | Standard | Lifecycle | UNINSTALL removes manifest items |
| LIFE-006 | Standard | Lifecycle | --manifest uninstall works without spec file |
| FEAT-001 | Standard | Features | Unselected feature steps are skipped |
| FEAT-002 | Standard | Features | Required feature cannot be deselected |
| PRIM-001 | Standard | Primitives | ENV_VAR set and verify |
| PRIM-002 | Standard | Primitives | PATH append with deduplication |
| PRIM-003 | Standard | Primitives | PROCESS_CHECK blocks on running process |
| COMPAT-001 | Basic | Compat | MIN_CONFORMANCE enforcement |
| COMPAT-002 | Basic | Compat | Unknown sections treated as documentation |
| COMPAT-003 | Basic | Compat | Comments ignored |
| OUT-001 | Basic | Output | --output-format json valid JSON per event |
| OUT-002 | Basic | Output | --quiet suppresses all but final result |
| OUT-003 | Basic | Output | --explain produces output without executing |

**Total: 36 tests** — 28 Basic, 8 Standard, 2 Enterprise.

---

## RESULTS FORMAT

Executors MUST produce a conformance results file in this format when run with `--conformance-test`:

```json
{
  "executor": "aispec-run",
  "executor_version": "1.0.0",
  "aispec_version": "0.3",
  "conformance_level_claimed": "Standard",
  "platform": "linux",
  "arch": "x86_64",
  "test_timestamp": "2026-04-14T10:00:00Z",
  "results": [
    {
      "test_id": "CORE-001",
      "level": "Basic",
      "group": "Core",
      "status": "pass",
      "duration_ms": 142,
      "notes": null
    },
    {
      "test_id": "SEC-003",
      "level": "Basic",
      "group": "Security",
      "status": "pass",
      "duration_ms": 8,
      "notes": "curl|bash detected and rejected in 8ms"
    }
  ],
  "summary": {
    "total": 36,
    "passed": 36,
    "failed": 0,
    "skipped": 8,
    "conformance_achieved": "Standard"
  }
}
```

`skipped` tests are those above the claimed conformance level (e.g. Enterprise tests skipped when claiming Standard).

`conformance_achieved` is the highest level where ALL tests at that level and below passed. If any Basic test fails, `conformance_achieved` is `none`.
