# Mystery Extreme — separate 400x buy

Approved 2026-11-26: add MYSTERY_EXTREME at the same 400x price as old MYSTERY, with 50% Normal / 35% Super / 15% Hidden and a separate payout distribution. Original six modes must not change.

## Economics

At existing tier whole-round means 96.1x / 288.3x / 4708.9x, this mix returns 855.29x, or 213.8225% RTP at 400x cost. Those same conditional laws cannot serve the new mode at 96.1% RTP.

This implementation retains original Normal/Super conditional distributions exactly, reweights ONLY the new mode's Hidden distribution to 47089/30 (~1569.633333x whole-round mean), and keeps the old Mystery and natural/direct routes unchanged. New mode mean is exactly 384.4x at 400x cost =96.1% RTP. Books/IDs/events/evaluated payouts are unchanged; offline integer selection weights alone differ. The reduction is disclosed in frontend buy/rules copy. More Hidden selections do not promise bigger winnings.

## Builder and gates

`build_mystery_extreme.py` requires an explicitly selected verified shared-pool v13/v14 package with retained pools and source_snapshot. It refuses incompatible older independent pools or an existing output directory. This deliberately does not guess which deployed operator package is active.

- Full new-mode event replay; retained metadata rederived and checked.
- Exact positive integer weights, safe lookup scale, exact 50/35/15 and 96.1% RTP.
- Original paytable, 25000x cap, per-tier reward/experience/concentration rules.
- Original conditional tier max-win masses retained; overall new-mode max odds are consequently different and reported, not assumed equal to old Mystery.
- New-mode 5000x/10000x/20000x tail budgets and 0.1% CVaR limit preserved.
- Normal/Super conditional distributions scaled exactly, without rounding.
- All original six books/lookup pairs hashed byte-identical and source library unchanged.
- New-mode book bytes reused unchanged; no truncation of awarded spins or frontend-created payouts.
- Seven-mode index, frontend config, bookshelf config, forces and hashes written consistently.

## Reproduce local candidate

From math-sdk, using the environment with numpy/scipy/zstandard:

```sh
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
env/bin/python -B -m unittest discover -s games/0_0_the_gates -p test_mystery_extreme.py -v
env/bin/python -B games/0_0_the_gates/build_mystery_extreme.py \
  --base-library games/0_0_the_gates_v14/library-v14-proposed-20261102 \
  --output games/0_0_the_gates/candidate-mystery-extreme
```

One candidate inside the canonical game directory; no new versioned game source tree. Existing accepted libraries remain intact. Do not silently replace the accepted deployment or mix new lookups with different book files.

## Release limitations

The available v14 input is a local 3000-per-tier pilot, not a confirmed deployed/production-approved package. This candidate is NOT an upload or release approval. Confirm the active base package, run the agreed production-volume pipeline and platform compatibility/RGS acceptance before deploying the frontend with the new mode. Existing quarter-unit compatibility is not cleared or silently rounded away.

Superseded 2026-11-26: the user approved 30+ actual Super spins / minimum 500x bonus-only payout / <=1%, plus a goal that most20+ rounds recoup the300x Super cost. See SUPER-DURATION.md. Rebuild the six shared routes first, then use this Extreme builder; it detects and retains the approved source Super policy. Never rebuild Extreme from the older uncorrected Super candidate when publishing this revision.
