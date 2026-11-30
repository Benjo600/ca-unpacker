"""Turn an allocation into an ordered, reproducible list of shards.

Two rules keep a long run honest:

* the plan is pure arithmetic on the allocation, so the same ``--target`` and
  ``--seed`` always produce the same shards, and
* a shard never spans two categories, so a failure in one generator cannot
  leave a half-written mix behind.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from .config import (
    BY_KEY,
    CATEGORIES,
    DEFAULT_SEED,
    DEFAULT_SHARD_SIZE,
    PLANNED_TOTAL,
    SUPPORTED,
    Category,
)

DOCUMENTS_DIR = "02_GENERATED_DOCUMENTS"
SHARD_PREFIX = "shard-"


@dataclass(frozen=True)
class ShardSpec:
    index: int
    category: str
    count: int
    seed: int

    @property
    def name(self) -> str:
        return f"{SHARD_PREFIX}{self.index:06d}"

    def relative_dir(self) -> str:
        return f"{DOCUMENTS_DIR}/{self.name}"

    def seed_for(self, position: int) -> int:
        """Per-document seed: stable, independent of the shard's position in the run."""
        return (self.seed * 1_000_003 + (position + 1) * 104_729) % 2_147_483_647


def allocate(target: int, categories: tuple[Category, ...] = SUPPORTED) -> dict[str, int]:
    """Split ``target`` across the supported categories, proportionally.

    ``target`` is measured against the full 20,000,000 plan, so a 500 document
    run is a 1:40,000 sample of the real allocation rather than an even split
    across categories.  Unsupported categories stay at zero; the shortfall is
    reported instead of being spread over the categories that do work.
    """
    target = max(0, int(target))
    effective = min(target, PLANNED_TOTAL)
    exact = [(category, Fraction(category.target * effective, PLANNED_TOTAL)) for category in categories]
    counts = {category.key: min(int(value), category.target) for category, value in exact}
    remaining = sum(int(value) for _category, value in exact)
    leftover = effective - remaining
    ranked = sorted(
        exact,
        key=lambda item: (-(item[1] - int(item[1])), item[0].key),
    )
    position = 0
    while leftover > 0 and ranked:
        category = ranked[position % len(ranked)][0]
        if counts[category.key] < category.target:
            counts[category.key] += 1
            leftover -= 1
        position += 1
        if position > len(ranked) * 2 and all(
            counts[item[0].key] >= item[0].target for item in ranked
        ):
            break
    return counts


def split_counts(count: int, variants: tuple[tuple[str, int], ...]) -> list[tuple[str, int]]:
    """Split ``count`` across weighted variants with largest-remainder rounding."""
    count = max(0, int(count))
    total_weight = sum(weight for _name, weight in variants)
    if total_weight <= 0:
        raise ValueError("variant weights must be positive")
    exact = [(name, Fraction(count * weight, total_weight)) for name, weight in variants]
    split = {name: int(value) for name, value in exact}
    leftover = count - sum(split.values())
    ranked = sorted(exact, key=lambda item: (-(item[1] - int(item[1])), item[0]))
    for position in range(max(0, leftover)):
        split[ranked[position % len(ranked)][0]] += 1
    return [(name, split[name]) for name, _weight in variants if split[name]]


def derive_seed(base_seed: int, index: int) -> int:
    return (base_seed * 1_000_003 + (index + 1) * 7919) % 2_147_483_647


def plan(
    target: int,
    *,
    shard_size: int = DEFAULT_SHARD_SIZE,
    seed: int = DEFAULT_SEED,
    categories: tuple[Category, ...] = SUPPORTED,
) -> list[ShardSpec]:
    if shard_size <= 0:
        raise ValueError("shard size must be positive")
    counts = allocate(target, categories)
    shards: list[ShardSpec] = []
    index = 0
    for category in categories:
        remaining = counts.get(category.key, 0)
        while remaining > 0:
            take = min(shard_size, remaining)
            shards.append(
                ShardSpec(index=index, category=category.key, count=take, seed=derive_seed(seed, index))
            )
            remaining -= take
            index += 1
    return shards


def describe(target: int, *, shard_size: int = DEFAULT_SHARD_SIZE, seed: int = DEFAULT_SEED) -> dict:
    counts = allocate(target)
    shards = plan(target, shard_size=shard_size, seed=seed)
    per_category = {}
    for category in CATEGORIES:
        count = counts.get(category.key, 0)
        per_category[category.key] = {
            "label": category.label,
            "planned": category.target,
            "documents": count,
            "status": category.status,
            "limitation": category.limitation,
            "shards": sum(1 for shard in shards if shard.category == category.key),
        }
    return {
        "target": int(target),
        "planned_total": PLANNED_TOTAL,
        "supported_total": sum(counts.values()),
        "seed": seed,
        "shard_size": shard_size,
        "shard_count": len(shards),
        "categories": per_category,
    }


def shard_dir(root: Path, spec: ShardSpec) -> Path:
    return Path(root) / spec.relative_dir()


def category_for(spec: ShardSpec) -> Category:
    return BY_KEY[spec.category]
