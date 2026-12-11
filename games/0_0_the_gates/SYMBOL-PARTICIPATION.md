# Bonus symbol participation — 2026-12-11

## Approved contract

Count each evaluated `cascadeWin.wins[]` cluster inside an actual bonus envelope.
Not symbol appearances, cells, near-wins, or a percentage of the payout.
Apply separately to Normal, Super and Hidden, including conditional routes in
BASE, CHANCE, FEATURE, MYSTERY and MYSTERY_EXTREME:

- Premium symbols: GUARDIAN_MASK, SUN_MEDALLION, SACRED_EYE, RUNE_CHALICE, CRYSTAL_ORB.
- Premium clusters >=25% of all bonus clusters.
- Bonuses with at least one premium cluster >=70% of all bonuses, including blanks.
- Each of the ten paying symbols >=2% of all bonus clusters.
- Exact finite-LUT RTP 96.1% for every mode; all old max-win, risk, shared-plan,
  reward/gate and Super-duration constraints remain hard. No altered awards.

## Findings on the prior 100k-min package

| Conditional tier | Premium cluster share | Bonus with premium cluster |
| --- | ---: | ---: |
| Normal | 4.0046642% | 55.9597012% |
| Super | 5.9576839% | 71.1927051% |
| Hidden (original Mystery law) | 5.4954498% | 89.8904990% |

Source: exhaustive scans of all 100k Normal, 100k Super and 20k Hidden private
books, multiplied by their actual published integer weights. Not sample inference.
The original candidate chooser used 0.15 for the highest symbol versus 30/36
for Purple/Amber. There was no published symbol-participation floor.
Normal's complete 100k support returned HiGHS status2 (infeasible) even with
full probability bounds, keeping all original constraints plus approved floors.
Therefore a seven-mode weights-only replacement is not possible with that support.
Do not weaken the approved floors, mutate symbol names or rewrite payouts.

## Implementation

- `symbol_participation.py`: event metrics, exact weighted hard checks, tighter
  fitting margins, explicit idempotent offline policy adapter.
- `production_symbol_reweight.py`: independent full metric scan with immutable
  payload reuse. Refuses changed private outcomes or a fresh-outcome proposal.
- `symbol_proposal.py`: positive, broader legal symbol proposal for offline generation.
  It constructs boards/refills before reveal; never runs in live wagering.
- `production_symbol_support.py`: generate and mathematically replay 5,000 new
  shared plans per tier plus their FEATURE variants; replace ordinary support
  only. Preserve all old maximum/1000-reward anchors and exact public row counts.
  New and retained canonical plan digests must be unique. Existing accepted
  libraries and Downloads packages stay unchanged.
- `production_finish.py`: install the declared policy, reject drift, report
  exact symbol metrics for all modes; serialize policy in frontend metadata.
- `production_verify.py`: independently recount actual published events and new
  CSV weights for every mode; compare exact symbol floors in addition to old gates.
  Scanner caches bind both verifier and symbol-metric source hashes.
- `production_export.py`: retain generation and metric provenance with validation.

## Reproduction

Run from `games/0_0_the_gates` with the repository Python environment:

```sh
python -m unittest test_symbol_participation test_symbol_proposal \
  test_production_profile test_production_prepare test_production_solver test_production_verify
python production_symbol_reweight.py prepare --source-stage reduced-staging \
  --stage symbol-staging --workers 3
# The failed weights-only attempt is retained as provenance, not upload-ready output.
python production_symbol_support.py --stage symbol-staging --workers 4
python production_finish.py fit --stage symbol-staging
# Only after successful fit and sufficient free disk space:
python production_finish.py publish --stage symbol-staging --workers 6
python production_verify.py --stage symbol-staging --workers 6 --draws 20000000000
# Export only after every gate passes and the matching frontend is built.
```

The first prepare command is only for a new stage. Do not rerun it over refreshed
support. Snapshot sources must be frozen before fit; post-fit source changes fail
closed. Partial/failed candidates are not uploads. No Studio acceptance claimed.

## Status / release limits

The Scatter frontend is a separate verified UI fix; it does not change symbol
probabilities. The new math candidate requires successful fitting, full publication,
independent serialization/weighted checks and convergence before release.
The legacy repack regression has a 15GiB free-space guard; its tiny-fixture test
was environment-blocked with ~10GiB free. Other selected regression tests pass.
Do not delete accepted libraries or prior user packages to make space implicitly.
