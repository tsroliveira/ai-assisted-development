# AI-Assisted Development Patterns

Production patterns for using AI coding agents (Claude Code, GitHub Copilot) at scale — with guardrails,
evals, and code review checklists that hold up when the agent is generating roughly 70% of the code
in a codebase.

This is not a pitch for "AI-first development." It's a record of what breaks when you let agents write
production code unsupervised, and the specific mechanisms — review checklists, static analysis gates,
domain evals — that keep that code safe to ship.

## Why this exists

Agents are good at writing code that *looks* correct. They are not good at knowing which parts of a
codebase are load-bearing, which edge cases a bank's file format silently depends on, or which null
value means "not yet processed" versus "will never exist." The patterns here exist to catch that gap
before it reaches production, not to slow the agent down for its own sake.

## Contents

- [patterns/when-to-use-agents.md](patterns/when-to-use-agents.md) — what to delegate to an agent, what
  to keep manual, and the risk-based decision tree we use to draw that line.
- [patterns/code-review-checklist.md](patterns/code-review-checklist.md) — what a human reviewer checks
  on every agent-generated PR, with a focus on null safety, edge cases, and data mappings.
- [patterns/test-strategy.md](patterns/test-strategy.md) — how evals and static analysis validate agent
  output before it can merge, and what CI/CD gates block a bad change from landing.

Supporting material:

- [examples/](examples/) — an annotated agent-generated SAP field mapper and the eval suite that
  validates it.
- [guardrails/sonarqube-gates.yaml](guardrails/sonarqube-gates.yaml) — the quality gate configuration
  that blocks merge when agent-generated code doesn't meet the bar.

## Results

2M+ automated transactions in production. Zero eval-related errors in 6 months.

That second number is the one that matters. It doesn't mean the agent stopped making mistakes — it
means the eval suite kept catching them before they shipped.

## Status

Active. These patterns run in production systems serving 4+ countries.
