# Contributing to AISpec

AISpec is an open standard and reference implementation. Contributions of all kinds are welcome.

## What to Contribute

### Spec Implementations (`test_specs/`)
The fastest way to contribute. Write a `.aispec` file for any software you use. Good candidates:
- Popular developer tools (git, docker, python, rust)
- Media servers (plex, emby)
- Databases (mysql, redis, mongodb)
- Self-hosted apps (nextcloud, gitea, home-assistant)

Use an existing spec as a template. Run `aispec-run --validate yourspec.aispec` before submitting.

### Executor Improvements (`executor/`)
- **DETECT section** — implement real conditional parsing to auto-select phase
- **Windows UAC** — proper privilege escalation via `runas` / COM elevation
- **Linux systemd** — `SERVICE:` block execution
- **macOS launchd** — `LAUNCHD:` block execution
- **SBOM generation** — write SPDX/CycloneDX output from the `## SBOM` section
- **Offline bundles** — `--offline-bundle` support

### Alternative Executors
The AISpec standard is language-agnostic. Ports welcome:
- `aispec-run-go` — Go implementation
- `aispec-run-rs` — Rust implementation  
- `aispec-run-node` — Node.js implementation

An executor is conformant if it passes the 36-test suite in `AISPEC_CONFORMANCE.md`.

### Registry (`registry/`)
- Web UI for browsing published specs
- Security scanning (detect dangerous patterns in submitted specs)
- Spec ratings and reviews
- Publisher dashboard

## Guidelines

**Specs:**
- Every `DOWNLOAD:` must have a `HASH:` — no exceptions
- No `curl | bash` patterns
- All steps must have `VERIFY:` where verifiable
- Include `## TROUBLESHOOT` for common failure modes
- Test on the declared platforms before submitting

**Code:**
- Python 3.9+ compatible (the reference executor targets 3.9)
- No new required dependencies without discussion
- Maintain the security model — no new ways to bypass hash verification or privilege separation

**Standards changes:**
- Open an issue before changing `AISPEC_STANDARD.md`
- Backwards compatibility is a core principle — new sections should be optional
- Bump `SPEC_VERSION` in `## IDENTITY` for breaking changes

## Pull Request Process

1. Fork the repo
2. Create a branch: `git checkout -b feat/your-thing`
3. Make your changes
4. For spec contributions: run `aispec-run --validate yourspec.aispec --dry-run`
5. Open a PR with a clear description

## Reporting Security Issues

Do not open public issues for security vulnerabilities. Email: *add security contact*

## Code of Conduct

Be excellent to each other. This is a technical project; keep discussions focused on the work.
