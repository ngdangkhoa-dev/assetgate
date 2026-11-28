# AssetGate 🚧

**Know the license of every asset you ship.**

Game and app developers collect assets from everywhere — Sketchfab, CC
libraries, asset-store packs, a friend of a friend. Months later, at release
time, nobody remembers which model was CC-BY, which song was
**NonCommercial**, and who was supposed to be credited. One NC asset in a
commercial release is a takedown (or worse) waiting to happen.

AssetGate keeps a **license registry** for your project and acts as a
**release gate**: it scans your folders, records what license every asset
is under, generates your credits file, and refuses to say "GO" while a
blocking asset is still in scope.

Pure Python standard library. No dependencies, no accounts, no telemetry.

## Quickstart

```bash
pip install .            # or: pip install assetgate
cd my-game
assetgate scan .         # walk the project, build assetgate.json
assetgate check          # what is unknown, blocked, or missing credit?
assetgate set models/evo.glb --license CC-BY --author "benitkibabu" --source "sketchfab.com/benitkibabu"
assetgate gate           # exit 0 = GO, exit 1 = NO-GO (wire it into your build)
assetgate credits        # generate CREDITS.md from the registry
```

## How it works

1. **`scan`** walks the tree and registers every asset file it recognises —
   3D models (`.glb .gltf .fbx .obj .blend`…), images, audio, fonts, and
   other game files — with kind, size and sha256. Re-running scan never
   throws away metadata you recorded; it only adds new files and refreshes
   hashes. If an asset's folder contains a `LICENSE-NOTE.txt` or
   `LICENSE.txt`, AssetGate reads it and *suggests* a license (see
   "Honest limitations" — it is a heuristic, and the exact line it matched
   is stored so you can verify).
2. **`set`** records the facts by hand: license, author, source, note, and
   the credit line you ship (`--credit`).
3. **`check`** prints the three lists that matter: **unknown** (no license
   recorded), **blocked** (NonCommercial family — must not ship in a
   commercial release), and **credit missing** (attribution required, no
   credit line yet) — plus a "review" list for context-dependent licenses.
4. **`credits`** generates `CREDITS.md`, grouped by license, one line per
   fully documented asset (`file — author — license — source`). Assets
   missing information are listed honestly at the end instead of being
   silently dropped. Generating credits marks those assets as credited.
5. **`gate`** is the release gate: exit **1** while anything is blocked or
   unknown. `--allow-unknown` downgrades unknowns to a warning —
   NonCommercial assets block **absolutely**, no flag overrides them.
   **`remove <path>`** takes an asset out of scope without deleting the
   file (you replaced it, or it is not shipping).

## Built-in license database

| License | Commercial? | Credit? | Level |
|---|---|---|---|
| CC0 | yes | no | OK |
| CC-BY | yes | **yes** | needs credit |
| CC-BY-SA | yes | **yes** (+ share-alike) | needs credit |
| CC-BY-ND | yes, unmodified only | **yes** | review |
| CC-BY-NC | **NO** | yes | **BLOCKS release** |
| CC-BY-NC-SA | **NO** | yes | **BLOCKS release** |
| MIT | yes | keep the notice | OK |
| Apache-2.0 | yes | keep license + NOTICE | OK |
| proprietary | depends on your purchase | — | review |
| unknown | ? | ? | blocks the gate |

Run `assetgate licenses` for the plain-language summary of each.

## Demo

`examples/demo.py` builds a fake project — a CC0 car, a CC-BY car, a logo
nobody documented, and a **CC BY-NC music track hiding in the audio
folder** — then runs the full flow: the gate says NO-GO, the NC track is
taken out of scope, the gate says GO, and credits are generated.

```bash
python examples/demo.py
```

## Honest limitations

- **License detection from note files is a heuristic.** It matches simple
  text patterns ("CC BY", "NonCommercial", …) and stores the matched line
  as `detected_text` in the registry so a human can check it. It is a
  suggestion, never proof. Verify before you rely on it.
- AssetGate tracks what *you* record. It cannot know that a file labelled
  CC-BY on some site was actually ripped from a commercial game — no tool
  can. It makes the bookkeeping impossible to forget, not the judgement
  unnecessary.
- The license database is a plain-language summary for everyday
  bookkeeping, **not legal advice**.

## Tiếng Việt

AssetGate là sổ đăng ký bản quyền asset cho project game/app: quét thư
mục, ghi lại từng asset thuộc license gì, ai là tác giả, nguồn ở đâu; tự
sinh file ghi công (CREDITS.md); và làm **cổng chặn trước phát hành** —
còn asset cấm thương mại (họ NC) hoặc chưa rõ license là cổng báo NO-GO,
không cho qua. Nhận diện license từ file LICENSE-NOTE đi kèm asset chỉ là
**suy đoán theo luật đơn giản**, luôn kèm dòng gốc đã khớp để người dùng
tự kiểm chứng.

## License

MIT © 2026 Nguyen Dang Khoa / K-tech. Part of a family of small,
single-purpose tools for the AI-assisted development workflow, alongside
BossEye (visual acceptance gate), UndoAI, AIReview, ContextMeter and
Checkpoint.
