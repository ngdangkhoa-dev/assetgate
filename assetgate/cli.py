"""AssetGate command-line interface.

Run from a project root (where ``assetgate.json`` lives):

    assetgate scan <dir>     walk a folder and (re)build the registry
    assetgate set <path> --license CC-BY --author "..." --source "..."
    assetgate remove <path>  drop an asset from the registry (out of scope)
    assetgate check          report: unknown / blocked / credit-missing
    assetgate credits        generate CREDITS.md
    assetgate gate           release gate: exit 0 = GO, exit 1 = NO-GO
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from . import __version__, core
from .licenses import LICENSES, license_info


def _load_or_die(root="."):
    try:
        return core.load_registry(root)
    except FileNotFoundError:
        print("No assetgate.json here — run `assetgate scan <dir>` first.", file=sys.stderr)
        raise SystemExit(2)
    except (ValueError, json.JSONDecodeError) as exc:
        print(f"Cannot read assetgate.json: {exc}", file=sys.stderr)
        raise SystemExit(2)


def cmd_scan(args):
    root = args.directory
    if not os.path.isdir(root):
        print(f"Not a directory: {root}", file=sys.stderr)
        return 2
    registry, stats = core.scan_project(root)
    path = core.save_registry(root, registry)
    total = len(registry["assets"])
    print(f"Scanned {root}: {total} asset(s) in registry "
          f"({stats['added']} new, {stats['updated']} changed, "
          f"{stats['unchanged']} unchanged)")
    print(f"Registry written to {path}")
    guessed = [rel for rel, e in sorted(registry["assets"].items()) if e.get("license_guess")]
    if guessed:
        print(f"License guessed from notes for {len(guessed)} asset(s) "
              f"(heuristic — verify with `assetgate check`).")
    return 0


def cmd_set(args):
    registry = _load_or_die()
    try:
        entry = core.set_metadata(
            registry, args.path, license_id=args.license, author=args.author,
            source=args.source, note=args.note, credit=args.credit)
    except KeyError:
        print(f"'{args.path}' is not in the registry — run `assetgate scan .` first.",
              file=sys.stderr)
        return 2
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    core.save_registry(".", registry)
    print(f"Updated {entry['path']}: license={entry.get('license')} "
          f"author={entry.get('author') or '-'} source={entry.get('source') or '-'}")
    return 0


def cmd_remove(args):
    registry = _load_or_die()
    if core.remove_entry(registry, args.path):
        core.save_registry(".", registry)
        print(f"Removed {args.path} from the registry (file on disk untouched).")
        return 0
    print(f"'{args.path}' is not in the registry.", file=sys.stderr)
    return 2


def _print_section(title, rows):
    print(f"\n{title} ({len(rows)})")
    if not rows:
        print("  — none —")
    for row in rows:
        print(f"  - {row}")


def cmd_check(args):
    registry = _load_or_die()
    report = core.analyze(registry)
    print(f"AssetGate check — {report['total']} asset(s) in registry")
    print("\nBy license:")
    if not report["by_license"]:
        print("  — none —")
    for lic in sorted(report["by_license"]):
        info = license_info(lic)
        print(f"  {lic:<12} x{report['by_license'][lic]:<3} [{info['level']}] {info['summary']}")
    print("\nBy kind: " + (", ".join(f"{k}={v}" for k, v in sorted(report["by_kind"].items())) or "—"))

    assets = registry["assets"]
    _print_section("UNKNOWN — no license recorded",
                   [rel for rel in report["unknown"]])
    _print_section("BLOCKED — must not ship in a commercial release",
                   [f"{rel} ({assets[rel].get('license')})" for rel in report["blocked"]])
    _print_section("REVIEW — depends on context, a human must look",
                   [f"{rel} ({assets[rel].get('license')})" for rel in report["review"]])
    _print_section("CREDIT MISSING — needs attribution, no credit line yet",
                   [f"{rel} ({assets[rel].get('license')})" for rel in report["credit_missing"]])
    if report["guessed"]:
        _print_section("GUESSED — license detected from a note file (heuristic, verify it)",
                       [f"{rel} -> {assets[rel].get('license')} "
                        f"(from {assets[rel].get('detected_from', '?')}: "
                        f"\"{assets[rel].get('detected_text', '')}\")"
                        for rel in report["guessed"]])
    return 0


def cmd_credits(args):
    registry = _load_or_die()
    text, credited_paths, incomplete = core.build_credits(registry)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(text)
    for rel in credited_paths:
        registry["assets"][rel]["credited"] = True
    core.save_registry(".", registry)
    print(f"Wrote {args.out}: {len(credited_paths)} credited asset(s), "
          f"{len(incomplete)} not fully documented yet.")
    return 0


def cmd_gate(args):
    registry = _load_or_die()
    ok, reasons = core.gate_verdict(registry, allow_unknown=args.allow_unknown)
    report = core.analyze(registry)
    if report["review"]:
        print(f"Note: {len(report['review'])} asset(s) are 'review' level "
              f"(context-dependent) — the gate does not block on them, "
              f"but a human should look (see `assetgate check`).")
    if report["unknown"] and args.allow_unknown:
        print(f"Note: {len(report['unknown'])} unknown-license asset(s) "
              f"downgraded to a warning by --allow-unknown.")
    if ok:
        print(f"GATE: GO — {report['total']} asset(s), nothing blocks this release.")
        return 0
    print("GATE: NO-GO — this release is blocked:")
    for reason in reasons:
        print(f"  {reason}")
    return 1


def build_parser():
    parser = argparse.ArgumentParser(
        prog="assetgate",
        description="Know the license of every asset you ship.")
    parser.add_argument("--version", action="version", version=f"assetgate {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("scan", help="walk a folder and (re)build assetgate.json")
    p.add_argument("directory", nargs="?", default=".")
    p.set_defaults(func=cmd_scan)

    p = sub.add_parser("set", help="record license metadata for one asset")
    p.add_argument("path")
    p.add_argument("--license", dest="license")
    p.add_argument("--author")
    p.add_argument("--source")
    p.add_argument("--note")
    p.add_argument("--credit", help="the credit line shipped for this asset; "
                                    "marks the asset as credited")
    p.set_defaults(func=cmd_set)

    p = sub.add_parser("remove", help="drop an asset from the registry (out of scope)")
    p.add_argument("path")
    p.set_defaults(func=cmd_remove)

    p = sub.add_parser("check", help="report unknown / blocked / credit-missing assets")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("credits", help="generate a credits file from the registry")
    p.add_argument("--out", default="CREDITS.md")
    p.set_defaults(func=cmd_credits)

    p = sub.add_parser("gate", help="release gate: exit 0 = GO, exit 1 = NO-GO")
    p.add_argument("--allow-unknown", action="store_true",
                   help="downgrade unknown licenses to a warning "
                        "(NonCommercial assets still block, always)")
    p.set_defaults(func=cmd_gate)

    p = sub.add_parser("licenses", help="list the built-in license database")
    p.set_defaults(func=lambda _args: _print_licenses())
    return parser


def _print_licenses():
    for license_id, info in LICENSES.items():
        commercial = {True: "yes", False: "NO", None: "depends"}[info["commercial"]]
        print(f"{license_id:<12} [{info['level']:<10}] commercial: {commercial:<7} "
              f"credit required: {'yes' if info['attribution'] else 'no'}")
        print(f"{'':<12} {info['label']} — {info['summary']}")
    return 0


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
