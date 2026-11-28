"""AssetGate tests — all run against real temp directories and the real CLI."""

import json
import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from assetgate import core  # noqa: E402
from assetgate.cli import main  # noqa: E402


def write(path, content=b"x"):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, str):
        content = content.encode("utf-8")
    path.write_bytes(content)


@pytest.fixture()
def project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return tmp_path


# ---------------------------------------------------------------- scan

def test_scan_classifies_by_extension(project):
    write(project / "models" / "car.glb")
    write(project / "models" / "bike.fbx")
    write(project / "img" / "logo.png")
    write(project / "snd" / "engine.ogg")
    write(project / "snd" / "horn.mp3")
    write(project / "fonts" / "ui.ttf")
    write(project / "video" / "intro.mp4")
    write(project / "code" / "main.py", "print('not an asset')")
    registry, stats = core.scan_project(".")
    assets = registry["assets"]
    assert stats["added"] == 7
    assert assets["models/car.glb"]["kind"] == "3d"
    assert assets["models/bike.fbx"]["kind"] == "3d"
    assert assets["img/logo.png"]["kind"] == "image"
    assert assets["snd/engine.ogg"]["kind"] == "audio"
    assert assets["fonts/ui.ttf"]["kind"] == "font"
    assert assets["video/intro.mp4"]["kind"] == "other"
    assert "code/main.py" not in assets
    entry = assets["models/car.glb"]
    assert entry["size"] == 1 and len(entry["sha256"]) == 64
    assert entry["license"] == "unknown"


def test_rescan_preserves_metadata(project):
    write(project / "car.glb")
    registry, _ = core.scan_project(".")
    core.set_metadata(registry, "car.glb", license_id="CC-BY",
                      author="Jane", source="sketchfab")
    core.save_registry(".", registry)
    write(project / "extra.png")  # a brand-new asset appears
    registry2, stats = core.scan_project(".")
    kept = registry2["assets"]["car.glb"]
    assert kept["license"] == "CC-BY" and kept["author"] == "Jane"
    assert kept["source"] == "sketchfab"
    assert stats["added"] == 1 and "extra.png" in registry2["assets"]


# ---------------------------------------------------------------- detection

def test_detect_cc_by_from_note(project):
    write(project / "hero" / "hero.glb")
    write(project / "hero" / "LICENSE-NOTE.txt",
          "License: CC BY 4.0\nAuthor: Benit Kibabu\nSource: sketchfab.com/benit\n")
    registry, _ = core.scan_project(".")
    entry = registry["assets"]["hero/hero.glb"]
    assert entry["license"] == "CC-BY"
    assert entry["license_guess"] is True
    assert entry["author"] == "Benit Kibabu"
    assert entry["source"] == "sketchfab.com/benit"
    assert "CC BY" in entry["detected_text"]


def test_detect_cc_by_nc_sa_from_note(project):
    write(project / "track" / "track.fbx")
    write(project / "track" / "LICENSE.txt",
          "Released under CC BY-NC-SA 4.0 — NonCommercial ShareAlike\n")
    registry, _ = core.scan_project(".")
    entry = registry["assets"]["track/track.fbx"]
    assert entry["license"] == "CC-BY-NC-SA"
    assert core.level_of(entry["license"]) == "block"


def test_detection_does_not_override_manual_license(project):
    write(project / "a" / "a.glb")
    write(project / "a" / "LICENSE-NOTE.txt", "License: CC BY\n")
    registry, _ = core.scan_project(".")
    core.set_metadata(registry, "a/a.glb", license_id="CC0")
    core.save_registry(".", registry)
    registry2, _ = core.scan_project(".")
    assert registry2["assets"]["a/a.glb"]["license"] == "CC0"


# ---------------------------------------------------------------- set

def test_set_writes_metadata(project):
    write(project / "car.glb")
    assert main(["scan", "."]) == 0
    assert main(["set", "car.glb", "--license", "cc-by", "--author", "Jane",
                 "--source", "itch.io pack", "--note", "hero car"]) == 0
    registry = core.load_registry(".")
    entry = registry["assets"]["car.glb"]
    assert entry["license"] == "CC-BY"
    assert entry["author"] == "Jane"
    assert entry["source"] == "itch.io pack"
    assert entry["note"] == "hero car"


def test_set_rejects_bad_license(project):
    write(project / "car.glb")
    main(["scan", "."])
    assert main(["set", "car.glb", "--license", "CC-BY-FOO"]) == 2
    assert main(["set", "missing.glb", "--license", "MIT"]) == 2


# ---------------------------------------------------------------- check

def _seed_mixed_project(project):
    write(project / "mystery.glb")                       # unknown
    write(project / "song.mp3")                          # will be NC (blocked)
    write(project / "photo.png")                         # will be CC-BY, uncredited
    write(project / "clean.glb")                         # CC0, fine
    main(["scan", "."])
    main(["set", "song.mp3", "--license", "CC-BY-NC", "--author", "A", "--source", "s",
          "--credit", "Song — A (CC-BY-NC)"])
    main(["set", "photo.png", "--license", "CC-BY", "--author", "B", "--source", "s"])
    main(["set", "clean.glb", "--license", "CC0", "--author", "C", "--source", "s"])


def test_check_lists_all_three_categories(project):
    _seed_mixed_project(project)
    report = core.analyze(core.load_registry("."))
    assert report["total"] == 4
    assert report["unknown"] == ["mystery.glb"]
    assert report["blocked"] == ["song.mp3"]
    assert report["credit_missing"] == ["photo.png"]
    assert report["by_license"]["CC0"] == 1


def test_check_cli_prints_sections(project, capsys):
    _seed_mixed_project(project)
    assert main(["check"]) == 0
    out = capsys.readouterr().out
    assert "UNKNOWN" in out and "BLOCKED" in out and "CREDIT MISSING" in out
    assert "song.mp3" in out and "mystery.glb" in out


# ---------------------------------------------------------------- credits

def test_credits_lines_and_incomplete_section(project):
    _seed_mixed_project(project)
    assert main(["credits"]) == 0
    text = (project / "CREDITS.md").read_text(encoding="utf-8")
    assert "- photo.png — B — CC-BY — s" in text
    assert "- clean.glb — C — CC0 — s" in text
    assert "## Not enough information yet" in text
    assert "mystery.glb (missing: license, author, source)" in text
    # credited assets are now marked, so check no longer flags photo.png
    report = core.analyze(core.load_registry("."))
    assert report["credit_missing"] == []


# ---------------------------------------------------------------- gate

def test_gate_blocks_nc(project):
    _seed_mixed_project(project)
    assert main(["gate"]) == 1
    ok, reasons = core.gate_verdict(core.load_registry("."))
    assert not ok and any("song.mp3" in r for r in reasons)


def test_gate_go_when_clean(project):
    write(project / "a.glb")
    write(project / "b.png")
    main(["scan", "."])
    main(["set", "a.glb", "--license", "CC0", "--author", "A", "--source", "s"])
    main(["set", "b.png", "--license", "MIT", "--author", "B", "--source", "s"])
    assert main(["gate"]) == 0


def test_gate_unknown_blocks_unless_allowed(project):
    write(project / "a.glb")
    main(["scan", "."])
    assert main(["gate"]) == 1                      # unknown blocks by default
    assert main(["gate", "--allow-unknown"]) == 0   # downgraded to a warning


def test_gate_allow_unknown_still_blocks_nc(project):
    write(project / "a.glb")
    main(["scan", "."])
    main(["set", "a.glb", "--license", "CC-BY-NC-SA", "--author", "A", "--source", "s"])
    assert main(["gate", "--allow-unknown"]) == 1   # NC blocks absolutely


def test_remove_takes_asset_out_of_scope(project):
    _seed_mixed_project(project)
    assert main(["remove", "song.mp3"]) == 0
    assert main(["remove", "mystery.glb"]) == 0
    assert main(["gate"]) == 0


def test_registry_file_is_valid_json_on_disk(project):
    write(project / "a.glb")
    main(["scan", "."])
    data = json.loads((project / "assetgate.json").read_text(encoding="utf-8"))
    assert data["assets"]["a.glb"]["path"] == "a.glb"


def test_cli_runs_as_module(project):
    write(project / "a.glb")
    env = dict(os.environ)
    env["PYTHONPATH"] = os.path.join(os.path.dirname(__file__), "..")
    proc = subprocess.run([sys.executable, "-m", "assetgate", "scan", "."],
                          capture_output=True, text=True, env=env, cwd=project)
    assert proc.returncode == 0 and "1 asset(s)" in proc.stdout
