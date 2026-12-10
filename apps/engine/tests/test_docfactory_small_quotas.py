"""Small synthetic factory requests must not expand into default corpora."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from build_corpus import Corpus, build_banks, build_books, build_gst, build_invoices
from tools.docfactory.generate import generate_shard
from tools.docfactory.plan import ShardSpec, plan, shard_dir
from tools.docfactory.state import read_index

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize("builder,options", [
    (build_banks, {"extras": False}), (build_invoices, {"extras": False}),
    (build_books, {"large": False}), (build_gst, {"large": False}),
])
def test_explicit_empty_variant_plan_does_not_use_default_counts(tmp_path, builder, options):
    corpus = Corpus(tmp_path / "corpus", seed=5, profile="test", write_gallery=False)
    builder(corpus, plan=[], **options)
    assert corpus.entries == []


@pytest.mark.parametrize("category,count", [
    ("bank_statements", 1), ("bank_statements", 2), ("bank_statements", 3),
    ("invoices", 1), ("invoices", 2),
])
def test_single_and_small_shards_obey_quota(tmp_path, category, count):
    spec = ShardSpec(0, category, count, 5)
    marker = generate_shard(tmp_path, spec, min_free_bytes=0)
    directory = shard_dir(tmp_path, spec)
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    assert marker["count"] == len(manifest["files"]) == count
    assert sum(path.is_file() for path in (directory / "docs").rglob("*")) == count

    with pytest.raises(ValueError, match="different plan settings"):
        generate_shard(tmp_path, ShardSpec(0, category, count + 1, 5), min_free_bytes=0)
    assert generate_shard(tmp_path, spec, min_free_bytes=0) == marker


def test_cli_tiny_target_resumes_without_exceeding_shard_or_total(tmp_path):
    root = tmp_path / "factory"

    def generate(target, *extras):
        return subprocess.run(
            [sys.executable, "-m", "tools.docfactory", "generate", "--root", str(root),
             "--target", str(target), "--shard-size", "5", "--min-free-gb", "0", *extras],
            cwd=ROOT, capture_output=True, text=True, timeout=45,
        )

    first = generate(10, "--limit", "1")
    assert first.returncode == 0, first.stdout + first.stderr
    (record,) = read_index(root)
    assert record["count"] == 2  # bank share of the default tiny target

    conflict = generate(1)
    assert conflict.returncode == 2 and "target 10" in conflict.stderr
    assert read_index(root) == [record]

    resumed = generate(10)
    assert resumed.returncode == 0, resumed.stdout + resumed.stderr
    records = read_index(root)
    expected = {spec.name: spec.count for spec in plan(10, shard_size=5)}
    assert {r["shard"]: r["count"] for r in records} == expected
    assert sum(r["count"] for r in records) == 10

    finished = generate(10)
    assert finished.returncode == 0 and "Nothing to do" in finished.stdout
    assert read_index(root) == records
