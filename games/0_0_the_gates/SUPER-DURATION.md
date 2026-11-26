# Super duration / payout contract — approved 2026-11-26

## Targets and units

- Every Super bonus with **30+ actually played free spins** must return **at least 500x base bet from free spins alone**. Entry/Key credits cannot satisfy this floor.
- Conditional on receiving Super, **P(30+ played spins) <=1%**, in every natural/bought route, including both Mystery modes.
- Interpretation of “most 20+ rounds recoup the Super cost”: **at least80%** of Super bonuses with20+ played free spins return >=300x base bet from free spins alone. This is stronger than counting entry credit. It refers to the300x direct Super buy price, not the400x Mystery purchase price.
- Preserve96.1% RTP per paid mode, original costs/tier-selection mixes, paytable, cap25000x, inner extra-spin/boost/Wild odds, existing tail/concentration and shared-plan safeguards.

## Required offline odds revision

On the retained pilot support, the old5% eligible retrigger reward target was infeasible with the approved <=1%30+ cap, even without the80% recoup goal. An explicit Super-only target revision is used: eligible reward mix44.5% additive,15% multiply,25% sticky Wild,15% extra spin,0.5% retrigger. When all sticky slots are occupied, remove Wild and renormalize the other kinds by0.75. Hidden reward odds remain unchanged. Inner values and+15 retrigger size remain unchanged.

This is a weighted whole-library reward-frequency target, not a promise of independent per-gate live RNG. Existing evaluated payouts/events remain authoritative. No awarded spins are truncated; no frontend payout is created.

## Hard exclusion, not tiny unsafe weights

Positive LUT weights are required. Therefore unsafe Super paths cannot remain at a tiny positive floor. Remove those paths consistently from canonical/Feature shared support, keeping original private plan IDs and retained events/payouts. Published book IDs are remapped contiguously and mappings recorded. Refit all affected paid routes, then rebuild Extreme from the rebalanced six-mode package.

The original v14 pilot and accepted libraries are never overwritten. Build into temporary staging, validate the complete seven-mode replacement, then replace only the current candidate with a recovery copy retained outside the canonical game directory.

## Commands

From math-sdk (numpy/scipy/zstandard environment):

```sh
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
env/bin/python -B -m unittest discover -s games/0_0_the_gates -p test_super_duration.py -v
env/bin/python -B games/0_0_the_gates/build_super_duration.py \
  --base-library games/0_0_the_gates_v14/library-v14-proposed-20261102 \
  --output /private/tmp/gates-super-six-candidate
env/bin/python -B games/0_0_the_gates/build_mystery_extreme.py \
  --base-library /private/tmp/gates-super-six-candidate \
  --output /private/tmp/gates-super-seven-candidate
env/bin/python -B games/0_0_the_gates/validate_super_duration.py \
  --library /private/tmp/gates-super-seven-candidate --full-replay \
  --draws 20000000 --output /private/tmp/super-final-validation.json
```

Output folders must not already exist. The dedicated validator supports filtered/variable shared support; legacy validators assuming equal pool counts are not the publication gate for this revision.

## Release limits

The available source is a local v14 pilot, not a confirmed deployed production package. Exact weighted laws and full event replay are distinct from sampled finite-LUT selections and from independent fresh gameplay simulation. No live-RGS/Studio acceptance, strict quarter-unit compatibility or browser/physical-device sign-off is implied. Frontend rule copy must ship with this matching math package, never alone against the previous version.
