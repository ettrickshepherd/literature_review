from __future__ import annotations

import argparse
from dataclasses import asdict
from pathlib import Path
import urllib.request

from literature_review.config import AppConfig, ensure_storage, load_config
from literature_review.db import Database
from literature_review.parsers import get_parser_adapter
from literature_review.qa import import_labels
from literature_review.review import ReviewError, run_review
from literature_review.sources import get_source_adapter
from literature_review.taxonomy import seed_taxonomy_file
from literature_review.util import compact_json, ensure_directory, sha256_file, stable_json


def _open_db(config_path: str | Path) -> tuple[AppConfig, Database]:
    config = load_config(config_path)
    ensure_storage(config)
    database = Database(config.storage.database_path)
    database.initialize()
    return config, database


def _add_config_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--config", default="review.example.toml", help="Path to review TOML config")


def cmd_init_db(args: argparse.Namespace) -> int:
    config, database = _open_db(args.config)
    try:
        database.bootstrap_from_config(config)
        print(f"Initialized database at {config.storage.database_path}")
        return 0
    finally:
        database.close()


def cmd_register_rules(args: argparse.Namespace) -> int:
    config, database = _open_db(args.config)
    try:
        database.bootstrap_from_config(config)
        print(f"Registered {len(config.stages)} stage rule sets")
        return 0
    finally:
        database.close()


def cmd_seed_taxonomy(args: argparse.Namespace) -> int:
    config, database = _open_db(args.config)
    try:
        seed_taxonomy_file(database, Path(args.file).resolve())
        print(f"Seeded taxonomy from {Path(args.file).resolve()}")
        return 0
    finally:
        database.close()


def cmd_ingest_manual(args: argparse.Namespace) -> int:
    config, database = _open_db(args.config)
    try:
        source = config.sources[args.source]
        adapter = get_source_adapter(source.type)
        records = adapter.import_file(source, Path(args.file).resolve())
        query_version_id = database.get_or_create_query_version(
            name=args.query_name,
            version=args.query_version,
            source_name=source.name,
            query_text=f"manual import: {args.file}",
            rationale="Manual import file",
        )
        search_run_id = database.create_search_run(
            query_version_id=query_version_id,
            source_name=source.name,
            executed_query=f"manual import: {args.file}",
            config_snapshot=compact_json({"file": str(Path(args.file).resolve())}),
        )
        inserted = 0
        updated = 0
        for index, record in enumerate(records, start=1):
            record_id, disposition = database.upsert_record(record, source.name)
            database.attach_search_run_record(search_run_id, record_id, index, compact_json(record.to_dict()))
            if disposition == "inserted":
                inserted += 1
            else:
                updated += 1
        database.finalize_search_run(
            run_id=search_run_id,
            total_hits=len(records),
            fetched_count=len(records),
            inserted_count=inserted,
            updated_count=updated,
            duplicates_count=0,
            abstract_coverage_count=sum(1 for record in records if record.abstract),
            failed_count=0,
            status="completed",
        )
        print(f"Imported {len(records)} records from {args.file} ({inserted} inserted, {updated} updated)")
        return 0
    finally:
        database.close()


def cmd_search(args: argparse.Namespace) -> int:
    config, database = _open_db(args.config)
    try:
        source = config.sources[args.source]
        adapter = get_source_adapter(source.type)
        outcome = adapter.search(source, args.query, args.limit)
        query_version_id = database.get_or_create_query_version(
            name=args.query_name,
            version=args.query_version,
            source_name=source.name,
            query_text=args.query,
            rationale=args.rationale,
        )
        search_run_id = database.create_search_run(
            query_version_id=query_version_id,
            source_name=source.name,
            executed_query=outcome.raw_query or args.query,
            config_snapshot=compact_json({"limit": args.limit}),
        )
        inserted = 0
        updated = 0
        duplicates = 0
        for index, record in enumerate(outcome.records, start=1):
            record_id, disposition = database.upsert_record(record, source.name)
            database.attach_search_run_record(search_run_id, record_id, index, compact_json(record.to_dict()))
            if disposition == "inserted":
                inserted += 1
            elif disposition == "updated":
                updated += 1
            else:
                duplicates += 1
        database.finalize_search_run(
            run_id=search_run_id,
            total_hits=outcome.total_hits,
            fetched_count=len(outcome.records),
            inserted_count=inserted,
            updated_count=updated,
            duplicates_count=duplicates,
            abstract_coverage_count=sum(1 for record in outcome.records if record.abstract),
            failed_count=0,
            status="completed",
        )
        print(f"Search run {search_run_id}: fetched {len(outcome.records)} records ({inserted} inserted, {updated} updated)")
        return 0
    finally:
        database.close()


def cmd_status(args: argparse.Namespace) -> int:
    config, database = _open_db(args.config)
    try:
        summary = database.status_summary()
        print(stable_json(summary))
        return 0
    finally:
        database.close()


def _cmd_review(args: argparse.Namespace, sample_only: bool) -> int:
    config, database = _open_db(args.config)
    try:
        result = run_review(
            config=config,
            database=database,
            stage_name=args.stage,
            limit=args.limit,
            sample_only=sample_only,
            seed=args.seed,
            commit_requested=bool(args.commit_requested),
        )
        print(stable_json(result))
        return 0
    except ReviewError as exc:
        print(f"Review failed: {exc}")
        return 1
    finally:
        database.close()


def cmd_sample_review(args: argparse.Namespace) -> int:
    return _cmd_review(args, sample_only=True)


def cmd_run_review(args: argparse.Namespace) -> int:
    return _cmd_review(args, sample_only=False)


def cmd_qa_import(args: argparse.Namespace) -> int:
    config, database = _open_db(args.config)
    try:
        count = import_labels(database, run_id=args.run_id, labels_path=Path(args.labels).resolve(), reviewer=args.reviewer)
        print(f"Imported {count} manual labels for run {args.run_id}")
        return 0
    finally:
        database.close()


def cmd_qa_evaluate(args: argparse.Namespace) -> int:
    config, database = _open_db(args.config)
    try:
        result = database.evaluate_review_run(run_id=args.run_id, threshold=args.min_accuracy)
        print(stable_json(result))
        return 0 if result["status"] == "passed" else 1
    finally:
        database.close()


def cmd_commit_run(args: argparse.Namespace) -> int:
    config, database = _open_db(args.config)
    try:
        count = database.commit_review_run(args.run_id)
        print(f"Committed {count} decisions from run {args.run_id}")
        return 0
    finally:
        database.close()


def cmd_parse_pdf(args: argparse.Namespace) -> int:
    config, database = _open_db(args.config)
    try:
        parser_cfg = config.parsers[args.parser]
        parser = get_parser_adapter(parser_cfg.type)
        file_path = Path(args.file).resolve()
        artifact_id = database.create_artifact(
            record_id=args.record_id,
            artifact_type="pdf",
            role=args.role,
            path=file_path,
            sha256=sha256_file(file_path),
            source_url=None,
            mime_type="application/pdf",
            status="stored",
            metadata_json=compact_json({"parser_hint": args.parser}),
        )
        parsed = parser.parse(parser_cfg, file_path, config.storage.raw_dir)
        parser_run_id = database.log_parser_run(
            artifact_id=artifact_id,
            parser_name=parsed.parser_name,
            parser_version=parsed.parser_version,
            status="completed",
            output_path=parsed.raw_output_path,
            quality_metrics_json=compact_json(parsed.quality_metrics),
            metadata_json=compact_json(parsed.metadata),
        )
        print(
            stable_json(
                {
                    "artifact_id": artifact_id,
                    "parser_run_id": parser_run_id,
                    "parser": parsed.parser_name,
                    "output_path": str(parsed.raw_output_path) if parsed.raw_output_path else None,
                    "quality_metrics": parsed.quality_metrics,
                }
            )
        )
        return 0
    finally:
        database.close()


def cmd_fetch_pdf(args: argparse.Namespace) -> int:
    config, database = _open_db(args.config)
    try:
        record = database.get_record(args.record_id) if args.record_id is not None else {"id": None, "title": "downloaded artifact", "full_text_url": None, "source_url": None}
        url = args.url or record.get("full_text_url")
        if not url:
            raise ValueError("No PDF URL available. Pass --url or store full_text_url on the record first.")
        target_dir = ensure_directory(config.storage.artifacts_dir / "pdfs")
        filename = args.filename or f"record_{record['id'] or 'manual'}.pdf"
        if not filename.lower().endswith(".pdf"):
            filename += ".pdf"
        target_path = target_dir / filename
        urllib.request.urlretrieve(url, target_path)
        artifact_id = database.create_artifact(
            record_id=record.get("id"),
            artifact_type="pdf",
            role=args.role,
            path=target_path,
            sha256=sha256_file(target_path),
            source_url=url,
            mime_type="application/pdf",
            status="stored",
            metadata_json=compact_json({"title": record.get("title")}),
        )
        print(
            stable_json(
                {
                    "artifact_id": artifact_id,
                    "record_id": record.get("id"),
                    "path": str(target_path),
                    "url": url,
                }
            )
        )
        return 0
    finally:
        database.close()


def cmd_show_config(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    payload = {
        "project": asdict(config.project),
        "storage": {k: str(v) for k, v in asdict(config.storage).items()},
        "sources": {name: asdict(source) for name, source in config.sources.items()},
        "parsers": {name: asdict(parser) for name, parser in config.parsers.items()},
        "stages": {
            name: {
                **{k: (str(v) if isinstance(v, Path) else v) for k, v in asdict(stage).items() if k != "model"},
                "model": asdict(stage.model),
            }
            for name, stage in config.stages.items()
        },
    }
    print(stable_json(payload))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Generic literature review framework")
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_db = subparsers.add_parser("init-db", help="Create schema and register rule versions")
    _add_config_argument(init_db)
    init_db.set_defaults(func=cmd_init_db)

    register_rules = subparsers.add_parser("register-rules", help="Register rule files from config into SQLite")
    _add_config_argument(register_rules)
    register_rules.set_defaults(func=cmd_register_rules)

    seed_tax = subparsers.add_parser("seed-taxonomy", help="Seed taxonomy schemes and terms from JSON")
    _add_config_argument(seed_tax)
    seed_tax.add_argument("--file", required=True, help="Path to taxonomy JSON")
    seed_tax.set_defaults(func=cmd_seed_taxonomy)

    manual = subparsers.add_parser("ingest-manual", help="Import records from JSONL or CSV")
    _add_config_argument(manual)
    manual.add_argument("--source", default="manual", help="Configured source name to use")
    manual.add_argument("--file", required=True, help="Path to JSONL or CSV file")
    manual.add_argument("--query-name", default="manual-import", help="Logical query name")
    manual.add_argument("--query-version", default="1.0.0", help="Logical query version")
    manual.set_defaults(func=cmd_ingest_manual)

    search = subparsers.add_parser("search", help="Run a search adapter and ingest normalized records")
    _add_config_argument(search)
    search.add_argument("--source", required=True, help="Configured source name")
    search.add_argument("--query", required=True, help="Search query")
    search.add_argument("--limit", type=int, default=100, help="Maximum records to fetch")
    search.add_argument("--query-name", default="default-search", help="Logical query name")
    search.add_argument("--query-version", default="1.0.0", help="Logical query version")
    search.add_argument("--rationale", default="", help="Why this query exists")
    search.set_defaults(func=cmd_search)

    status = subparsers.add_parser("status", help="Show high-level DB status")
    _add_config_argument(status)
    status.set_defaults(func=cmd_status)

    sample_review = subparsers.add_parser("sample-review", help="Run a pilot review without committing decisions")
    _add_config_argument(sample_review)
    sample_review.add_argument("--stage", required=True, help="Stage name from config")
    sample_review.add_argument("--limit", type=int, help="Override sample size")
    sample_review.add_argument("--seed", type=int, help="Random seed for reproducible pilots")
    sample_review.add_argument("--commit-requested", action="store_true", help="Mark that this run is intended for later commit after QA")
    sample_review.set_defaults(func=cmd_sample_review)

    run_review_parser = subparsers.add_parser("run-review", help="Run a configured stage across a full cohort")
    _add_config_argument(run_review_parser)
    run_review_parser.add_argument("--stage", required=True, help="Stage name from config")
    run_review_parser.add_argument("--limit", type=int, help="Limit records for this run")
    run_review_parser.add_argument("--seed", type=int, help="Optional seed recorded on the run")
    run_review_parser.add_argument("--commit-requested", action="store_true", help="Mark that this run is intended for later commit after QA")
    run_review_parser.set_defaults(func=cmd_run_review)

    qa_import = subparsers.add_parser("qa-import-labels", help="Import manual QA labels for a run")
    _add_config_argument(qa_import)
    qa_import.add_argument("--run-id", type=int, required=True)
    qa_import.add_argument("--labels", required=True, help="Path to JSON, JSONL, or CSV labels")
    qa_import.add_argument("--reviewer", required=True, help="Reviewer name or handle")
    qa_import.set_defaults(func=cmd_qa_import)

    qa_eval = subparsers.add_parser("qa-evaluate", help="Compare manual labels against run decisions")
    _add_config_argument(qa_eval)
    qa_eval.add_argument("--run-id", type=int, required=True)
    qa_eval.add_argument("--min-accuracy", type=float, default=0.9)
    qa_eval.set_defaults(func=cmd_qa_evaluate)

    commit = subparsers.add_parser("commit-run", help="Commit a QA-approved review run to record state")
    _add_config_argument(commit)
    commit.add_argument("--run-id", type=int, required=True)
    commit.set_defaults(func=cmd_commit_run)

    parse_pdf = subparsers.add_parser("parse-pdf", help="Register and parse a PDF artifact")
    _add_config_argument(parse_pdf)
    parse_pdf.add_argument("--parser", required=True, help="Configured parser name")
    parse_pdf.add_argument("--file", required=True, help="PDF path")
    parse_pdf.add_argument("--record-id", type=int)
    parse_pdf.add_argument("--role", default="primary_pdf")
    parse_pdf.set_defaults(func=cmd_parse_pdf)

    fetch_pdf = subparsers.add_parser("fetch-pdf", help="Download a PDF artifact from a direct URL")
    _add_config_argument(fetch_pdf)
    fetch_pdf.add_argument("--record-id", type=int, help="Record whose full_text_url should be used")
    fetch_pdf.add_argument("--url", help="Direct PDF URL override")
    fetch_pdf.add_argument("--filename", help="Optional output filename")
    fetch_pdf.add_argument("--role", default="primary_pdf")
    fetch_pdf.set_defaults(func=cmd_fetch_pdf)

    show_config = subparsers.add_parser("show-config", help="Render resolved config as JSON")
    _add_config_argument(show_config)
    show_config.set_defaults(func=cmd_show_config)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))
