# Super/Hidden hard bonus-density policy

## Defect and scope

The accepted source proposal allocated its activity in the first15 Free Spins, then
switched Super/Hidden to75% zero-cascade proposals. Existing fitting guarded payout,
rare long Super frequency and a narrow15-spin/one-win case, not each long round's
blank proportion or losing streak. High empty-spin outcomes therefore remained legal.

This revision removes that temperature boundary in the new generator. Stationary
per-tier cascade proposal weights are identical for spin1,16 and every later spin:
Super0/1/2/3 cascades25/50/20/5; Hidden35/55/9/1. These are OFFLINE proposal profiles,
not a claim that the published RGS samples each spin independently at those odds.
All boards/refills and awards remain ordinary legal paytable evaluation.

## Hard per-outcome bounds

Apply to actual played Free Spins in EVERY Super/Hidden route:

-Blank=`spinWin.amount ==0`. At most50% of played Free Spins blank.
-No more than5 consecutive blank Free Spins, including across extension boundaries.
-At most1 retrigger; at most30 awarded additional spins; at most45 actual spins.
-Initial15 remains unchanged. Retrigger still awards15, ordinary extras1/2/3/5.
-No extra/retrigger can exceed remaining award budget. Unavailable reward kinds
  are excluded and remaining probabilities renormalized before the offline draw.
-Extra-spin inner values are similarly limited to values fitting the remaining budget.
-Invalid complete candidate paths are rejected BEFORE lookup fitting; every retained
  positive-weight path and its FEATURE-entry variant must satisfy the bounds.
-Public serialization scans recompute metrics from events; no averages-only waiver,
  no minimum-weight exception, no UI-only fix, no live outcome steering.

## Payout contracts unchanged

All published modes retain96.1% RTP target,25,000x cap, existing max-win mass,
tail/CVaR/atom constraints. Super30+ actual spins still pay>=500x bonus-only and
occur<=1%; >=80% of Super20+ outcomes still return>=300x bonus-only. Bonus premium
cluster>=25%, bonus with premium>=70%, each paying symbol>=2% remain conditional
per actual bonus tier. Normal and Super input-plan laws stay shared across natural,
bought, FEATURE and Mystery routes. Extreme Hidden remains separately weighted.
Mystery65/30/5; Extreme50% ZERO/35% Super/15% Hidden, no Normal. Costs unchanged.
DEGEN remains byte-identical to its prior independently verified100k payload.

## Necessary reward-frequency revision

With mean6 Super Gates and<=1 retrigger, the previous0.5% nominal retrigger weight
would imply roughly3% retrigger rounds; each+15 reaches30 spins. This conflicts
with the existing<=1% Super30+ limit. Super nominal retrigger weight is therefore
reduced to0.1%, assigning the0.4 percentage-point difference to additive rewards:
44.9/15/25/15/0.1 (add/multiply/Wild/extra/retrigger). Hidden nominal weights remain
40/15/25/15/5. Actual eligible probabilities depend on Wild/retrigger/spin budgets.
Fitting uses exact per-event conditional expected counts from the eligible pool,
not the old unbounded marginal reward percentages. Other inner value odds retained
and tested conditional on their remaining legal support. Mean Gate and payout-share
contracts remain hard; no risk/RTP limit is relaxed to make the solve pass.

## Build/release

`bonus_density.py`: stationary proposal, availability budgets, exact per-book metrics,
state-aware reward residuals and hard checks. `build_bonus_density.py`: resumable,
unique, fully replayed canonical and FEATURE support; constrained shared-law fit.
`publish_bonus_density.py`: ordered SDK book publication, independent full event
replay, density/symbol/experience/digest checks, exact CSV/RTP/risk scans and export.

100k minimum actual outcomes/mode retained. Private pools20k zero/base/feature,
100k Normal/Super,20k Hidden; complete mixed support retained.17 math upload files
for8 modes, no ZIP/frontend. Earlier seven large payloads had been removed locally,
so full support is regenerated rather than falsely claiming byte-identical files
still exist. Prior accepted metadata/libraries and user edits are never overwritten.

Pilot feasibility is preliminary only, never upload-ready. Full-volume fitting,
public replay, exact law and fixed20B finite-LUT selections/mode must pass before
READY is issued. This is not fresh20B engine-spin simulation, live-RGS certification
or Studio publication acceptance. No frontend or game-info revision included.

After `publish_bonus_density.py verify`, run `finalize_bonus_density.py --stage
bonus-density-staging` before export. This metadata-only step replaces inherited
Super0.5% retrigger metadata with the actual new nominal0.1% bounded policy and
updates configuration hashes; every published book/CSV SHA256 must remain unchanged.
Its before/after audit and source must accompany the final release evidence.

If inherited force payloads are absent, before publication run
`finalize_bonus_density.py --stage bonus-density-staging --restore-forces`.
This reconstructs only the empty force metadata whose exact bytes match every
SHA already recorded in the inherited configuration; any mismatch fails closed.
It does not modify the inherited package, published books, weights or generator.
The restoration proof is included alongside the final metadata audit.
