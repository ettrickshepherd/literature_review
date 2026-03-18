from __future__ import annotations

import random
from typing import Sequence


def batch_records(records: Sequence[dict[str, object]], batch_size: int) -> list[list[dict[str, object]]]:
    return [list(records[i:i + batch_size]) for i in range(0, len(records), batch_size)]


def select_sample(records: Sequence[dict[str, object]], size: int, seed: int | None = None) -> list[dict[str, object]]:
    materialized = list(records)
    if size >= len(materialized):
        return materialized
    rng = random.Random(seed)
    return rng.sample(materialized, size)
