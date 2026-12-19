<div align="center">
  <a href="https://www.nyami.cc">
    <img src="https://www.nyami.cc/opengraph-image" alt="Nyami — Python Protection" width="100%" />
  </a>

  <br />
  <br />

  # Nyami — Python protection built for shipped software

  **Compile, encrypt, transform, and harden Python releases in one pipeline.**

  [![Website](https://img.shields.io/badge/Website-nyami.cc-7c3aed?style=for-the-badge)](https://www.nyami.cc)
  [![Documentation](https://img.shields.io/badge/Docs-Quickstart-1f6feb?style=for-the-badge)](https://www.nyami.cc/docs/quickstart)
  [![Discord](https://img.shields.io/badge/Discord-Join_community-5865F2?style=for-the-badge&logo=discord&logoColor=white)](https://discord.nyami.cc)

  [**Start free →**](https://www.nyami.cc/auth/register) · [How it works](https://www.nyami.cc/how-it-works) · [Pricing](https://www.nyami.cc/pricing) · [Documentation](https://www.nyami.cc/docs/quickstart)
</div>

---

This repository contains **public Nyami test artifacts**. They exist so developers and security researchers can inspect current protection output with their own tooling before deciding whether Nyami is suitable for their software.

> Nyami is not an open-source obfuscator. The service, dashboard, and API are available at [nyami.cc](https://www.nyami.cc). This repository is for transparent testing and release-output examples.

## What Nyami does

Nyami protects distributed Python software through a multi-stage pipeline designed for commercial applications, desktop tools, bots, plugins, and self-hosted products.

| Area | Included capabilities |
|---|---|
| **Code transformation** | Bytecode encryption, string encryption, function and variable transformation, control-flow flattening, and polymorphic builds |
| **Runtime defense** | Integrity checks, anti-tamper controls, configurable anti-debugging, and anti-monkey-patching defenses |
| **Distribution controls** | Optional HWID binding, time-limited execution, version controls, and public API preservation |
| **Build workflow** | Dashboard, HTTP API, CI/CD integration, PyInstaller support, and PYTOC compilation workflows |

Nyami supports Python targets from **3.10 through 3.14**. Every plan uses the same protection pipeline; API plans additionally enable external API keys for automated release workflows.

## Repository contents

| File | Purpose |
|---|---|
| [`obf-test.py`](./obf-test.py) | Current standard protected Python test artifact (CPython 3.14, Windows x64) |
| [`obf-test-pytoc.py`](./obf-test-pytoc.py) | PYTOC-oriented protected test artifact (CPython 3.14, Windows x64) |

Published hashes and a testing checklist are at [www.nyami.cc/proof](https://www.nyami.cc/proof).

These files are intentionally committed as artifacts. They are not meant to be edited, executed blindly, or used as application templates.

## Testing methodology

If you evaluate a Nyami output file, test it like an engineer—not by trusting screenshots or marketing language.

1. Clone this repository or download the current artifact.
2. Record the artifact commit SHA and its file hash.
3. Use the Python version targeted by the artifact.
4. Run only in an isolated VM, container, or non-production test environment.
5. Use analysis tools you already trust and document their versions, commands, output, and limitations.
6. Compare the results against a representative unprotected baseline when available.
7. Report reproducible findings through the community or responsible-disclosure channel.

```bash
git clone https://github.com/ProjectNyami/Nyami.git
cd Nyami

# Inspect an artifact before executing anything.
sha256sum obf-test.py obf-test-pytoc.py
```

## What to evaluate

A meaningful review should answer practical release questions:

- Can the protected artifact still run correctly in the intended environment?
- Are strings, business logic, and implementation details materially harder to recover than the baseline?
- Does the artifact resist the specific analysis workflow you care about?
- Does packaging with PyInstaller or a compiled distribution still behave correctly?
- What startup time, runtime overhead, output size, and compatibility trade-offs occur?
- Which runtime defenses are appropriate for your product without creating unacceptable compatibility friction?

## What Nyami does not claim

No client-side protection makes code impossible to recover. Any program that runs on a customer-controlled machine can be observed by a determined, capable attacker.

Nyami is designed to increase the time, expertise, and cost required to inspect, modify, decompile, or redistribute protected Python software. It should be one part of a broader release-security model that includes server-side enforcement where possible, secure secret handling, signed releases, licensing, monitoring, and regular updates.

## Start with a real build

You do not need to commit proprietary code to GitHub to test Nyami.

1. [Create an account](https://www.nyami.cc/auth/register) and confirm your email (or sign in with Discord) to receive five free build credits with no card required.
2. Upload a representative `.py` file through the dashboard.
3. Choose the target Python version and a protection preset.
4. Download the completed artifact and test it in the same environment used for your release.
5. Use the [quickstart](https://www.nyami.cc/docs/quickstart) or [Discord](https://discord.nyami.cc) if your project has packaging or compatibility requirements.

<div align="center">
  <a href="https://www.nyami.cc/auth/register">
    <img alt="Test Nyami free" src="https://img.shields.io/badge/TEST_NYAMI_FREE-5_BUILD_TOKENS-7c3aed?style=for-the-badge" />
  </a>
</div>

## CI/CD integration

Nyami can be integrated into a release pipeline through its HTTP API:

```text
Build source
    │
    ├──► Run tests and linting
    │
    ├──► Submit selected Python file to Nyami API
    │
    ├──► Poll build job until completed
    │
    ├──► Download the time-limited signed artifact URL
    │
    ├──► Package, sign, and test the final release
    │
    └──► Publish release artifact
```

Keep API keys in your CI secret store. Never commit an API key to a repository, include it in a client-side application, or put it in a query string. See the [API quickstart](https://www.nyami.cc/docs/quickstart) for request formats, target versions, settings, concurrency, and rate limits.

## Responsible use

Nyami is for software you own or are authorized to distribute. It is not intended for malware, credential theft, unauthorized account access, fraud, malicious persistence, or evasion of third-party security controls.

Security research on these public artifacts is welcome when it is lawful, scoped to Nyami-owned test files, and reported responsibly. Do not submit production customer code, credentials, personally identifiable information, or exploit payloads through public issues.

## Community

Need help protecting a legitimate Python release, testing a difficult PyInstaller build, or reporting a reproducible compatibility issue?

<div align="center">

[![Join Nyami Discord](https://img.shields.io/badge/Join_the_Nyami_Discord-discord.nyami.cc-5865F2?style=for-the-badge&logo=discord&logoColor=white)](https://discord.nyami.cc)

[Website](https://www.nyami.cc) · [Features](https://www.nyami.cc/features) · [How it works](https://www.nyami.cc/how-it-works) · [Pricing](https://www.nyami.cc/pricing) · [Docs](https://www.nyami.cc/docs/quickstart)

</div>
