# Safeguards And Failure Modes

Known ways this can go wrong:
- Models fabricate abstracts or silently summarize snippets instead of retrieving verbatim abstracts.
- A prompt tuned for recall pulls in broad but irrelevant literatures and pollutes the include pile.
- Missing abstracts get treated as negative evidence instead of uncertainty.
- Schema drift develops between the live SQLite DB and the bootstrap code.
- Search logging is too loose to satisfy PRISMA-S or to reproduce a run.
- PDF parsing quality varies by parser; extraction success must be logged, not assumed.

Guardrails to enforce:
- Never write model-generated abstract text into `records.abstract`.
- Pilot every new prompt/model/source combination before scaling.
- Define sample size, manual review count, and minimum accuracy in config.
- Bias uncertain records to `maybe`.
- Escalate the `maybe` queue only after validating the baseline stage.
- Keep prompts versioned in SQLite and commit state changes only after QA.
