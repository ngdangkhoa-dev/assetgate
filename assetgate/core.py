"""AssetGate core: scan a project, keep a license registry, check and gate it.

The registry is a single JSON file, ``assetgate.json``, in the project root.
All paths stored in it are relative to that root and use forward slashes.
Only the Python standard library is used.
"""

from __future__ import annotations

import hashlib
import json
import os
import re

from .licenses import LICENSES, level_of, license_info, needs_attribution, normalize_license

REGISTRY_NAME = "assetgate.json"
REGISTRY_VERSION = 1

KIND_BY_EXT = {}
for _ext in (".glb", ".gltf", ".fbx", ".obj", ".blend", ".dae", ".max", ".ma", ".mb", ".mesh"):
    KIND_BY_EXT[_ext] = "3d"
for _ext in (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tga", ".psd", ".xcf", ".svg"):
    KIND_BY_EXT[_ext] = "image"
for _ext in (".mp3", ".wav", ".ogg", ".flac", ".m4a", ".mid", ".midi"):
    KIND_BY_EXT[_ext] = "audio"
for _ext in (".ttf", ".otf", ".woff", ".woff2"):
    KIND_BY_EXT[_ext] = "font"
for _ext in (".mp4", ".webm", ".mov", ".tscn", ".tres", ".gdshader", ".shader", ".anim", ".aup", ".flp"):
    KIND_BY_EXT[_ext] = "other"

SKIP_DIRS = {
    ".git", ".hg", ".svn", "__pycache__", "node_modules",
    ".venv", "venv", ".mypy_cache", ".pytest_cache", ".idea", ".vscode",
}

NOTE_FILE_NAMES = ("LICENSE-NOTE.txt", "LICENSE.txt", "license-note.txt", "license.txt")

# ---------------------------------------------------------------------------
# License-note detection (HEURISTIC — simple substring rules, most specific
# first). Whatever it finds is recorded as a *guess* together with the exact
# line it matched, so a human can verify it. It never claims certainty.
# ---------------------------------------------------------------------------
DETECT_RULES = [
    (re.compile(r"cc[\s-]*by[\s-]*nc[\s-]*sa|noncommercial[\s-]*sharealike", re.I), "CC-BY-NC-SA"),
    (re.compile(r"cc[\s-]*by[\s-]*nc\b|noncommercial", re.I), "CC-BY-NC"),
    (re.compile(r"cc[\s-]*by[\s-]*sa|sharealike", re.I), "CC-BY-SA"),
    (re.compile(r"cc[\s-]*by[\s-]*nd|no[\s-]*derivatives|noderivatives", re.I), "CC-BY-ND"),
    (re.compile(r"\bcc0\b|public\s+domain", re.I), "CC0"),
    (re.compile(r"apache\s+(license\s+)?2\.0|apache-2\.0", re.I), "Apache-2.0"),
    (re.compile(r"\bmit\s+license\b", re.I), "MIT"),
    (re.compile(r"cc[\s-]*by\b|creative\s+commons\s+attribution|\battribution\b", re.I), "CC-BY"),
]
_AUTHOR_RE = re.compile(r"^\s*(?:author|creator|artist|by)\s*[:\-–]\s*(.+?)\s*$", re.I | re.M)
_SOURCE_RE = re.compile(r"^\s*(?:source|url|from)\s*[:\-–]\s*(.+?)\s*$", re.I | re.M)


def detect_from_note_text(text):
    """Guess license/author/source from a license note's text.

    Returns a dict (possibly empty). Every guess carries ``detected_text`` —
    the exact line the license rule matched — so it can be checked by a human.
    """
    guess = {}
    for line in text.splitlines():
        for pattern, license_id in DETECT_RULES:
            if pattern.search(line):
                guess["license"] = license_id
                guess["detected_text"] = line.strip()
                break
        if "license" in guess:
            break
    m = _AUTHOR_RE.search(text)
    if m:
        guess["author"] = m.group(1).strip()
    m = _SOURCE_RE.search(text)
    if m:
        guess["source"] = m.group(1).strip()
    return guess


def _note_guess_for_dir(dirpath, cache):
    """Detection guess from a LICENSE note sitting in *dirpath* (cached)."""
    key = str(dirpath)
    if key in cache:
        return cache[key]
    guess = {}
    for name in NOTE_FILE_NAMES:
        candidate = os.path.join(dirpath, name)
        if os.path.isfile(candidate):
            try:
                with open(candidate, "r", encoding="utf-8", errors="replace") as fh:
                    guess = detect_from_note_text(fh.read())
                if guess:
                    guess["detected_from"] = name
            except OSError:
                guess = {}
            break
    cache[key] = guess
    return guess


# ---------------------------------------------------------------------------
# Registry I/O
# ---------------------------------------------------------------------------

def registry_path(root):
    return os.path.join(str(root), REGISTRY_NAME)


def load_registry(root):
    path = registry_path(root)
    if not os.path.isfile(path):
        return {"version": REGISTRY_VERSION, "assets": {}}
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict) or "assets" not in data:
        raise ValueError(f"{path} is not an AssetGate registry")
    return data


def save_registry(root, registry):
    path = registry_path(root)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(registry, fh, indent=2, ensure_ascii=False, sort_keys=True)
        fh.write("\n")
    return path


def _sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def classify(path):
    ext = os.path.splitext(path)[1].lower()
    return KIND_BY_EXT.get(ext)


# ---------------------------------------------------------------------------
# scan
# ---------------------------------------------------------------------------

def scan_project(root):
    """Walk *root*, (re)build the registry, preserving recorded metadata.

    Returns (registry, stats) where stats counts added/updated/unchanged.
    Existing entries keep their license/author/source/note; only size and
    sha256 are refreshed. A license-note guess is applied only to entries
    that do not have a license yet.
    """
    root = str(root)
    try:
        registry = load_registry(root)
    except (ValueError, json.JSONDecodeError):
        registry = {"version": REGISTRY_VERSION, "assets": {}}
    assets = registry.setdefault("assets", {})
    stats = {"added": 0, "updated": 0, "unchanged": 0}
    note_cache = {}

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
        for name in sorted(filenames):
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            if rel == REGISTRY_NAME:
                continue
            kind = classify(name)
            if kind is None:
                continue
            size = os.path.getsize(full)
            digest = _sha256_of(full)
            entry = assets.get(rel)
            if entry is None:
                entry = {
                    "path": rel,
                    "kind": kind,
                    "size": size,
                    "sha256": digest,
                    "license": "unknown",
                    "author": "",
                    "source": "",
                    "note": "",
                    "credited": False,
                }
                assets[rel] = entry
                stats["added"] += 1
                changed = True
            else:
                changed = entry.get("size") != size or entry.get("sha256") != digest
                entry["kind"] = kind
                entry["size"] = size
                entry["sha256"] = digest
                stats["updated" if changed else "unchanged"] += 1
            if changed or entry.get("license") in (None, "", "unknown"):
                guess = _note_guess_for_dir(dirpath, note_cache)
                if guess.get("license") and entry.get("license") in (None, "", "unknown"):
                    entry["license"] = guess["license"]
                    entry["license_guess"] = True
                    entry["detected_from"] = guess.get("detected_from", "")
                    entry["detected_text"] = guess.get("detected_text", "")
                    if guess.get("author") and not entry.get("author"):
                        entry["author"] = guess["author"]
                    if guess.get("source") and not entry.get("source"):
                        entry["source"] = guess["source"]
    registry["version"] = REGISTRY_VERSION
    return registry, stats


# ---------------------------------------------------------------------------
# set / remove
# ---------------------------------------------------------------------------

def set_metadata(registry, rel_path, license_id=None, author=None, source=None,
                 note=None, credit=None):
    """Update one registry entry. Returns the entry. Raises KeyError if the
    path is not in the registry and ValueError for a bad license id."""
    assets = registry.setdefault("assets", {})
    rel = rel_path.replace(os.sep, "/")
    entry = assets.get(rel)
    if entry is None:
        raise KeyError(rel)
    if license_id is not None:
        canonical = normalize_license(license_id)
        if canonical is None:
            raise ValueError(
                f"unknown license '{license_id}'. Known: {', '.join(LICENSES)}")
        entry["license"] = canonical
        entry.pop("license_guess", None)
        entry.pop("detected_from", None)
        entry.pop("detected_text", None)
    if author is not None:
        entry["author"] = author
    if source is not None:
        entry["source"] = source
    if note is not None:
        entry["note"] = note
    if credit is not None:
        entry["credit_line"] = credit
        entry["credited"] = True
    return entry


def remove_entry(registry, rel_path):
    rel = rel_path.replace(os.sep, "/")
    return registry.setdefault("assets", {}).pop(rel, None) is not None


# ---------------------------------------------------------------------------
# check / gate
# ---------------------------------------------------------------------------

def analyze(registry):
    """Sort every asset into the lists `check` and `gate` care about."""
    assets = registry.get("assets", {})
    result = {
        "total": len(assets),
        "by_license": {},
        "by_kind": {},
        "unknown": [],        # no license recorded
        "blocked": [],        # NonCommercial family — blocks a commercial release
        "review": [],         # context-dependent (ND, proprietary)
        "credit_missing": [], # needs attribution but has no credit line yet
        "guessed": [],        # license came from heuristic note detection
    }
    for rel in sorted(assets):
        entry = assets[rel]
        lic = entry.get("license") or "unknown"
        result["by_license"][lic] = result["by_license"].get(lic, 0) + 1
        kind = entry.get("kind", "other")
        result["by_kind"][kind] = result["by_kind"].get(kind, 0) + 1
        if entry.get("license_guess"):
            result["guessed"].append(rel)
        if lic == "unknown":
            result["unknown"].append(rel)
        level = level_of(lic)
        if level == "block":
            result["blocked"].append(rel)
        elif level == "review" and lic != "unknown":
            result["review"].append(rel)
        if needs_attribution(lic) and not entry.get("credited"):
            result["credit_missing"].append(rel)
    return result


def gate_verdict(registry, allow_unknown=False):
    """(ok, reasons) — ok is True when the release may proceed."""
    report = analyze(registry)
    reasons = []
    for rel in report["blocked"]:
        lic = registry["assets"][rel].get("license")
        reasons.append(f"BLOCKED  {rel} — {lic}: {license_info(lic)['summary']}")
    if report["unknown"] and not allow_unknown:
        for rel in report["unknown"]:
            reasons.append(f"UNKNOWN  {rel} — no license recorded")
    return (not reasons), reasons


# ---------------------------------------------------------------------------
# credits
# ---------------------------------------------------------------------------

def build_credits(registry):
    """Render CREDITS.md text. Returns (text, credited_paths, incomplete).

    An asset counts as fully documented when it has a known license, an
    author and a source. Fully documented assets get a credit line grouped
    by license; the rest are listed under 'Not enough information yet'.
    """
    assets = registry.get("assets", {})
    by_license = {}
    incomplete = []
    credited_paths = []
    for rel in sorted(assets):
        entry = assets[rel]
        lic = entry.get("license") or "unknown"
        missing = []
        if lic == "unknown":
            missing.append("license")
        if not entry.get("author"):
            missing.append("author")
        if not entry.get("source"):
            missing.append("source")
        if missing:
            incomplete.append((rel, missing))
            continue
        by_license.setdefault(lic, []).append(entry)
        credited_paths.append(rel)

    lines = ["# Credits", "",
             "Asset credits for this project, generated by AssetGate.", ""]
    for lic in sorted(by_license, key=lambda x: (level_of(x), x)):
        info = license_info(lic)
        lines.append(f"## {lic} — {info['label']}")
        lines.append("")
        for entry in by_license[lic]:
            name = os.path.basename(entry["path"])
            lines.append(f"- {name} — {entry['author']} — {lic} — {entry['source']}")
        lines.append("")
    if incomplete:
        lines.append("## Not enough information yet")
        lines.append("")
        lines.append("These assets are in the registry but cannot be credited "
                     "properly until the missing fields are filled in "
                     "(`assetgate set <path> ...`).")
        lines.append("")
        for rel, missing in incomplete:
            lines.append(f"- {rel} (missing: {', '.join(missing)})")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n", credited_paths, incomplete
