from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from literature_review.util import ensure_directory, slugify


@dataclass(slots=True)
class ProjectConfig:
    name: str
    slug: str
    description: str = ""


@dataclass(slots=True)
class StorageConfig:
    root_dir: Path
    database_path: Path
    artifacts_dir: Path
    reports_dir: Path
    raw_dir: Path


@dataclass(slots=True)
class SourceConfig:
    name: str
    type: str
    enabled: bool = True
    api_key_env: str | None = None
    email_env: str | None = None
    rate_limit_seconds: float | None = None
    base_url: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ParserConfig:
    name: str
    type: str
    enabled: bool = True
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ModelConfig:
    provider: str
    model: str
    temperature: float = 0.0
    max_tokens: int = 2000
    extra_params: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class StageConfig:
    name: str
    rule_set: str
    rule_version: str
    rule_file: Path
    cohort_sql: str
    batch_size: int
    sample_size: int
    review_limit: int | None
    commit_mode: str
    missing_abstract_policy: str
    uncertain_decision: str
    qa_sample_size: int
    min_accuracy: float
    output_schema_version: str
    model: ModelConfig


@dataclass(slots=True)
class ReviewDefaults:
    decision_labels: list[str] = field(default_factory=lambda: ["include", "exclude", "maybe"])
    output_schema_version: str = "1.0.0"


@dataclass(slots=True)
class AppConfig:
    config_path: Path
    project: ProjectConfig
    storage: StorageConfig
    sources: dict[str, SourceConfig]
    parsers: dict[str, ParserConfig]
    review_defaults: ReviewDefaults
    stages: dict[str, StageConfig]


def _resolve(base_dir: Path, value: str) -> Path:
    path = Path(value)
    if not path.is_absolute():
        path = (base_dir / path).resolve()
    return path


def _load_model(data: dict[str, Any]) -> ModelConfig:
    extra_keys = {k: v for k, v in data.items() if k not in {"provider", "model", "temperature", "max_tokens"}}
    return ModelConfig(
        provider=str(data.get("provider", "mock")),
        model=str(data.get("model", "mock-conservative")),
        temperature=float(data.get("temperature", 0.0)),
        max_tokens=int(data.get("max_tokens", 2000)),
        extra_params=extra_keys,
    )


def load_config(path: str | Path) -> AppConfig:
    config_path = Path(path).resolve()
    with config_path.open("rb") as handle:
        data = tomllib.load(handle)

    base_dir = config_path.parent

    project_data = data.get("project", {})
    project_name = str(project_data.get("name", "Literature Review"))
    project_slug = str(project_data.get("slug", slugify(project_name)))
    project = ProjectConfig(
        name=project_name,
        slug=project_slug,
        description=str(project_data.get("description", "")),
    )

    storage_data = data.get("storage", {})
    root_dir = _resolve(base_dir, str(storage_data.get("root_dir", ".")))
    storage = StorageConfig(
        root_dir=root_dir,
        database_path=_resolve(base_dir, str(storage_data.get("database_path", "./state/literature_review.db"))),
        artifacts_dir=_resolve(base_dir, str(storage_data.get("artifacts_dir", "./state/artifacts"))),
        reports_dir=_resolve(base_dir, str(storage_data.get("reports_dir", "./state/reports"))),
        raw_dir=_resolve(base_dir, str(storage_data.get("raw_dir", "./state/raw"))),
    )

    sources: dict[str, SourceConfig] = {}
    for source_data in data.get("sources", []):
        name = str(source_data["name"])
        extra = {k: v for k, v in source_data.items() if k not in {"name", "type", "enabled", "api_key_env", "email_env", "rate_limit_seconds", "base_url"}}
        sources[name] = SourceConfig(
            name=name,
            type=str(source_data.get("type", name)),
            enabled=bool(source_data.get("enabled", True)),
            api_key_env=source_data.get("api_key_env"),
            email_env=source_data.get("email_env"),
            rate_limit_seconds=float(source_data["rate_limit_seconds"]) if "rate_limit_seconds" in source_data else None,
            base_url=source_data.get("base_url"),
            extra=extra,
        )

    parsers: dict[str, ParserConfig] = {}
    for parser_data in data.get("parsers", []):
        name = str(parser_data["name"])
        extra = {k: v for k, v in parser_data.items() if k not in {"name", "type", "enabled"}}
        parsers[name] = ParserConfig(
            name=name,
            type=str(parser_data.get("type", name)),
            enabled=bool(parser_data.get("enabled", True)),
            extra=extra,
        )

    review_data = data.get("review", {})
    defaults_data = review_data.get("defaults", {})
    review_defaults = ReviewDefaults(
        decision_labels=[str(v) for v in defaults_data.get("decision_labels", ["include", "exclude", "maybe"])],
        output_schema_version=str(defaults_data.get("output_schema_version", "1.0.0")),
    )

    stages: dict[str, StageConfig] = {}
    for stage_name, stage_data in review_data.get("stages", {}).items():
        model = _load_model(stage_data.get("model", {}))
        stages[stage_name] = StageConfig(
            name=stage_name,
            rule_set=str(stage_data.get("rule_set", stage_name)),
            rule_version=str(stage_data.get("rule_version", "1.0.0")),
            rule_file=_resolve(base_dir, str(stage_data["rule_file"])),
            cohort_sql=str(stage_data.get("cohort_sql", "current_decision IS NULL")),
            batch_size=int(stage_data.get("batch_size", 10)),
            sample_size=int(stage_data.get("sample_size", 20)),
            review_limit=int(stage_data["review_limit"]) if "review_limit" in stage_data and stage_data["review_limit"] is not None else None,
            commit_mode=str(stage_data.get("commit_mode", "trial")),
            missing_abstract_policy=str(stage_data.get("missing_abstract_policy", "title_only")),
            uncertain_decision=str(stage_data.get("uncertain_decision", "maybe")),
            qa_sample_size=int(stage_data.get("qa_sample_size", 10)),
            min_accuracy=float(stage_data.get("min_accuracy", 0.9)),
            output_schema_version=str(stage_data.get("output_schema_version", review_defaults.output_schema_version)),
            model=model,
        )

    return AppConfig(
        config_path=config_path,
        project=project,
        storage=storage,
        sources=sources,
        parsers=parsers,
        review_defaults=review_defaults,
        stages=stages,
    )


def ensure_storage(config: AppConfig) -> None:
    ensure_directory(config.storage.database_path.parent)
    ensure_directory(config.storage.artifacts_dir)
    ensure_directory(config.storage.reports_dir)
    ensure_directory(config.storage.raw_dir)
