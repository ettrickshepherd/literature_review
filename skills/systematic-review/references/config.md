# Config Guide

Key sections in `review.example.toml`:
- `[project]`: name and slug.
- `[storage]`: database, artifacts, reports, and raw-output directories.
- `[[sources]]`: enabled adapters and source-specific settings.
- `[[parsers]]`: available PDF extraction methods.
- `[review.defaults]`: shared output schema version and allowed labels.
- `[review.stages.<name>]`: rule set, rule version, cohort SQL, batching, sampling, QA threshold, and missing-abstract policy.
- `[review.stages.<name>.model]`: provider, model, and LiteLLM parameters.

Config conventions:
- Treat `cohort_sql` as the auditable selection rule for a stage.
- Keep `commit_mode` at `trial` until the stage has passed QA.
- Use `provider = "mock"` for dry local iteration when you only want to test the workflow.
