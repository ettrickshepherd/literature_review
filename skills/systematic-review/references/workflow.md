# Workflow

Use this sequence unless the user explicitly wants to deviate:

1. Define the question and scope.
2. Draft inclusion/exclusion criteria.
3. Draft search term buckets and source list.
4. Fill `review.example.toml` or a project-specific copy.
5. Run `init-db` to create the audit store and register rule versions.
6. Ingest a small manual fixture or run a search adapter.
7. Run `sample-review` on a small random sample.
8. Collect manual labels and run `qa-evaluate`.
9. Only after the pilot passes, run a broader review stage.
10. Fetch PDFs for included or maybe records, parse them, and continue full-text review/coding.
11. Export PRISMA/PRISMA-S reporting from the stored runs and query versions.

When the user asks to add a new source or parser:
- Implement a new adapter under `src/literature_review/sources/` or `src/literature_review/parsers/`.
- Register it in the local `__init__.py` registry.
- Add a config block.
- Add a short README note showing how it is configured and where its limitations are.
