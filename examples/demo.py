"""AssetGate end-to-end demo with stub assets (no real files harmed).

Builds a fake game project in a temp folder:

    models/hero-car.glb    + LICENSE-NOTE.txt saying CC0
    models/evo.glb         + LICENSE-NOTE.txt saying CC BY, with author/source
    audio/theme.mp3        + LICENSE-NOTE.txt saying CC BY-NC  <- the trap
    img/logo.png           (no note at all -> unknown)

Then runs the real CLI: scan -> check -> gate (must be NO-GO: NC + unknown)
-> remove the NC track and identify the logo -> gate (GO) -> credits.

Run:  python examples/demo.py
"""

import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)


def run(args, cwd):
    env = dict(os.environ)
    env["PYTHONPATH"] = REPO
    proc = subprocess.run([sys.executable, "-m", "assetgate"] + args,
                          capture_output=True, text=True, env=env, cwd=cwd)
    print(f"$ assetgate {' '.join(args)}   [exit {proc.returncode}]")
    if proc.stdout.strip():
        print(proc.stdout.rstrip())
    if proc.stderr.strip():
        print(proc.stderr.rstrip(), file=sys.stderr)
    print()
    return proc.returncode


def put(root, rel, content):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    mode = "wb" if isinstance(content, bytes) else "w"
    with open(path, mode) as fh:
        fh.write(content)


def main():
    root = tempfile.mkdtemp(prefix="assetgate-demo-")
    print(f"Fake project: {root}\n")

    put(root, "models/hero-car.glb", b"glTF-stub-hero-car")
    put(root, "models/LICENSE-NOTE.txt",
        "License: CC0 1.0 — public domain\nAuthor: Kenney\nSource: kenney.nl\n")
    put(root, "cars/evo.glb", b"glTF-stub-evo")
    put(root, "cars/LICENSE-NOTE.txt",
        "Mitsubishi Lancer Evolution IX\nLicense: CC BY 4.0\n"
        "Author: benitkibabu\nSource: sketchfab.com/benitkibabu\n")
    put(root, "audio/theme.mp3", b"ID3-stub-theme")
    put(root, "audio/LICENSE-NOTE.txt",
        "License: CC BY-NC 4.0 (NonCommercial)\nAuthor: Indie Composer\n"
        "Source: opengameart.org\n")
    put(root, "img/logo.png", b"\x89PNG-stub")

    print("=== 1. scan ===")
    run(["scan", "."], root)

    print("=== 2. check ===")
    run(["check"], root)

    print("=== 3. gate — expect NO-GO (NC track + unknown logo) ===")
    code = run(["gate"], root)
    assert code == 1, "gate should have blocked the release"

    print("=== 4. fix: drop the NC track from scope, identify the logo ===")
    run(["remove", "audio/theme.mp3"], root)
    os.remove(os.path.join(root, "audio/theme.mp3"))
    run(["set", "img/logo.png", "--license", "proprietary",
         "--author", "K-tech", "--source", "drawn in-house",
         "--note", "our own logo; proprietary is review-level, not a block"], root)

    print("=== 5. gate again — expect GO ===")
    code = run(["gate"], root)
    assert code == 0, "gate should pass now"

    print("=== 6. credits ===")
    run(["credits"], root)
    with open(os.path.join(root, "CREDITS.md"), encoding="utf-8") as fh:
        print(fh.read())

    print("Demo OK: NO-GO while the NC track was in scope, GO after the fix, "
          "credits generated.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
