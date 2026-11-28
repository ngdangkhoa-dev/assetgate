"""Built-in license database, in plain language.

Levels:
- ``ok``          — fine to ship commercially, nothing special to do.
- ``attribution`` — fine to ship commercially, but you MUST credit the author.
- ``block``       — blocks a commercial release (NonCommercial family).
- ``review``      — depends on context; a human has to look before shipping.
"""

from __future__ import annotations

LICENSES = {
    "CC0": {
        "label": "CC0 1.0 — Public Domain",
        "commercial": True,
        "attribution": False,
        "level": "ok",
        "summary": "Public domain. Use it for anything, no credit required.",
    },
    "CC-BY": {
        "label": "Creative Commons Attribution 4.0",
        "commercial": True,
        "attribution": True,
        "level": "attribution",
        "summary": "Use it commercially — you must credit the author.",
    },
    "CC-BY-SA": {
        "label": "Creative Commons Attribution-ShareAlike 4.0",
        "commercial": True,
        "attribution": True,
        "level": "attribution",
        "summary": "Commercial use with credit; anything you adapt from it "
                   "must be shared under the same license.",
    },
    "CC-BY-ND": {
        "label": "Creative Commons Attribution-NoDerivatives 4.0",
        "commercial": True,
        "attribution": True,
        "level": "review",
        "summary": "Commercial use with credit, but NO derivatives — fine "
                   "only if you ship it unmodified. Review your use.",
    },
    "CC-BY-NC": {
        "label": "Creative Commons Attribution-NonCommercial 4.0",
        "commercial": False,
        "attribution": True,
        "level": "block",
        "summary": "NonCommercial: credit required and NO commercial use. "
                   "Blocks a commercial release.",
    },
    "CC-BY-NC-SA": {
        "label": "Creative Commons Attribution-NonCommercial-ShareAlike 4.0",
        "commercial": False,
        "attribution": True,
        "level": "block",
        "summary": "NonCommercial + ShareAlike: no commercial use at all. "
                   "Blocks a commercial release.",
    },
    "MIT": {
        "label": "MIT License",
        "commercial": True,
        "attribution": False,
        "level": "ok",
        "summary": "Use it commercially; keep the copyright and license "
                   "notice in your distribution.",
    },
    "Apache-2.0": {
        "label": "Apache License 2.0",
        "commercial": True,
        "attribution": False,
        "level": "ok",
        "summary": "Use it commercially; keep the license and NOTICE file, "
                   "and state significant changes.",
    },
    "proprietary": {
        "label": "Proprietary / purchased asset",
        "commercial": None,
        "attribution": False,
        "level": "review",
        "summary": "All rights reserved, or a store purchase: what you may "
                   "do depends on the terms you bought it under. Check them.",
    },
    "unknown": {
        "label": "Unknown — not recorded",
        "commercial": None,
        "attribution": False,
        "level": "review",
        "summary": "Nobody recorded a license for this asset. Find out "
                   "before you ship it.",
    },
}

# Accepted spellings -> canonical id (case-insensitive).
_ALIASES = {
    "cc0": "CC0",
    "cc-by": "CC-BY",
    "cc-by-sa": "CC-BY-SA",
    "cc-by-nd": "CC-BY-ND",
    "cc-by-nc": "CC-BY-NC",
    "cc-by-nc-sa": "CC-BY-NC-SA",
    "cc by": "CC-BY",
    "cc by-sa": "CC-BY-SA",
    "cc by-nd": "CC-BY-ND",
    "cc by-nc": "CC-BY-NC",
    "cc by-nc-sa": "CC-BY-NC-SA",
    "mit": "MIT",
    "apache": "Apache-2.0",
    "apache-2.0": "Apache-2.0",
    "apache 2.0": "Apache-2.0",
    "proprietary": "proprietary",
    "unknown": "unknown",
}


def normalize_license(text):
    """Return the canonical license id for a user-supplied spelling, or None."""
    if not text:
        return None
    key = " ".join(str(text).strip().lower().replace("_", "-").split())
    key = key.replace("cc by", "cc-by").replace("cc-by", "cc-by")
    return _ALIASES.get(key) or _ALIASES.get(key.replace("-", " "))


def license_info(license_id):
    """Info dict for a license id; unknown ids fall back to 'unknown'."""
    return LICENSES.get(license_id) or LICENSES["unknown"]


def level_of(license_id):
    return license_info(license_id)["level"]


def needs_attribution(license_id):
    return bool(license_info(license_id)["attribution"])
