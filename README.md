# AWS Workbench

Personal AWS, Data & AI Engineering Toolkit — **Build once. Reuse everywhere. Improve continuously.**

---

## Overview

AWS Workbench is a personal engineering repository for turning real-world AWS work into reusable tools, automation, and patterns.

> When a familiar engineering task appears, check AWS Workbench before solving it from scratch.

If a reusable solution already exists, use it. If it doesn't, build it, generalize it, and add it to the workbench. The repository grows through actual engineering experience rather than through a predefined collection of artificial examples.

---

## Installation

**Prerequisites**

- Python 3.13 or higher
- AWS CLI installed and configured with profiles or SSO (`aws configure sso`)

**Steps**

```bash
git clone https://github.com/sanikamal/aws-workbench.git
cd aws-workbench
```

Create and activate a virtual environment:

```bash
# Linux / macOS
python3 -m venv .venv
source .venv/bin/activate

# Windows (PowerShell)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Windows (CMD)
python -m venv .venv
.\.venv\Scripts\activate.bat
```

Install in editable mode. This registers all CLI commands into the active environment:

```bash
pip install -e .
```

Install development dependencies (pytest, ruff) if needed:

```bash
pip install -e ".[dev]"
```

---

## Commands

All commands are interactive — they prompt for accounts, regions, and options at runtime. No flags are required.

### `aws-workbench` / `workbench`

Launches the interactive hub menu for browsing and running any available tool. `workbench` is an alias for the same entry point.

```bash
aws-workbench
# or
workbench
```

```
============================================================
Welcome to AWS Workbench
============================================================
  Personal AWS, Data & AI Engineering Toolkit

Available Tools:
  1. S3 Cross-Account Copy            (s3-copy)
  2. Lambda Layer Builder & Manager   (lambda-layer)
  3. Bedrock Guardrail Copier         (bedrock-guardrail-copy)
  0. Exit

Select a tool to launch:
```

---

### `s3-copy`

Interactively copies S3 objects or prefixes between AWS accounts and regions.

```bash
s3-copy
```

The tool walks through selecting a source account and bucket, choosing objects (all, by prefix, or individually), selecting a destination account and bucket (with optional auto-creation), and confirming before transfer begins. It streams data locally to avoid cross-account IAM role complexity.

---

### `lambda-layer`

Builds, modifies, and prunes Python Lambda Layers using isolated AWS CodeBuild environments.

```bash
lambda-layer
```

The hub menu offers three operations:

- **Build & Publish New Layer** — enter a layer name, specify packages (manually or via `requirements.txt`), select a Python runtime (`python3.10`–`python3.14`) and architecture (`x86_64` / `arm64`), and choose a target account and region. The tool creates a temporary S3 bucket, provisions a CodeBuild service role, runs the build, publishes the layer, then cleans up all temporary resources.

- **Modify / Upgrade Existing Layer** — select a layer, inspect its current packages from `.dist-info/METADATA`, add or upgrade packages, remove packages, then build and publish a new version.

- **Delete / Prune Layer Versions** — delete all versions of a layer, prune old versions while keeping the latest, or delete a specific version number.

---

### `bedrock-guardrail-copy`

Copies or updates Amazon Bedrock Guardrails across AWS accounts and regions.

```bash
bedrock-guardrail-copy
```

The tool selects source and destination accounts and regions, picks the guardrail and version (`DRAFT` or a published version number), handles name collisions (update existing or create with a new name), optionally publishes a numbered version in the destination account after copying, and shows a full summary before confirming. All policy types are translated: Topic Policies, Content Policies, Word Policies, Sensitive Info/PII, Custom Regex, and Contextual Grounding Policies.

### `bedrock-agent-cache`

Enables or disables prompt caching on an Amazon Bedrock Agent (Classic).

```bash
bedrock-agent-cache
```

The tool selects an account and region, lists available Bedrock Agents, prompts you to choose one, then asks whether to enable or disable prompt caching. Enable sets the ORCHESTRATION prompt override with `additionalModelRequestFields: {"cache_control": {"type": "ephemeral"}}` — the correct method for Claude models via Bedrock Agents Classic (cachePoint inside basePromptTemplate is not supported by the Agents API). Disable reverts to an empty `promptConfigurations` list (default behavior). Both paths call `prepare_agent` and poll until the agent reaches `PREPARED` status.

---

## Repository Structure

```
aws-workbench/
├── README.md
├── pyproject.toml
├── requirements.txt
├── .gitignore
├── .editorconfig
│
├── core/                       # Shared auth and session utilities
│   ├── __init__.py
│   ├── aws_auth.py
│   ├── aws_profiles.py
│   └── aws_session.py
│
├── aws/                        # AWS domain modules
│   ├── s3/
│   │   ├── buckets.py
│   │   ├── copy.py
│   │   └── objects.py
│   ├── lambda_layer/
│   │   ├── builder.py
│   │   ├── codebuild.py
│   │   ├── inspector.py
│   │   ├── manager.py
│   │   ├── models.py
│   │   └── publisher.py
│   └── bedrock/
│       ├── guardrail.py
│       └── agent_cache.py
│
├── cli/                        # CLI entry points
│   ├── main.py                 # aws-workbench / workbench hub
│   ├── s3_copy.py              # s3-copy
│   ├── lambda_layer.py         # lambda-layer
│   ├── bedrock_guardrail.py    # bedrock-guardrail-copy
│   └── bedrock_agent_cache.py  # bedrock-agent-cache
│
└── config/
    └── accounts.example.yaml
```

---

## Core Philosophy

AWS Workbench follows a **real-work-first** development model.

```
Real Project
     │
     ▼
New Engineering Task
     │
     ▼
Check AWS Workbench
     │
     ├───────────────┐
     │               │
    Found          Not Found
     │               │
     ▼               ▼
   Reuse          Build
     │               │
     │               ▼
     │          Test & Refine
     │               │
     │               ▼
     │          Generalize
     │               │
     └───────┬───────┘
             ▼
      Add to Workbench
             │
             ▼
       Reuse in Future
```

---

## AWS Account & Region Management

Multi-account and multi-region support is built into the foundation. Every tool follows this flow:

```
Select Profile / Account
          │
          ▼
     Validate Account (STS)
          │
          ▼
     Select Region
          │
          ▼
    Create Boto3 Session
          │
          ▼
    Run Workbench Tool
```

---

## Current Status & Roadmap

### Phase 1 — Foundation & AWS Utilities

- [x] AWS profile selection & multi-account authentication (`core/`)
- [x] Interactive CLI convention & unified hub (`aws-workbench`)
- [x] S3 Cross-Account object copy (`s3-copy`)
- [x] Lambda Layer CodeBuild builder & manager (`lambda-layer`)
- [x] Bedrock Guardrail cross-account/region copier (`bedrock-guardrail-copy`)
- [x] Bedrock Agent prompt cache enable/disable (`bedrock-agent-cache`)

### Phase 2 — Data Engineering (Planned)

- [ ] S3 data utilities
- [ ] AWS Glue catalog & ETL templates
- [ ] Amazon Athena query automation

### Phase 3 — Machine Learning (Planned)

- [ ] SageMaker processing & training utilities
- [ ] SageMaker endpoint deployment & pipeline templates

### Phase 4 — AI & Generative AI (Planned)

- [ ] Bedrock Agent & Knowledge Base automation
- [ ] AgentCore deployment templates

---

## Security

Never commit credentials or secrets to this repository.

- Do not commit AWS access keys, secret keys, session tokens, API keys, passwords, or any private credentials.
- All tools rely on the standard AWS credential chain: CLI profiles, IAM roles, STS AssumeRole, or IAM Identity Center (`aws sso login`).
- Local configuration files that may contain account-specific details (e.g. `config/accounts.yaml`) are excluded via `.gitignore`. Only `config/accounts.example.yaml` is committed.
- Temporary build artifacts (S3 buckets, local cache files) are cleaned up automatically on completion.

---

## Contributing

This is a personal engineering workbench. New utilities are added when real engineering work demonstrates a need for reuse.

A utility belongs here when it:

- Solves a recurring engineering problem
- Is useful across multiple projects
- Can be generalized without customer-specific logic
- Reduces repetitive manual work

---

## License

Personal Engineering Toolkit — built for reusability and continuous improvement.
