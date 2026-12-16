# DEGEN —1000x Feature spin, books first

## Required product contract

- Published mode ID:`DEGEN`; price1000× the selected base bet.
- Active multiplier1000× at the first `spinStart`, before any winning connection.
- One paid base-game spin including its legal cascades. Ordinary additive Gates
  open on every third winning cascade and add to the already active1000×.
- Existing pay-anywhere paytable, gravity and whole-spin retroactive multiplier rules.
- A1000× MULTIPLIER is guaranteed, NOT a1000× minimum payout. Blank rounds possible.
- RTP96.1%, mean961× base bet; maximum payout25,000× base bet (=25× purchase price).
- No Keys, sticky Wilds or Free Spins in this standalone feature spin. This is the
  explicit single-spin interpretation; it does not modify any original bonus route.
-100,000 distinct evaluated outcomes, no outcome clones; positive uint64 weights.
-Frontend work is deferred because the user explicitly requested books first.

## Engineering assumptions / risk defaults

Numeric volatility/hit/max-frequency targets were not supplied. These are conservative
new-mode defaults, not user-promised metrics and not modifications to the old7 modes:
maximum-win probability1/250,000; positive exact-payout mass<=3%; P(>=5,000×)<=0.9%,
P(>=10,000×)<=0.45%, P(>=20,000×)<=0.03%; CVaR(worst0.1%)<=20,000× base bet.
All ten paying symbols remain reachable. Prior bonus premium25%/70%/2% floors are
conditional on actual bonuses; this is one paid nonbonus spin, not a bonus.

## Mechanics / verification

`degen1000.py` constructs each complete reveal/refill proposal before evaluation.
The frozen ordinary `Round.spin` awards it from `BonusState(1000, True)`. A separate
ordered validator re-evaluates boards/paytable, gravity, every cascade, earned Gate,
additive reward, cap, whole-spin payout and terminal amounts; it rejects Keys/bonus
or extra-spin events. Generator, publication and independent public scan all replay
all outcomes; event-stream SHA256 establishes100,000 genuinely distinct paths.

`build_degen1000.py` freezes sources/seed, generates resumable500-row chunks, fits
integer weights against unchanged evaluated payouts, and publishes single-frame
Zstd with a2MiB window. Fitting groups real outcomes only for LP efficiency; every
original outcome retains its own row/ID/board and positive weight. No fake duplicates.

Exact finite-LUT RTP is recomputed with integers/Fractions; the target is exactly
961/1000.20M fixed-seed multinomial selections exercise the published finite LUT.
This is not20M fresh engine spins, not live RGS testing, not Studio approval.

## Commands

Run from the canonical game directory using repository `env/bin/python`:

```sh
python -m unittest test_degen1000 -v
python build_degen1000.py prepare --stage degen-staging \
  --engine-source mystery-staging/source_snapshot \
  --previous-bundle <verified-Mystery-release>
python build_degen1000.py generate --stage degen-staging --workers 6
python build_degen1000.py fit --stage degen-staging
python build_degen1000.py publish --stage degen-staging
python build_degen1000.py verify --stage degen-staging
python build_degen1000.py export --stage degen-staging --destination <new-Downloads-folder>
```

## Delivery boundary

The prior seven large book/CSV files were absent locally when this task began.
Their accepted metadata/manifests remain, but missing payloads are not fabricated
or called an upload-ready8-mode package. Deliver only the newmode books/CSV,
mode definition and a candidate8-mode index. Retrieve/reuse the accepted7 mode
files before combining. Old7 modes' filenames/costs and published hashes are
preserved in provenance. No prior accepted files or frontend source are modified.
