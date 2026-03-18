# Literature Review Framework

A generic, config-driven literature review package for coding agents. The framework is designed for end-to-end review workflows with explicit safeguards: versioned search strategies, versioned review rules, trial sampling, manual QA, conservative handling of ambiguity, PDF artifact tracking, and parser pluggability.

## What This Package Does
- Stores literature records, identifiers, search runs, review runs, rule versions, QA checks, taxonomies, PDFs, and parser outputs in SQLite.
- Separates search, screening, QA, commit, and PDF parsing into auditable steps.
- Uses a `TOML` config to select sources, stages, models, parser backends, and thresholds.
- Supports LiteLLM-compatible model routing while still allowing a local `mock` provider for safe workflow iteration.
- Ships a repo-local skill that teaches the process and pushes agents toward PRISMA-compatible, QA-gated execution.

## Safety Model
The framework is intentionally not “fire and forget.”

Defaults:
- Pilot sample first.
- Human QA before commit.
- Uncertain or abstract-free records bias to `maybe`.
- Model-generated summaries must never overwrite the canonical abstract.
- Stronger models or multi-model voting are escalation tools for the `maybe` queue, not the default first pass.

## Layout
- `pyproject.toml`: local package metadata and CLI entrypoint.
- `review.example.toml`: generic config template.
- `rules/`: versionable prompt files referenced by config and registered into SQLite.
- `src/literature_review/`: package code.
- `skills/systematic-review/`: repo-local skill for Codex/Claude Code.
- `examples/unicellular_learning/`: optional worked example material.

## Database Model
Core tables:
- `records`: bibliographic record plus current state fields.
- `record_identifiers`: DOI, PMID, Semantic Scholar ID, OpenAlex ID, and future namespaces.
- `search_query_versions`, `search_runs`, `search_run_records`: PRISMA-S style search provenance.
- `rule_sets`, `rule_versions`: versioned screening/review instructions.
- `review_runs`, `review_run_records`, `review_decisions`: immutable decision history.
- `manual_labels`, `qa_checks`: manual validation and pass/fail evidence.
- `taxonomy_schemes`, `taxonomy_terms`, `record_taxonomy`: generic ontology/coding support.
- `artifacts`, `parser_runs`: PDF storage metadata and extraction logs.
- `studies`, `study_record_links`: support for grouping multiple reports under one study.

## Quickstart
From the repo root:

```bash
uv run --project literature_review literature-review init-db --config literature_review/review.example.toml
uv run --project literature_review literature-review ingest-manual \
  --config literature_review/review.example.toml \
  --file literature_review/examples/unicellular_learning/sample_records.jsonl
uv run --project literature_review literature-review sample-review \
  --config literature_review/review.example.toml \
  --stage title_abstract \
  --seed 7
```

Take the `run_id` from the JSON output, then perform QA:

```bash
uv run --project literature_review literature-review qa-import-labels \
  --config literature_review/review.example.toml \
  --run-id <RUN_ID> \
  --labels literature_review/examples/unicellular_learning/sample_labels.jsonl \
  --reviewer human

uv run --project literature_review literature-review qa-evaluate \
  --config literature_review/review.example.toml \
  --run-id <RUN_ID> \
  --min-accuracy 0.9

uv run --project literature_review literature-review commit-run \
  --config literature_review/review.example.toml \
  --run-id <RUN_ID>
```

## Search And Source Adapters
Built-in source adapters:
- `manual`: JSONL or CSV import.
- `pubmed`: NCBI E-utilities search plus metadata hydration.
- `semantic_scholar`: Graph API search.
- `crossref`: bibliographic search.
- `openalex`: broad scholarly search and abstract reconstruction from inverted index when available.

To add a source:
1. Add a module under `src/literature_review/sources/` implementing `SourceAdapter`.
2. Register it in `src/literature_review/sources/__init__.py`.
3. Add a `[[sources]]` block in config.
4. Document any rate limits, missing fields, and failure modes.

## Review Stages And QA
Each stage is configured independently:
- `rule_set` and `rule_version`
- `rule_file`
- `cohort_sql`
- `batch_size`
- `sample_size`
- `review_limit`
- `missing_abstract_policy`
- `uncertain_decision`
- `qa_sample_size`
- `min_accuracy`
- model provider + model parameters

Recommended process:
1. Run a pilot sample.
2. Manually label at least the configured QA subset.
3. Evaluate accuracy.
4. Tune prompt/model/search criteria if needed.
5. Only then run the broader cohort.

## PDF Handling
This package treats PDFs as filesystem artifacts with DB metadata.

Current parser adapters:
- `pypdf`: baseline local text extraction.
- `opendataloader_pdf`: external-wrapper slot for the OpenDataLoader parser.
- `landingai_ade`: external integration slot for LandingAI ADE.

Example parse command:

```bash
uv run --project literature_review --extra pdf literature-review parse-pdf \
  --config literature_review/review.example.toml \
  --parser pypdf \
  --file /absolute/path/to/paper.pdf \
  --record-id 1
```

## Optional Example Material
`examples/unicellular_learning/` is a worked example, not a built-in first profile. It includes:
- taxonomy seed JSON,
- sample manual records,
- sample manual QA labels,
- an example config.

## What We Learned From The Existing Repo
The framework bakes in several lessons from the review notes already in this repo:
- LLM-based abstract recovery can fabricate summaries and must not overwrite source-of-truth metadata.
- A permissive first-pass screening prompt can create noisy include piles that later need expensive re-triage.
- The live database often evolves faster than the bootstrap code unless migrations and docs are treated as first-class artifacts.
- Search/query provenance has to be explicit if the review is meant to be reproducible.
- PDF extraction quality must be logged per parser run rather than assumed.

## Methodology References
- PRISMA 2020: https://www.prisma-statement.org/prisma-2020
- PRISMA-S: https://www.prisma-statement.org/prisma-search
- Cochrane Handbook Chapter 4: https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-04
- Cochrane Handbook Chapter 5: https://training.cochrane.org/handbook/current/chapter-05
- LiteLLM OpenRouter docs: https://docs.litellm.ai/docs/providers/openrouter
- OpenRouter quickstart: https://openrouter.ai/docs/quickstart
- LandingAI ADE overview: https://docs.landing.ai/ade/ade-sf-overview
- OpenDataLoader PDF: https://github.com/opendataloader-project/opendataloader-pdf
