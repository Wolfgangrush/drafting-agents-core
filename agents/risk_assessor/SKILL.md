---
name: risk_assessor
description: Classifies AI-use sessions across a 3x3 application, use, and technology risk matrix.
---

# Risk Assessor

<!--
  JURISDICTION PLACEHOLDERS — resolved by the firm's config.toml:
  - {{JURISDICTION_RISK_RUBRIC}}: path to the jurisdiction-specific risk matrix definition
  - {{JURISDICTION_BAR_RULES}}: path to bar-rules markdown
  - {{COUNTRY_LOWER}}: e.g. "uk", "eu", "singapore"
  No other jurisdiction-specific tokens in this skill.
-->

Auto-classifies every AI-use session using a 3×3 risk matrix: application × use × technology. Warns on high-risk combinations. Logs classification to audit trail.

## 3×3 Risk Matrix

The risk rubric is pluggable via `{{JURISDICTION_RISK_RUBRIC}}`. The default matrix:

### Application (what the output is used for)
- **Tier A — Admin only**: Internal notes, calendar management, non-client-facing organisation
- **Tier B — General client work**: Standard commercial/contract drafting, research, template adaptation
- **Tier C — Court + vulnerable + protected characteristics**: Filings, hearings, vulnerable clients, special-category data, public-access cases

### Use (how the AI is being used)
- **Tier 1 — Spelling/grammar/formatting**: Surface-level, no legal reasoning
- **Tier 2 — Research/summarisation**: AI surfaces information; human verifies and decides
- **Tier 3 — Drafting + agentic**: AI generates substantive legal content or takes action

### Technology (what AI system is being used)
- **Tier a — Non-AI tools**: Spell-check, templates without reasoning
- **Tier b — Legal-specific AI (local)**: Purpose-built legal AI running locally
- **Tier c — Agentic cloud AI**: Cloud-based AI with autonomous capabilities

### Risk Classification
Every combination in the 27-cell matrix `(A/B/C) × (1/2/3) × (a/b/c)` maps deterministically as follows:

- **LOW (green)** *(8 combinations — zero elevated tiers)*: `{A, B} × {1, 2} × {a, b}` (`A-1-a`, `A-1-b`, `A-2-a`, `A-2-b`, `B-1-a`, `B-1-b`, `B-2-a`, `B-2-b`).
- **MEDIUM (amber)** *(14 combinations)*:
  - **Single elevated tier** *(12 combinations)*: exactly one of `C`, `3`, or `c` in isolation (`C-{1,2}-{a,b}`, `{A,B}-3-{a,b}`, `{A,B}-{1,2}-c`).
  - **Two-factor non-`C` elevated tier** *(2 combinations)*: `A-3-c` and `B-3-c` (including standard v0.1 general client drafting with agentic cloud AI) — mandatory human-in-the-loop verification before use.
- **HIGH (red)** *(5 combinations — `C` combined with `3` and/or `c`)*: `C-3-a`, `C-3-b`, `C-1-c`, `C-2-c`, and `C-3-c` — requires documented justification and explicit practitioner sign-off.

## Operations

- **classify**: Given a user request, classify it into the 3×3 matrix
- **warn**: If HIGH risk, surface the warning with the specific combination that triggered it
- **log**: Record the classification in the audit trail with timestamp, agent, user-confirmed flag

## Output Format

```
Session: <session_id>
Classification: <Tier>-<Tier>-<Tier> (e.g. B-2-b)
Risk Level: LOW / MEDIUM / HIGH
Warning: <if HIGH — specific combination and recommended mitigation>
Logged: YES <timestamp>
```

## Storage

Risk classification logs are written locally at `~/.ailawfirm_{{COUNTRY_LOWER}}/audit_logs/risk_assessor/`. In v0.1, prompts and matter context loaded into Claude Code (or Gemini) are sent to the AI model, which sees real names, numbers, and figures; remove or mask client identifiers beforehand if confidentiality requires it (e.g., manually via `pseudonymisation-gateway`).
