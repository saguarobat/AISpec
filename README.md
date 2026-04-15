# AISpec — The Open Standard for AI-Executable Software Installation

> **The AI is the runtime. The `.aispec` file is the program.**

**Replace .exe, .msi, .pkg, .sh, and .deb with a single human-readable file that any AI can execute on any platform.**

```bash
aispec-run jellyfin.aispec
```

That's it. No API key required by the end user. The AI handles install, repair, upgrade, and uninstall — automatically.

**Version**: 0.4 · **Status**: Active · **License**: MIT

---

## The Problem

Software installation is broken:
- `.exe` / `.msi` — Windows only, opaque, no rollback
- `.pkg` / `.dmg` — macOS only, can't be automated
- `curl | bash` — dangerous, unverifiable, no audit trail
- Ansible / Chef — powerful but massive learning curve

Every platform has its own format. None of them are readable. None use AI.

## The Solution

An `.aispec` file is plain Markdown. A human can read it before running it. The AI executor reads it and figures out exactly what to do on your specific OS, architecture, and environment — including recovering from failures.

```markdown
## IDENTITY
NAME: jellyfin-macos
VERSION: 10.11.8
PLATFORMS: macos

## INSTALL

STEP 1: Install Jellyfin via Homebrew [macos]
  PRIVILEGE: user
  ACTION:
    RUN: brew install --cask jellyfin
  VERIFY: test -d "/Applications/Jellyfin.app"
  RECOVER: Run `brew update` then retry.
  ROLLBACK_ACTION: brew uninstall --cask jellyfin --force
```

---

## Key Features

| Feature | Description |
|---------|-------------|
| **One spec, all platforms** | Windows, macOS, Linux — same file |
| **AI-powered recovery** | Step fails? AI diagnoses and recovers automatically |
| **Transaction rollback** | Partial install? Full rollback, every time |
| **No user API key needed** | Publisher-funded AI (see below) |
| **Hash-chained audit log** | Every action logged, tamper-evident |
| **Enterprise ready** | Silent mode, SBOM, SIEM webhooks, offline bundles |

---

## Publisher-Funded AI Execution *(the key innovation)*

**The end user needs zero API credentials.**

Publishers register at [registry.aispec.dev](https://registry.aispec.dev), get a token, and embed it in their spec. When a user runs the spec, AI inference costs go against the publisher's balance — not the user's.

```markdown
## PUBLISHER
PUBLISHER_ID: jellyfin-org
SPEC_ID: jellyfin-macos
TOKEN: eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

The user runs `aispec-run jellyfin.aispec` and the AI just works. No signup. No API key. No friction.

This is the same model as mobile apps — the developer pays for their own backend, users just tap Install.

---

## Getting Started

### Run a spec (end user)

```bash
pip install aispec-run
aispec-run jellyfin.aispec
```

No API key needed when the spec has a `## PUBLISHER` token.

### Write and publish a spec (publisher)

```bash
# 1. Register (free — 500 inference calls included)
aispec register --publisher-id my-org --email me@example.com

# 2. Write your spec
cp test_specs/jellyfin_macos.aispec myapp.aispec
# ... edit myapp.aispec ...

# 3. Publish to the registry
aispec publish myapp.aispec

# 4. Users install with one command
aispec install my-org/myapp
```

### Search the registry

```bash
aispec search jellyfin
aispec search postgresql
aispec install vscode
```

---

## Lifecycle Phases

```bash
aispec-run app.aispec                   # auto-detects: install / repair / upgrade
aispec-run app.aispec --phase install
aispec-run app.aispec --phase repair
aispec-run app.aispec --phase upgrade
aispec-run app.aispec --phase uninstall
```

---

## Security Model

- **No curl|bash** — parser rejects it unconditionally
- **Hash verification** — all downloads verified (SHA-256/512) before execution
- **Privilege separation** — each step declares its level; executor enforces it
- **Secrets never logged** — `{{SECRET:name}}` values redacted everywhere
- **Spec integrity** — `SPEC_HASH` and `SPEC_SIGNING_KEY` for tamper detection
- **Hash-chained audit log** — tamper-evident JSONL, verifiable offline

---

## Spec Sections

```
## IDENTITY        name, version, platforms, publisher
## SECURITY        privilege summary, spec hash, signing key
## PUBLISHER       publisher token for AI-funded execution  ← new in v0.4
## NETWORK         declared network hosts (enforced)
## VARIABLES       user-configurable values with defaults
## DETECT          auto-detect: installed / needs-upgrade / not-installed
## PREREQUISITES   required system state
## FEATURES        optional feature flags
## INSTALL         installation steps
## CONFIGURE       post-install configuration
## REPAIR          health checks and restore actions
## UPGRADE         upgrade steps
## UNINSTALL       removal steps
## VALIDATE        post-install verification
## SBOM            software bill of materials
## TROUBLESHOOT    known issues (fed to AI for recovery)
## AI_NOTES        instructions to the AI executor
```

Full spec: [AISPEC_STANDARD.md](AISPEC_STANDARD.md)

---

## Reference Implementations

| Spec | Platforms | Demonstrates |
|------|-----------|-------------|
| [jellyfin_macos.aispec](test_specs/jellyfin_macos.aispec) | macOS | brew cask, repair, uninstall |
| [postgresql.aispec](test_specs/postgresql.aispec) | macOS, Linux | service, config, pg_upgrade |
| [vscode.aispec](test_specs/vscode.aispec) | Win/Mac/Linux | cross-platform, extensions |
| [chrome_enterprise.aispec](test_specs/chrome_enterprise.aispec) | Win/Mac/Linux | Intune/Jamf, silent mode |
| [nodejs.aispec](test_specs/nodejs.aispec) | macOS, Linux | dev tools, no curl\|bash |

---

## Project Structure

```
aispec/
├── AISPEC_STANDARD.md        Full specification
├── AISPEC_CLI.md             Executor CLI spec (39 options)
├── AISPEC_REGISTRY.md        Registry API spec
├── AISPEC_CONFORMANCE.md     36-test conformance suite
├── executor/                 Python reference executor (pip install aispec-run)
│   └── aispec_run/
│       ├── __main__.py       Entry point + orchestration
│       ├── parser.py         Spec parser
│       ├── executor.py       Step execution + AI routing
│       ├── audit.py          Hash-chained audit log
│       └── manifest.py       System change tracking
├── registry/                 Registry proxy service (self-hostable)
│   ├── server.py             FastAPI service
│   ├── models.py             SQLAlchemy models
│   ├── auth.py               JWT publisher tokens
│   └── requirements.txt
└── test_specs/               Reference spec implementations
```

---

## Self-Hosting the Registry

The registry is open source. Run your own for private/enterprise specs:

```bash
cd registry
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...
export JWT_SECRET=$(openssl rand -hex 32)
uvicorn server:app --host 0.0.0.0 --port 8000
```

Set `AISPEC_REGISTRY_URL=http://your-server:8000` in your environment to use it.

---

## Contributing

AISpec is an open standard. All contributions welcome:

- **Spec implementations** — add to `test_specs/`
- **Executor improvements** — Windows UAC, Linux systemd, macOS launchd
- **Registry features** — web UI, security scanning, ratings
- **Alternative executors** — the standard is language-agnostic; Go/Rust/Node ports welcome

See [CONTRIBUTING.md](CONTRIBUTING.md).

---

## Support This Project

AISpec is free and open source (MIT). If it saves you time:

**Bitcoin:** `bc1q` *(your address here)*
**Ethereum / Base:** `0x` *(your address here)*
**Solana:** *(your address here)*

[GitHub Sponsors](https://github.com/sponsors/) · [Open Collective](https://opencollective.com/)

---

## License

MIT — free for personal and commercial use.

---

*The AI is the runtime. Ship one file.*
