# Test Strategy — Validating Agent Output

[← Back to README](../README.md)

The premise here: an agent's own test suite is not sufficient evidence that its code is correct, because
the agent wrote both. Validation has to come from something the agent didn't author, or didn't fully
control — static analysis rules set independently, and domain evals built from real data.

## How evals validate agent output before merge

An eval, in this context, is a test case built from real (redacted) production data, targeting a
specific domain rule the agent's own tests wouldn't know to check. The workflow:

1. Agent drafts the implementation and its own unit tests.
2. A human (or a second agent pass, prompted specifically to find gaps rather than confirm the first
   pass) adds eval cases sourced from real production samples — including the malformed and
   edge-case ones, not just clean examples.
3. CI runs both suites. The agent's own tests validate the implementation is internally consistent;
   the eval suite validates it against reality.
4. A failing eval blocks merge regardless of how the agent's own tests look.

See [eval-validation-example.py](../examples/eval-validation-example.py) for a concrete eval suite
against a SAP mapper, including the Bradesco/Caixa bank format cases that were added after a production
near-miss.

## SonarQube static analysis integration

Static analysis runs on every PR, agent-authored or not, but the thresholds are enforced without
exception on agent-authored diffs — a human author can occasionally justify an inline suppression in
review; an agent-authored suppression gets scrutinized as a possible attempt to route around a real
issue rather than accepted at face value.

Gate configuration lives in [guardrails/sonarqube-gates.yaml](../guardrails/sonarqube-gates.yaml).
Highlights:

- Null-dereference and resource-leak rules are set to **blocker**, not warning — these are exactly the
  class of bug agents introduce when a happy-path implementation compiles cleanly.
- New-code coverage threshold is higher than the legacy baseline, since agent-authored code has no
  excuse for skipping test generation.
- Security hotspots require explicit human review sign-off; they cannot be auto-dismissed.

## Custom evals for domain-specific code

Generic static analysis catches null derefs and code smells; it doesn't know that a SAP mapper should
never coerce an absent field to a zero value, or that a bank reconciliation amount needs a specific
rounding mode. Those rules live in hand-written evals, organized by domain:

- **SAP mapper evals** — field-by-field assertions against real (redacted) IDoc/flat-file samples,
  covering present/absent/empty-string distinctions explicitly.
- **Financial data evals** — rounding mode, currency precision, and sign-handling assertions per bank
  format, since each bank's file spec handles these slightly differently.

New domain evals get added reactively — every production near-miss becomes a new eval case, not just a
fix, so the same class of gap can't reappear in the next mapper the agent writes.

## CI/CD gates that block merge on failures

Merge is blocked if any of the following fail:

- Agent-authored unit tests.
- Domain eval suite for the touched module.
- SonarQube quality gate (see [guardrails/sonarqube-gates.yaml](../guardrails/sonarqube-gates.yaml)).
- Contract/schema validation against the downstream system's expected format, where one exists.

None of these gates are overridable by re-running CI or merging with admin privileges on agent-authored
PRs — if a gate is wrong, the fix is to change the gate deliberately, not to bypass it for one PR.

## Results

The eval suite has caught hallucinated field mappings (plausible-looking field names that don't exist
in the actual SAP structure), silently-wrong null defaults, and rounding-mode mismatches — all before
they reached production. Over the last 6 months, zero eval-related errors have reached production
across 2M+ automated transactions; every incident-class bug in that window was caught by an eval or
static analysis gate before merge.
