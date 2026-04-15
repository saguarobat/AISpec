# aispec-run — Reference Executor

The AISpec reference executor implementation. Implements **AISpec Standard** conformance.

## Requirements

- Python 3.11+
- `anthropic` Python SDK
- `ANTHROPIC_API_KEY` environment variable

## Install

```bash
cd executor/
pip install -e .
```

Or without installing:

```bash
python -m aispec_run <spec-file>
```

## Usage

```bash
# Install from local spec
aispec-run chrome_enterprise.aispec

# Silent enterprise deploy
aispec-run chrome_enterprise.aispec \
  --silent \
  --phase install \
  --vars chrome.vars \
  --audit-dir /var/log/aispec

# Validate spec without running
aispec-run --validate chrome_enterprise.aispec

# Explain what will happen
aispec-run --explain chrome_enterprise.aispec

# Dry run
aispec-run chrome_enterprise.aispec --dry-run --verbose

# List lifecycle phases
aispec-run --list-phases chrome_enterprise.aispec

# Manifest-driven uninstall (no original spec needed)
aispec-run --manifest ~/.aispec/manifests/chrome_enterprise.aispec.manifest --phase uninstall
```

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                     aispec-run process                  │
│                                                         │
│  cli.py          — argument parsing                     │
│  parser.py       — .aispec Markdown → structured data   │
│  __main__.py     — orchestration, phase selection       │
│  executor.py     — step execution, download, verify     │
│  audit.py        — hash-chained JSONL audit log         │
│  manifest.py     — system change tracking               │
│                                                         │
│  ┌───────────────────────────────────────────────────┐  │
│  │  AIModel (executor.py)                            │  │
│  │  Calls Claude API for:                            │  │
│  │    - Step interpretation                          │  │
│  │    - Failure diagnosis                            │  │
│  │    - Plain-language explanations                  │  │
│  │                                                   │  │
│  │  The AI model NEVER writes files, runs commands,  │  │
│  │  or writes audit entries directly. It returns     │  │
│  │  structured instructions; the executor process    │  │
│  │  carries them out.                                │  │
│  └───────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────┘
        │                              │
        ▼                              ▼
  Filesystem / Registry          audit.jsonl
  Services / Processes           manifest.json
```

This separation (AISpec Design Decision 004) ensures the audit trail is
trustworthy even if the AI model is manipulated by spec content.

## Conformance

This implementation targets **AISpec Standard** conformance:

| Feature | Status |
|---|---|
| Spec parsing (all sections) | ✓ |
| Platform detection + step filtering | ✓ |
| Variable collection + resolution | ✓ |
| `{{SECRET:name}}` — never logged | ✓ |
| DOWNLOAD + HASH verification | ✓ |
| curl\|bash detection | ✓ (parser) |
| VERIFY / RECOVER / ROLLBACK_ACTION | ✓ |
| Transaction rollback (reverse order) | ✓ |
| Hash-chained JSONL audit log | ✓ |
| SIEM webhook delivery | ✓ |
| Manifest tracking + save | ✓ |
| Manifest-driven uninstall | ✓ |
| `--phase install/upgrade/uninstall` | ✓ |
| `--phase repair` (CHECK/RESTORE) | ✓ |
| `--silent` + `--vars` + `--set` | ✓ |
| `--validate` | ✓ |
| `--explain` | ✓ (AI-generated) |
| `--dry-run` | ✓ |
| `--list-phases` | ✓ |
| `--spec-hash` out-of-band verify | ✓ |
| `--no-network` / `--offline-bundle` | partial |
| `--siem` webhook | ✓ |
| DETECT auto-phase selection | partial (TODO) |
| FEATURES gating | TODO |
| OS primitives (REGISTRY, SERVICE…) | TODO |
| SBOM generation | TODO |
| Spec signature verification | TODO |

## Development

```bash
# Run against a test spec (dry run, no system changes)
ANTHROPIC_API_KEY=sk-... aispec-run ../test_specs/nodejs.aispec --dry-run --verbose --no-verify-spec

# Validate all reference specs
for f in ../test_specs/*.aispec; do
  echo "--- $f"
  aispec-run --validate "$f"
done

# Verify an audit log chain
python -c "
from aispec_run.audit import verify_chain
from pathlib import Path
ok, errors = verify_chain(Path('myapp-20260414.audit.jsonl'))
print('Chain intact' if ok else errors)
"
```

## License

Public Domain / CC0 — same as the AISpec standard.
