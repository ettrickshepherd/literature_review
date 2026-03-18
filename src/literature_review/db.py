from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from literature_review.config import AppConfig, StageConfig
from literature_review.models import NormalizedRecord, ReviewDecision
from literature_review.rules import DEFAULT_OUTPUT_SCHEMA, read_rule_file
from literature_review.util import compact_json, normalize_title, utc_now_iso

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS studies (
    id INTEGER PRIMARY KEY,
    canonical_title TEXT,
    notes TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS records (
    id INTEGER PRIMARY KEY,
    study_id INTEGER REFERENCES studies(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    title_normalized TEXT NOT NULL,
    abstract TEXT,
    authors_json TEXT NOT NULL DEFAULT '[]',
    year INTEGER,
    journal TEXT,
    record_type TEXT,
    language TEXT,
    source_first_seen TEXT,
    source_url TEXT,
    full_text_url TEXT,
    current_stage TEXT,
    current_decision TEXT,
    qa_status TEXT,
    full_text_status TEXT,
    coding_status TEXT,
    notes TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_records_title_year ON records(title_normalized, year);
CREATE INDEX IF NOT EXISTS idx_records_current_decision ON records(current_decision);
CREATE INDEX IF NOT EXISTS idx_records_current_stage ON records(current_stage);

CREATE TABLE IF NOT EXISTS record_identifiers (
    id INTEGER PRIMARY KEY,
    record_id INTEGER NOT NULL REFERENCES records(id) ON DELETE CASCADE,
    namespace TEXT NOT NULL,
    value TEXT NOT NULL,
    is_primary INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    UNIQUE(namespace, value)
);

CREATE TABLE IF NOT EXISTS study_record_links (
    study_id INTEGER NOT NULL REFERENCES studies(id) ON DELETE CASCADE,
    record_id INTEGER NOT NULL REFERENCES records(id) ON DELETE CASCADE,
    relation_type TEXT NOT NULL DEFAULT 'report',
    PRIMARY KEY (study_id, record_id)
);

CREATE TABLE IF NOT EXISTS search_query_versions (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    version TEXT NOT NULL,
    source_name TEXT NOT NULL,
    query_text TEXT NOT NULL,
    rationale TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(name, version, source_name)
);

CREATE TABLE IF NOT EXISTS search_runs (
    id INTEGER PRIMARY KEY,
    query_version_id INTEGER REFERENCES search_query_versions(id) ON DELETE SET NULL,
    source_name TEXT NOT NULL,
    executed_query TEXT NOT NULL,
    total_hits INTEGER,
    fetched_count INTEGER NOT NULL DEFAULT 0,
    inserted_count INTEGER NOT NULL DEFAULT 0,
    updated_count INTEGER NOT NULL DEFAULT 0,
    duplicates_count INTEGER NOT NULL DEFAULT 0,
    abstract_coverage_count INTEGER NOT NULL DEFAULT 0,
    failed_count INTEGER NOT NULL DEFAULT 0,
    config_snapshot_json TEXT,
    report_path TEXT,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    status TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS search_run_records (
    search_run_id INTEGER NOT NULL REFERENCES search_runs(id) ON DELETE CASCADE,
    record_id INTEGER NOT NULL REFERENCES records(id) ON DELETE CASCADE,
    source_rank INTEGER,
    raw_payload_json TEXT,
    PRIMARY KEY (search_run_id, record_id)
);

CREATE TABLE IF NOT EXISTS rule_sets (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    stage_name TEXT NOT NULL,
    description TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS rule_versions (
    id INTEGER PRIMARY KEY,
    rule_set_id INTEGER NOT NULL REFERENCES rule_sets(id) ON DELETE CASCADE,
    version TEXT NOT NULL,
    system_prompt TEXT NOT NULL,
    output_schema_json TEXT NOT NULL,
    policy_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(rule_set_id, version)
);

CREATE TABLE IF NOT EXISTS review_runs (
    id INTEGER PRIMARY KEY,
    stage_name TEXT NOT NULL,
    rule_version_id INTEGER REFERENCES rule_versions(id) ON DELETE SET NULL,
    cohort_sql TEXT NOT NULL,
    sample_size INTEGER NOT NULL,
    batch_size INTEGER NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    model_parameters_json TEXT NOT NULL,
    config_snapshot_json TEXT,
    commit_requested INTEGER NOT NULL DEFAULT 0,
    committed_at TEXT,
    approved_at TEXT,
    random_seed INTEGER,
    report_dir TEXT,
    text_report_path TEXT,
    json_report_path TEXT,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    status TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS review_run_records (
    review_run_id INTEGER NOT NULL REFERENCES review_runs(id) ON DELETE CASCADE,
    record_id INTEGER NOT NULL REFERENCES records(id) ON DELETE CASCADE,
    PRIMARY KEY (review_run_id, record_id)
);

CREATE TABLE IF NOT EXISTS review_decisions (
    id INTEGER PRIMARY KEY,
    review_run_id INTEGER NOT NULL REFERENCES review_runs(id) ON DELETE CASCADE,
    record_id INTEGER NOT NULL REFERENCES records(id) ON DELETE CASCADE,
    batch_index INTEGER NOT NULL,
    stage_name TEXT NOT NULL,
    rule_version_id INTEGER REFERENCES rule_versions(id) ON DELETE SET NULL,
    operator_type TEXT NOT NULL,
    model_name TEXT NOT NULL,
    decision TEXT NOT NULL,
    confidence TEXT NOT NULL,
    reason TEXT NOT NULL,
    notes TEXT,
    needs_manual_review INTEGER NOT NULL DEFAULT 0,
    structured_json TEXT NOT NULL,
    committed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_review_decisions_run ON review_decisions(review_run_id);
CREATE INDEX IF NOT EXISTS idx_review_decisions_record ON review_decisions(record_id);

CREATE TABLE IF NOT EXISTS manual_labels (
    id INTEGER PRIMARY KEY,
    run_id INTEGER NOT NULL REFERENCES review_runs(id) ON DELETE CASCADE,
    record_id INTEGER NOT NULL REFERENCES records(id) ON DELETE CASCADE,
    decision TEXT NOT NULL,
    reviewer TEXT NOT NULL,
    notes TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(run_id, record_id, reviewer)
);

CREATE TABLE IF NOT EXISTS qa_checks (
    id INTEGER PRIMARY KEY,
    run_id INTEGER NOT NULL REFERENCES review_runs(id) ON DELETE CASCADE,
    compared_count INTEGER NOT NULL,
    matched_count INTEGER NOT NULL,
    accuracy REAL NOT NULL,
    threshold REAL NOT NULL,
    status TEXT NOT NULL,
    details_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS taxonomy_schemes (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    description TEXT,
    multi_value INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS taxonomy_terms (
    id INTEGER PRIMARY KEY,
    scheme_id INTEGER NOT NULL REFERENCES taxonomy_schemes(id) ON DELETE CASCADE,
    parent_term_id INTEGER REFERENCES taxonomy_terms(id) ON DELETE SET NULL,
    slug TEXT NOT NULL,
    label TEXT NOT NULL,
    description TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(scheme_id, slug)
);

CREATE TABLE IF NOT EXISTS record_taxonomy (
    record_id INTEGER NOT NULL REFERENCES records(id) ON DELETE CASCADE,
    term_id INTEGER NOT NULL REFERENCES taxonomy_terms(id) ON DELETE CASCADE,
    assigned_by TEXT NOT NULL,
    evidence TEXT,
    confidence TEXT,
    created_at TEXT NOT NULL,
    PRIMARY KEY (record_id, term_id)
);

CREATE TABLE IF NOT EXISTS artifacts (
    id INTEGER PRIMARY KEY,
    record_id INTEGER REFERENCES records(id) ON DELETE SET NULL,
    artifact_type TEXT NOT NULL,
    role TEXT NOT NULL,
    path TEXT NOT NULL,
    sha256 TEXT,
    source_url TEXT,
    mime_type TEXT,
    status TEXT NOT NULL,
    metadata_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS parser_runs (
    id INTEGER PRIMARY KEY,
    artifact_id INTEGER NOT NULL REFERENCES artifacts(id) ON DELETE CASCADE,
    parser_name TEXT NOT NULL,
    parser_version TEXT NOT NULL,
    status TEXT NOT NULL,
    output_path TEXT,
    quality_metrics_json TEXT NOT NULL,
    metadata_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


class Database:
    def __init__(self, path: Path):
        self.path = path
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")

    def close(self) -> None:
        self.conn.close()

    def initialize(self) -> None:
        self.conn.executescript(SCHEMA)
        self.conn.execute(
            "INSERT OR IGNORE INTO schema_migrations (version, applied_at) VALUES (?, ?)",
            ("0001_initial", utc_now_iso()),
        )
        self.conn.commit()

    def bootstrap_from_config(self, config: AppConfig) -> None:
        for stage in config.stages.values():
            system_prompt = read_rule_file(stage.rule_file)
            policy = {
                "missing_abstract_policy": stage.missing_abstract_policy,
                "uncertain_decision": stage.uncertain_decision,
                "output_schema_version": stage.output_schema_version,
            }
            self.upsert_rule_version(
                rule_set_name=stage.rule_set,
                stage_name=stage.name,
                version=stage.rule_version,
                system_prompt=system_prompt,
                output_schema_json=compact_json(DEFAULT_OUTPUT_SCHEMA),
                policy_json=compact_json(policy),
            )

    def _fetchone_value(self, query: str, params: tuple[Any, ...]) -> Any:
        row = self.conn.execute(query, params).fetchone()
        return row[0] if row else None

    def get_rule_version_id(self, rule_set_name: str, version: str) -> int:
        value = self._fetchone_value(
            """
            SELECT rv.id
            FROM rule_versions rv
            JOIN rule_sets rs ON rs.id = rv.rule_set_id
            WHERE rs.name = ? AND rv.version = ?
            """,
            (rule_set_name, version),
        )
        if value is None:
            raise ValueError(f"Unknown rule version: {rule_set_name}@{version}")
        return int(value)

    def upsert_rule_version(
        self,
        rule_set_name: str,
        stage_name: str,
        version: str,
        system_prompt: str,
        output_schema_json: str,
        policy_json: str,
    ) -> int:
        created_at = utc_now_iso()
        self.conn.execute(
            "INSERT OR IGNORE INTO rule_sets (name, stage_name, description, created_at) VALUES (?, ?, ?, ?)",
            (rule_set_name, stage_name, f"Rule set for {stage_name}", created_at),
        )
        rule_set_id = int(self._fetchone_value("SELECT id FROM rule_sets WHERE name = ?", (rule_set_name,)))
        self.conn.execute(
            """
            INSERT INTO rule_versions (rule_set_id, version, system_prompt, output_schema_json, policy_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(rule_set_id, version) DO UPDATE SET
                system_prompt = excluded.system_prompt,
                output_schema_json = excluded.output_schema_json,
                policy_json = excluded.policy_json
            """,
            (rule_set_id, version, system_prompt, output_schema_json, policy_json, created_at),
        )
        self.conn.commit()
        return int(
            self._fetchone_value(
                "SELECT id FROM rule_versions WHERE rule_set_id = ? AND version = ?",
                (rule_set_id, version),
            )
        )

    def upsert_taxonomy_scheme(self, name: str, description: str, multi_value: bool) -> int:
        self.conn.execute(
            "INSERT INTO taxonomy_schemes (name, description, multi_value, created_at) VALUES (?, ?, ?, ?) ON CONFLICT(name) DO UPDATE SET description = excluded.description, multi_value = excluded.multi_value",
            (name, description, 1 if multi_value else 0, utc_now_iso()),
        )
        self.conn.commit()
        return int(self._fetchone_value("SELECT id FROM taxonomy_schemes WHERE name = ?", (name,)))

    def upsert_taxonomy_term(self, scheme_id: int, slug: str, label: str, description: str, parent_slug: str | None = None) -> int:
        parent_id = None
        if parent_slug:
            parent_id = self._fetchone_value(
                "SELECT id FROM taxonomy_terms WHERE scheme_id = ? AND slug = ?",
                (scheme_id, parent_slug),
            )
        self.conn.execute(
            """
            INSERT INTO taxonomy_terms (scheme_id, parent_term_id, slug, label, description, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(scheme_id, slug) DO UPDATE SET
                parent_term_id = excluded.parent_term_id,
                label = excluded.label,
                description = excluded.description
            """,
            (scheme_id, parent_id, slug, label, description, utc_now_iso()),
        )
        self.conn.commit()
        return int(self._fetchone_value("SELECT id FROM taxonomy_terms WHERE scheme_id = ? AND slug = ?", (scheme_id, slug)))

    def _find_existing_record(self, record: NormalizedRecord) -> int | None:
        for namespace, value in record.identifiers.items():
            existing = self._fetchone_value(
                "SELECT record_id FROM record_identifiers WHERE namespace = ? AND value = ?",
                (namespace, value),
            )
            if existing is not None:
                return int(existing)
        if record.year is not None:
            existing = self._fetchone_value(
                "SELECT id FROM records WHERE title_normalized = ? AND year = ?",
                (normalize_title(record.title), record.year),
            )
            if existing is not None:
                return int(existing)
        return None

    def upsert_record(self, record: NormalizedRecord, source_name: str) -> tuple[int, str]:
        now = utc_now_iso()
        existing_id = self._find_existing_record(record)
        authors_json = compact_json(record.authors)
        if existing_id is None:
            cursor = self.conn.execute(
                """
                INSERT INTO records (
                    title, title_normalized, abstract, authors_json, year, journal, record_type,
                    language, source_first_seen, source_url, full_text_url, qa_status, full_text_status,
                    coding_status, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.title,
                    normalize_title(record.title),
                    record.abstract,
                    authors_json,
                    record.year,
                    record.journal,
                    record.record_type,
                    record.language,
                    source_name,
                    record.source_url,
                    record.full_text_url,
                    "unreviewed",
                    "not_requested",
                    "not_started",
                    now,
                    now,
                ),
            )
            record_id = int(cursor.lastrowid)
            disposition = "inserted"
        else:
            self.conn.execute(
                """
                UPDATE records
                SET abstract = COALESCE(NULLIF(abstract, ''), ?),
                    journal = COALESCE(journal, ?),
                    year = COALESCE(year, ?),
                    source_url = COALESCE(source_url, ?),
                    full_text_url = COALESCE(full_text_url, ?),
                    updated_at = ?
                WHERE id = ?
                """,
                (record.abstract, record.journal, record.year, record.source_url, record.full_text_url, now, existing_id),
            )
            record_id = existing_id
            disposition = "updated"
        for index, (namespace, value) in enumerate(record.identifiers.items()):
            self.conn.execute(
                "INSERT OR IGNORE INTO record_identifiers (record_id, namespace, value, is_primary, created_at) VALUES (?, ?, ?, ?, ?)",
                (record_id, namespace, value, 1 if index == 0 else 0, now),
            )
        self.conn.commit()
        return record_id, disposition

    def get_or_create_query_version(self, name: str, version: str, source_name: str, query_text: str, rationale: str = "") -> int:
        self.conn.execute(
            "INSERT INTO search_query_versions (name, version, source_name, query_text, rationale, created_at) VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(name, version, source_name) DO UPDATE SET query_text = excluded.query_text, rationale = excluded.rationale",
            (name, version, source_name, query_text, rationale, utc_now_iso()),
        )
        self.conn.commit()
        return int(
            self._fetchone_value(
                "SELECT id FROM search_query_versions WHERE name = ? AND version = ? AND source_name = ?",
                (name, version, source_name),
            )
        )

    def create_search_run(self, query_version_id: int | None, source_name: str, executed_query: str, config_snapshot: str) -> int:
        cursor = self.conn.execute(
            "INSERT INTO search_runs (query_version_id, source_name, executed_query, config_snapshot_json, started_at, status) VALUES (?, ?, ?, ?, ?, ?)",
            (query_version_id, source_name, executed_query, config_snapshot, utc_now_iso(), "running"),
        )
        self.conn.commit()
        return int(cursor.lastrowid)

    def attach_search_run_record(self, search_run_id: int, record_id: int, source_rank: int | None, raw_payload_json: str) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO search_run_records (search_run_id, record_id, source_rank, raw_payload_json) VALUES (?, ?, ?, ?)",
            (search_run_id, record_id, source_rank, raw_payload_json),
        )
        self.conn.commit()

    def finalize_search_run(
        self,
        run_id: int,
        total_hits: int | None,
        fetched_count: int,
        inserted_count: int,
        updated_count: int,
        duplicates_count: int,
        abstract_coverage_count: int,
        failed_count: int,
        status: str,
    ) -> None:
        self.conn.execute(
            """
            UPDATE search_runs
            SET total_hits = ?, fetched_count = ?, inserted_count = ?, updated_count = ?, duplicates_count = ?,
                abstract_coverage_count = ?, failed_count = ?, completed_at = ?, status = ?
            WHERE id = ?
            """,
            (total_hits, fetched_count, inserted_count, updated_count, duplicates_count, abstract_coverage_count, failed_count, utc_now_iso(), status, run_id),
        )
        self.conn.commit()

    def fetch_stage_records(self, stage_name: str, where_sql: str, limit: int | None = None) -> list[dict[str, Any]]:
        query = f"SELECT id, title, abstract, year, journal, current_stage, current_decision FROM records WHERE {where_sql} ORDER BY id"
        params: tuple[Any, ...] = ()
        if limit is not None:
            query += " LIMIT ?"
            params = (limit,)
        rows = self.conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def create_review_run(
        self,
        stage_name: str,
        stage: StageConfig,
        cohort_sql: str,
        sample_size: int,
        random_seed: int | None,
        commit_requested: bool,
        config_snapshot: str,
    ) -> int:
        rule_version_id = self.get_rule_version_id(stage.rule_set, stage.rule_version)
        cursor = self.conn.execute(
            """
            INSERT INTO review_runs (
                stage_name, rule_version_id, cohort_sql, sample_size, batch_size, provider, model,
                model_parameters_json, config_snapshot_json, commit_requested, random_seed, started_at, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                stage_name,
                rule_version_id,
                cohort_sql,
                sample_size,
                stage.batch_size,
                stage.model.provider,
                stage.model.model,
                compact_json(
                    {
                        "temperature": stage.model.temperature,
                        "max_tokens": stage.model.max_tokens,
                        **stage.model.extra_params,
                    }
                ),
                config_snapshot,
                1 if commit_requested else 0,
                random_seed,
                utc_now_iso(),
                "running",
            ),
        )
        self.conn.commit()
        return int(cursor.lastrowid)

    def attach_review_run_records(self, run_id: int, record_ids: list[int]) -> None:
        self.conn.executemany(
            "INSERT OR IGNORE INTO review_run_records (review_run_id, record_id) VALUES (?, ?)",
            [(run_id, record_id) for record_id in record_ids],
        )
        self.conn.commit()

    def insert_review_decisions(self, run_id: int, batch_index: int, stage: StageConfig, decisions: list[ReviewDecision], committed: bool) -> None:
        rule_version_id = self.get_rule_version_id(stage.rule_set, stage.rule_version)
        rows = [
            (
                run_id,
                decision.record_id,
                batch_index,
                stage.name,
                rule_version_id,
                "model" if stage.model.provider != "mock" else "mock",
                stage.model.model,
                decision.decision,
                decision.confidence,
                decision.reason,
                decision.notes,
                1 if decision.needs_manual_review else 0,
                compact_json(decision.to_dict()),
                1 if committed else 0,
                utc_now_iso(),
            )
            for decision in decisions
        ]
        self.conn.executemany(
            """
            INSERT INTO review_decisions (
                review_run_id, record_id, batch_index, stage_name, rule_version_id, operator_type,
                model_name, decision, confidence, reason, notes, needs_manual_review, structured_json,
                committed, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        self.conn.commit()

    def finalize_review_run(self, run_id: int, status: str, report_dir: Path, text_report_path: Path, json_report_path: Path) -> None:
        self.conn.execute(
            "UPDATE review_runs SET status = ?, report_dir = ?, text_report_path = ?, json_report_path = ?, completed_at = ? WHERE id = ?",
            (status, str(report_dir), str(text_report_path), str(json_report_path), utc_now_iso(), run_id),
        )
        self.conn.commit()

    def insert_manual_label(self, run_id: int, record_id: int, decision: str, reviewer: str, notes: str) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO manual_labels (run_id, record_id, decision, reviewer, notes, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (run_id, record_id, decision, reviewer, notes, utc_now_iso()),
        )
        self.conn.commit()

    def evaluate_review_run(self, run_id: int, threshold: float) -> dict[str, Any]:
        rows = self.conn.execute(
            """
            SELECT d.record_id, d.decision AS model_decision, ml.decision AS manual_decision
            FROM review_decisions d
            JOIN manual_labels ml ON ml.run_id = d.review_run_id AND ml.record_id = d.record_id
            WHERE d.review_run_id = ?
            GROUP BY d.record_id
            """,
            (run_id,),
        ).fetchall()
        compared_count = len(rows)
        matched_count = sum(1 for row in rows if row["model_decision"] == row["manual_decision"])
        accuracy = matched_count / compared_count if compared_count else 0.0
        status = "passed" if compared_count and accuracy >= threshold else "failed"
        details = {
            "comparisons": [dict(row) for row in rows],
            "compared_count": compared_count,
            "matched_count": matched_count,
            "accuracy": accuracy,
        }
        self.conn.execute(
            "INSERT INTO qa_checks (run_id, compared_count, matched_count, accuracy, threshold, status, details_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (run_id, compared_count, matched_count, accuracy, threshold, status, compact_json(details), utc_now_iso()),
        )
        if status == "passed":
            self.conn.execute("UPDATE review_runs SET approved_at = ?, status = ? WHERE id = ?", (utc_now_iso(), "approved", run_id))
        self.conn.commit()
        return {**details, "threshold": threshold, "status": status}

    def commit_review_run(self, run_id: int) -> int:
        run = self.conn.execute("SELECT id, stage_name, approved_at FROM review_runs WHERE id = ?", (run_id,)).fetchone()
        if run is None:
            raise ValueError(f"Unknown review run: {run_id}")
        if run["approved_at"] is None:
            raise ValueError("Review run must pass QA before commit")
        decisions = self.conn.execute(
            "SELECT record_id, decision FROM review_decisions WHERE review_run_id = ? ORDER BY id",
            (run_id,),
        ).fetchall()
        for decision in decisions:
            self.conn.execute(
                "UPDATE records SET current_stage = ?, current_decision = ?, qa_status = ?, updated_at = ? WHERE id = ?",
                (run["stage_name"], decision["decision"], "approved", utc_now_iso(), decision["record_id"]),
            )
        self.conn.execute("UPDATE review_decisions SET committed = 1 WHERE review_run_id = ?", (run_id,))
        self.conn.execute("UPDATE review_runs SET committed_at = ?, status = ? WHERE id = ?", (utc_now_iso(), "committed", run_id))
        self.conn.commit()
        return len(decisions)

    def status_summary(self) -> dict[str, Any]:
        records_total = int(self._fetchone_value("SELECT COUNT(*) FROM records", ())) or 0
        with_abstracts = int(self._fetchone_value("SELECT COUNT(*) FROM records WHERE abstract IS NOT NULL AND TRIM(abstract) != ''", ())) or 0
        runs_total = int(self._fetchone_value("SELECT COUNT(*) FROM review_runs", ())) or 0
        search_runs = int(self._fetchone_value("SELECT COUNT(*) FROM search_runs", ())) or 0
        decisions = self.conn.execute(
            "SELECT COALESCE(current_decision, 'unreviewed') AS decision, COUNT(*) AS count FROM records GROUP BY COALESCE(current_decision, 'unreviewed') ORDER BY count DESC"
        ).fetchall()
        return {
            "records_total": records_total,
            "with_abstracts": with_abstracts,
            "search_runs": search_runs,
            "review_runs": runs_total,
            "decision_counts": [dict(row) for row in decisions],
        }

    def get_record(self, record_id: int) -> dict[str, Any]:
        row = self.conn.execute(
            "SELECT id, title, full_text_url, source_url FROM records WHERE id = ?",
            (record_id,),
        ).fetchone()
        if row is None:
            raise ValueError(f"Unknown record: {record_id}")
        return dict(row)

    def create_artifact(
        self,
        record_id: int | None,
        artifact_type: str,
        role: str,
        path: Path,
        sha256: str | None,
        source_url: str | None,
        mime_type: str | None,
        status: str,
        metadata_json: str,
    ) -> int:
        cursor = self.conn.execute(
            "INSERT INTO artifacts (record_id, artifact_type, role, path, sha256, source_url, mime_type, status, metadata_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (record_id, artifact_type, role, str(path), sha256, source_url, mime_type, status, metadata_json, utc_now_iso()),
        )
        self.conn.commit()
        return int(cursor.lastrowid)

    def log_parser_run(
        self,
        artifact_id: int,
        parser_name: str,
        parser_version: str,
        status: str,
        output_path: Path | None,
        quality_metrics_json: str,
        metadata_json: str,
    ) -> int:
        cursor = self.conn.execute(
            "INSERT INTO parser_runs (artifact_id, parser_name, parser_version, status, output_path, quality_metrics_json, metadata_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (artifact_id, parser_name, parser_version, status, str(output_path) if output_path else None, quality_metrics_json, metadata_json, utc_now_iso()),
        )
        self.conn.commit()
        return int(cursor.lastrowid)
