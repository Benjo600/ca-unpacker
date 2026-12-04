import json

from apps.engine import safety


def staged(target, generation, data):
    stage = safety.begin_pack_publish(target, generation)
    (stage / "pack_summary.json").write_text(json.dumps({"generation": generation}))
    (stage / "Report.xlsx").write_bytes(data)
    safety.seal_pack_publish(target, stage, {"pack_summary.json", "Report.xlsx"})
    return stage


def test_precommit_crash_discards_stage_without_touching_previous_pack(tmp_path):
    pack = tmp_path / "live"
    pack.mkdir()
    (pack / "Report.xlsx").write_bytes(b"old export")
    staged(pack, "new", b"new export")
    safety.recover_interrupted_publish(pack, "old")
    assert (pack / "Report.xlsx").read_bytes() == b"old export"
    assert not safety._publish_dir(pack).exists()


def test_committed_crash_between_renames_promotes_only_the_complete_pack(tmp_path):
    pack = tmp_path / "live"
    pack.mkdir()
    (pack / "old-only.xlsx").write_bytes(b"old export")
    staged(pack, "new", b"new export")
    pack.rename(safety._publish_dir(pack) / "previous")
    safety.recover_interrupted_publish(pack, "new")
    assert {entry.name for entry in pack.iterdir()} == {"Report.xlsx", "pack_summary.json"}
    assert (pack / "Report.xlsx").read_bytes() == b"new export"
    safety.recover_interrupted_publish(pack, "new")
