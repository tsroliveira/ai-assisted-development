# When to Use Agents

[← Back to README](../README.md)

Agents are a lever, not a default. The question for every task isn't "can the agent do this" — it
almost always can produce *something* — it's "what happens when the agent gets this wrong, and how
would we find out." That's the axis the decision tree below is built on.

## Agents excel at

- **Boilerplate** — DTOs, request/response wrappers, repository scaffolding, CRUD endpoints that follow
  an existing pattern in the codebase.
- **Test suites** — once the behavior is defined (by a human, or by an existing implementation), agents
  are fast at generating thorough test cases, including edge cases a tired human would skip on the
  fifth test file of the day.
- **Utilities** — formatters, validators, parsers for well-specified formats, date/timezone handling,
  string normalization.
- **Mappers** — field-to-field transformations between systems (e.g. SAP IDoc structures to internal
  domain models), *when the mapping spec is explicit and the output is covered by evals*. See
  [examples/sap-mapper-example.java](../examples/sap-mapper-example.java).

The common thread: the correctness criteria are explicit and checkable, and a wrong output fails loudly
(a test fails, a schema rejects it) rather than silently.

## Never use agents for

- **Sensitive integrations** — anything touching payment settlement, bank reconciliation, or systems
  where a wrong value posts money instead of failing a test. Agents don't have the institutional memory
  of "we tried that in 2022 and it caused a reconciliation break."
- **Security-critical code** — auth, session handling, credential storage, anything in the request path
  before authentication. The failure mode isn't a bug ticket, it's an incident.
- **New architectures** — decisions with a multi-year blast radius (how services communicate, what the
  source of truth is for a given entity) need a human who owns the consequences, not just the code.
- **Silent-failure-prone domains** — code where a plausible-but-wrong value passes every existing test
  because the test suite doesn't know the domain rule yet. This is precisely where agents are most
  dangerous, because the output *looks* fine.

## Decision tree

1. **If the agent gets this wrong, does it fail loudly (build/test/schema) or silently (bad data,
   wrong money, wrong shipment)?**
   - Loudly → agent is a reasonable default candidate.
   - Silently → require an eval that makes it loud, or keep it manual.
2. **Is there an existing pattern in the codebase the agent can extend, or is this a new design?**
   - Extending → good agent fit.
   - New design → human designs the shape first; agent can implement against that shape.
3. **What's the blast radius of a wrong deploy?**
   - Contained to one service/one country → agent + review is fine.
   - Cross-system (e.g. touches SAP integration layers feeding multiple downstream consumers) → treat
     as sensitive regardless of how mechanical the change looks.
4. **Can we write an eval for the specific thing that would make this wrong?**
   - Yes → write the eval first, then let the agent iterate against it.
   - No → that's a signal the domain isn't understood well enough yet for agent delegation; a human
     should do the first pass.

## Real example: SAP LATAM field mappers

Field mappers between SAP IDoc structures and internal domain models are a recurring case in
[examples/sap-mapper-example.java](../examples/sap-mapper-example.java). They look mechanical — map
field A to field B — which makes them tempting to fully delegate. In practice they're a partial-fit:

- The *happy path* mapping (field exists, well-formed, in range) is a good agent task.
- The *edge cases* (field present but empty string vs. absent, country-specific date formats, values
  that are valid SAP but invalid downstream) are where agents historically missed cases — see the eval
  suite in [examples/eval-validation-example.py](../examples/eval-validation-example.py) for the
  specific cases that were added after review caught the gaps.

The pattern that emerged: let the agent draft the mapper, then require an eval suite built from real
production data samples (with sensitive values redacted) before it can merge. See
[test-strategy.md](test-strategy.md) for how those evals plug into CI.
