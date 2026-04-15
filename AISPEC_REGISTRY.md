# AISpec Registry — Specification and Governance

**Version**: 0.1 · **Date**: 2026-04-14 · **License**: Public Domain / CC0

The AISpec Registry is the canonical index of published `.aispec` files. It provides discovery, versioning, publisher verification, and integrity guarantees for the AISpec ecosystem.

---

## DESIGN PRINCIPLES

**1. Git is the source of truth.**
The registry is a public Git repository. Every spec, every version, every publisher record is a commit. The full history is auditable, forkable, and survives any single point of failure.

**2. Publisher identity is domain-verified.**
Publishers prove ownership of a domain via a well-known URL, not via account registration. No passwords. No accounts. Cryptographic keys tied to domains you already own.

**3. Every spec is verified before publishing.**
An automated AI executor validates every submitted spec — format, security model, hash placeholders, NETWORK completeness — before human review begins. Humans review intent, not syntax.

**4. The format stays open.**
The registry is a convenience layer. Anyone can run a private registry. Specs work without the registry. The registry never becomes a lock-in point.

**5. No telemetry by default.**
The registry does not track who downloads what. Download counts are opt-in for publishers. User privacy is the default.

---

## REPOSITORY STRUCTURE

```
github.com/aispec/registry/
│
├── specs/                          ← all published specs
│   ├── google/                     ← publisher namespace
│   │   ├── PUBLISHER.json          ← publisher verification record
│   │   └── chrome/                 ← package name
│   │       ├── PACKAGE.json        ← package metadata
│   │       ├── 124.0.6367.82/
│   │       │   ├── chrome_enterprise.aispec
│   │       │   └── chrome_enterprise.aispec.sig
│   │       └── 123.0.6312.107/
│   │           ├── chrome_enterprise.aispec
│   │           └── chrome_enterprise.aispec.sig
│   ├── microsoft/
│   │   ├── PUBLISHER.json
│   │   ├── vscode/
│   │   └── edge/
│   └── nodejs/
│       ├── PUBLISHER.json
│       └── node/
│
├── index.json                      ← full machine-readable catalog (generated)
├── index-compact.json              ← name/version/hash only (for CLI fast lookup)
├── publishers/
│   └── verified.json               ← list of domain-verified publishers
├── governance/
│   ├── POLICY.md                   ← submission and removal policy
│   ├── SECURITY.md                 ← vulnerability disclosure process
│   └── MAINTAINERS.md              ← registry maintainer list
└── tools/
    ├── validate.py                 ← CI validation script
    ├── sign-check.py               ← signature verification tool
    └── publisher-verify.py         ← domain ownership verification tool
```

---

## PUBLISHER RECORD

Every publisher namespace requires a `PUBLISHER.json` at `specs/<publisher>/PUBLISHER.json`.

```json
{
  "publisher": "google",
  "display_name": "Google LLC",
  "homepage": "https://google.com",
  "verification_domain": "google.com",
  "verification_url": "https://google.com/.well-known/aispec-publisher.json",
  "signing_key_fingerprint": "sha256:AABBCCDDEEFF...",
  "signing_key_type": "ed25519",
  "signing_key_added": "2026-04-14",
  "contact_email": "security@google.com",
  "verified": true,
  "verified_date": "2026-04-14",
  "verified_by": "aispec-domain-verify/1.0"
}
```

The `verification_url` must return a document at `https://<domain>/.well-known/aispec-publisher.json` containing the publisher's public signing key. This proves domain ownership — the same model as ACME/Let's Encrypt.

**Well-known document format:**
```json
{
  "aispec_publisher": "google",
  "signing_key_type": "ed25519",
  "signing_key_public": "base64-encoded-public-key",
  "key_added": "2026-04-14",
  "contact": "security@google.com"
}
```

Verification is automated and re-checked monthly. If verification fails on re-check, the publisher is flagged and specs are marked `publisher_unverified` in the index until resolved.

---

## PACKAGE RECORD

Each package has a `PACKAGE.json` at `specs/<publisher>/<package>/PACKAGE.json`.

```json
{
  "publisher": "google",
  "name": "chrome",
  "display_name": "Google Chrome",
  "description": "Google Chrome browser — enterprise deployment",
  "homepage": "https://chromeenterprise.google",
  "categories": ["browser", "productivity"],
  "platforms": ["windows", "macos", "linux"],
  "license": "Proprietary",
  "latest_version": "124.0.6367.82",
  "versions": [
    {
      "version": "124.0.6367.82",
      "spec_file": "124.0.6367.82/chrome_enterprise.aispec",
      "spec_hash": "sha256:AABBCC...",
      "sig_file": "124.0.6367.82/chrome_enterprise.aispec.sig",
      "published": "2026-04-14",
      "min_conformance": "Standard",
      "lifecycle_phases": ["install", "repair", "upgrade", "uninstall"],
      "validation_status": "passed",
      "validation_timestamp": "2026-04-14T10:00:00Z"
    }
  ],
  "deprecated_versions": [],
  "yanked_versions": []
}
```

---

## SUBMISSION PROCESS

### Step 1 — Become a verified publisher

1. Choose your publisher namespace (lowercase, alphanumeric, hyphens). Must match or derive from a domain you own.
2. Generate an Ed25519 signing key pair: `aispec-run --gen-key`
3. Host your public key at `https://<your-domain>/.well-known/aispec-publisher.json`
4. Open a PR adding `specs/<publisher>/PUBLISHER.json`
5. The automated verifier fetches your well-known URL, confirms the key, and marks the PR as `publisher-verified`
6. A human maintainer reviews and merges

Publisher verification is a one-time step. All future spec submissions use the same key.

### Step 2 — Submit a spec

1. Fork the registry repository
2. Create `specs/<publisher>/<package>/<version>/`
3. Add your `.aispec` file — signed with your publisher key
4. Add your `.aispec.sig` detached signature
5. Add or update `PACKAGE.json`
6. Open a PR

### Step 3 — Automated validation

The CI pipeline runs automatically on every PR:

```
aispec-registry-ci/
  ├── [PASS] Spec format validation (aispec-run --validate)
  ├── [PASS] Security model check (no curl|bash, all downloads have HASH)
  ├── [PASS] NETWORK completeness (all URLs in steps listed in ## NETWORK)
  ├── [PASS] Placeholder hash detection (warns on sha256:PLACEHOLDER)
  ├── [PASS] Signature verification (spec signed by declared publisher key)
  ├── [PASS] Publisher key verification (key matches verified PUBLISHER.json)
  ├── [PASS] SBOM presence check (required for Enterprise conformance specs)
  ├── [PASS] Dry run execution (aispec-run --dry-run --silent)
  └── [PASS] Version consistency (VERSION in IDENTITY matches directory name)
```

CI posts results as a PR comment. A spec with any `[FAIL]` items cannot be merged until resolved. `[WARN]` items are flagged but do not block merging.

### Step 4 — Human review

A registry maintainer reviews:
- The spec actually installs the software it claims to install
- The publisher namespace is appropriate for the submitter
- The declared `## NETWORK` entries are consistent with what the software actually contacts
- No obvious malicious intent

Most PRs from verified publishers for well-known software are merged within 24 hours.

### Step 5 — Index update

After merge, an automated job regenerates `index.json` and `index-compact.json`. The CLI can update its local cache with `aispec-run --update-index`.

---

## YANKING AND DEPRECATION

### Yank
A yank removes a version from active use immediately. The spec file is retained in the repository for auditability but is excluded from the index and CLI resolution.

Reasons to yank: security vulnerability in the spec itself, incorrect hash, spec installs wrong software.

Yanked versions appear in `PACKAGE.json` under `yanked_versions` with a reason and date.

```json
"yanked_versions": [
  {
    "version": "123.0.6312.50",
    "yanked_date": "2026-03-15",
    "reason": "Incorrect SHA-256 hash for macOS download — spec would fail hash verification on all macOS installs",
    "yanked_by": "google"
  }
]
```

The CLI warns users who attempt to install a yanked version and requires `--allow-yanked` to proceed.

### Deprecation
A deprecated version still works but the CLI warns users and recommends upgrading. Used for end-of-life software versions.

---

## SECURITY VULNERABILITY PROCESS

If a spec in the registry contains or enables a security vulnerability:

1. Report privately to `security@aispec.org` with details
2. Registry maintainers have 48 hours to acknowledge
3. If the publisher is reachable: notify and allow 7 days to submit a fixed spec
4. If the publisher is unreachable or unresponsive: yank the affected version(s)
5. Publish a security advisory in `governance/SECURITY.md`

Vulnerabilities in the installed software (not the spec) are out of scope — report those to the software vendor directly. The `CVE_CHECK_URL` in `## SBOM` is the mechanism for ongoing CVE monitoring.

---

## REGISTRY API

The REST API wraps the Git repository with CDN caching. It is read-only for consumers. Writes go through Git PRs.

**Base URL**: `https://api.aispec.org/v1`

### Endpoints

#### `GET /specs/{publisher}/{name}`
Returns the latest non-yanked version of a package.

```json
{
  "publisher": "google",
  "name": "chrome",
  "version": "124.0.6367.82",
  "spec_url": "https://registry.aispec.org/specs/google/chrome/124.0.6367.82/chrome_enterprise.aispec",
  "spec_hash": "sha256:AABBCC...",
  "sig_url": "https://registry.aispec.org/specs/google/chrome/124.0.6367.82/chrome_enterprise.aispec.sig",
  "platforms": ["windows", "macos", "linux"],
  "lifecycle_phases": ["install", "repair", "upgrade", "uninstall"],
  "min_conformance": "Standard",
  "publisher_verified": true
}
```

#### `GET /specs/{publisher}/{name}/{version}`
Returns a specific version. Returns 404 if yanked unless `?include_yanked=true`.

#### `GET /specs/{publisher}/{name}/versions`
Returns all available versions for a package, newest first.

```json
{
  "publisher": "google",
  "name": "chrome",
  "versions": [
    { "version": "124.0.6367.82", "published": "2026-04-14", "yanked": false },
    { "version": "123.0.6312.107", "published": "2026-03-20", "yanked": false },
    { "version": "123.0.6312.50", "published": "2026-03-01", "yanked": true, "yank_reason": "Incorrect hash" }
  ]
}
```

#### `GET /search`
Search the index.

Query parameters:
- `q` — keyword search (name, description, publisher)
- `platform` — filter by platform: `windows`, `macos`, `linux`
- `category` — filter by category
- `phases` — comma-separated lifecycle phases required: `install,uninstall`
- `conformance` — minimum conformance level: `basic`, `standard`, `enterprise`
- `page`, `per_page` — pagination

```bash
curl "https://api.aispec.org/v1/search?q=chrome&platform=windows&phases=uninstall"
```

#### `GET /publisher/{name}`
Returns publisher record and all packages.

#### `GET /index`
Returns the full `index.json`. Large — use `/index-compact` for CLI sync.

#### `GET /index-compact`
Returns `index-compact.json` — package names, latest versions, hashes only. Used by `aispec-run --update-index` to sync the local cache.

---

## CLI REGISTRY INTEGRATION

The following `aispec-run` commands interact with the registry:

### `aispec-run install <publisher>/<name>`
Resolve the latest version, download and verify the spec, execute install phase.

```bash
aispec-run install google/chrome
aispec-run install google/chrome@124.0.6367.82
aispec-run install google/chrome --phase repair
aispec-run install google/chrome --silent --vars chrome.vars
```

Resolution:
1. Check local index cache (updated daily or on `--update-index`)
2. Fetch spec URL from index
3. Download `.aispec` and `.aispec.sig` to temp location
4. Verify sig against publisher's verified key
5. Verify `SPEC_HASH` in the spec against download
6. Execute

### `aispec-run search <query>`
Search the registry.

```bash
aispec-run search chrome
aispec-run search "browser" --platform windows
aispec-run search vscode --conformance enterprise
```

### `aispec-run info <publisher>/<name>`
Show package details, available versions, platforms, lifecycle phases.

```bash
aispec-run info google/chrome
aispec-run info google/chrome@123.0.6312.107
```

### `aispec-run update-index`
Sync the local index cache from `api.aispec.org`. Runs automatically if cache is older than 24 hours.

```bash
aispec-run update-index
```

### `aispec-run list-installed`
Show all software installed via AISpec on this machine (reads local manifests).

```bash
aispec-run list-installed
aispec-run list-installed --outdated   # show packages with newer registry versions
```

Output:
```
Installed AISpec packages:
  google/chrome           124.0.6367.82    installed 2026-04-14   ✓ current
  microsoft/vscode        1.89.0           installed 2026-04-10   ↑ 1.90.0 available
  nodejs/node             21.7.0           installed 2026-04-01   ✓ current
```

### `aispec-run upgrade`
Upgrade all installed packages with newer versions available.

```bash
aispec-run upgrade
aispec-run upgrade google/chrome
aispec-run upgrade --dry-run
```

### `aispec-run uninstall <publisher>/<name>`
Uninstall a package using its stored manifest.

```bash
aispec-run uninstall google/chrome
aispec-run uninstall google/chrome --silent --force-quit
```

---

## PRIVATE REGISTRY

Organizations can run a private registry for internal specs. The CLI supports multiple registry sources.

### Configuration (`~/.aispec/config`)

```ini
[registry]
primary = https://api.aispec.org/v1
private = https://aispec.corp.example.com/v1
private_token_env = AISPEC_PRIVATE_REGISTRY_TOKEN

[registry.trust]
# Trust publisher keys from private registry without domain verification
# (for internal packages that don't have public domains)
allow_unverified_publishers = corp-internal
```

### Private registry resolution order

1. Private registry (searched first)
2. Public registry (fallback)

Internal packages with `publisher: corp-internal` are resolved from the private registry only and never sent to the public registry.

### Self-hosting

A private registry can be as simple as:
- A Git repository with the same directory structure as the public registry
- A static file server (nginx, S3, GitHub Pages) serving the JSON files
- Optionally: the registry API running as a Docker container

```bash
docker run -p 8080:8080 \
  -v /path/to/registry-repo:/data \
  aispec/registry-server:latest
```

---

## GOVERNANCE

### Maintainers

The registry is maintained by the AISpec open source project. Maintainers are listed in `governance/MAINTAINERS.md`. Any contributor with a sustained track record of quality submissions and reviews may be nominated as a maintainer.

No single company controls the registry. Maintainers from the same organization cannot exceed one-third of the total maintainer count.

### Forking

The registry is CC0. Anyone can fork it. If the main registry ever becomes captured by a single commercial interest, the community can fork the full history and continue independently. The spec files themselves remain valid regardless of which registry hosts them.

### Publisher namespace disputes

If two parties claim the same publisher namespace:
1. The domain-verified party takes precedence
2. If both are domain-verified (e.g. `google` claimed by both google.com and google.co.uk), maintainers resolve based on which domain is the primary brand identity
3. Decisions are documented in the PR history

### Removal policy

A spec is removed (not just yanked) only if:
- It is confirmed malicious
- The publisher requests permanent removal AND no users have it installed (checked via manifest-based uninstall still needing the spec)
- A court order requires it

Yanked versions are never fully deleted — the file remains in git history. Only the index entry is removed.

---

## ROADMAP

| Milestone | Description |
|---|---|
| **v0.1** | GitHub repo structure, submission process, CI validation pipeline, manual publisher verification |
| **v0.2** | Automated domain verification, registry API (read-only), CLI `install`/`search`/`info` commands |
| **v0.3** | `list-installed`, `upgrade`, `uninstall` via registry, private registry support |
| **v1.0** | Stable API, conformance test suite published, 100+ verified publishers, 500+ packages |
| **v1.1** | Vulnerability advisory database, automated CVE cross-reference against SBOM entries |
| **v2.0** | Federation — multiple root registries with cross-registry resolution |
