# The Gates — full production artifacts

## Contract

Minimum 500,000 unique published outcomes per mode. Canonical Normal and safe
Super supports each contain 500,000 distinct bonus RNG plans, not copies of the
pilot and not repeated plans hidden behind new entry spins/IDs. Hidden support
has 100,000 distinct plans. BASE/CHANCE ordinary and Feature-core supports each
contain 100,000 unique paths.

| Mode | Cost | Published records |
|---|---:|---:|
| BASE | 1 | 1,300,000 |
| CHANCE | 2 | 1,300,000 |
| FEATURE | 20 | 1,200,000 |
| BONUS | 100 | 500,000 |
| SUPER | 300 | 500,000 |
| MYSTERY | 400 | 1,100,000 |
| MYSTERY_EXTREME | 400 | 1,100,000 |

Every mode targets 96.1% exact finite-book RTP. Existing cap, payout, reward,
experience, scatter and tail checks remain active. Super duration constraints
are defined in `SUPER-DURATION.md`; Extreme's separate Hidden law is defined in
`MYSTERY-EXTREME.md`. Publication never edits evaluated awards.

## Pipeline / reuse

Canonical output: `games/0_0_the_gates/production-staging/`. Existing accepted
libraries and candidate packages remain untouched. Frozen source lives inside
the staging package, not a new game revision directory.

`production_prepare.py` reads verified full-sized v12 production source pools
whose gameplay math is byte-identical to the frozen v14 engine. It fully
mathematically replays each retained record, rejects unsafe Super paths,
checks unique canonical plan digests in SQLite, compiles each shared Feature
entry, and independently replays that variant. Origin IDs/rows and source
hashes remain available in private metadata and the SQLite support ledger.
Public IDs are deterministic sequential indices after pool merging.

All chunks/checkpoints are immutable and hash checked on resume. Work scheduling
uses six spawn processes, chunks128 and at most twelve pending jobs. A same-data
384-record qualification measured 1/4/6 workers: 13.956/3.663/2.870 seconds;
6-worker speedup4.863x, efficiency81.05%; identical output hashes. Fresh runs
should benchmark their own machine. Reserve15GiB disk; fail safely if exhausted.

`production_finish.py fit` retains the original constrained fitter and exact
integer repair, with `production_solver.py` removing only LP inequality rows
provably redundant under the current variable box. Every original row and
all equality constraints are rechecked, including after integer repair.
The feasibility LP disables unnecessary IPM crossover. Unknown status is never
called infeasible: only the search box widens until a checked feasible point is
found. If refinement stops, the feasible fit is retained and the report explicitly
withholds minimax optimality certification; no game/risk bound is relaxed.
Fit results cache by metadata/target/policy. A real50k-record fit exercises the
large-N solver path, not just the small legacy solver.

`production_finish.py publish` checks exact canonical event digest equality
against fully replayed private metadata, validates mode envelopes and publishes
compact SDK JSON as independent concatenated Zstd15 frames. This projection
changes only IDs, trigger source and the Mystery selector envelope. It cannot
change evaluated math. BASE/CHANCE and both Mystery mode payloads are identical
and may share immutable physical storage, but retain separate weight tables.

`production_verify.py` independently decodes every published frame, validates
IDs/amounts/counters/mode envelopes, hash-binds scanned frames to each final
compressed file, scans all CSV rows, checks exact RTP, Super duration, shared
conditional Super weights, max-win mass and Mystery splits. It runs20M
fixed-seed multinomial finite-LUT selections per mode, reports sampling CIs
separately from exact enumeration and withholds statistical production signoff
when convergence gates fail. No seed shopping; this is not independent fresh
RNG gameplay generation.

Current official file spec permits integer hundredths, including0.25x. The
legacy local tenth-unit guard is not current format law. Each round must be
<=1MiB and each compressed game-logic file must be <4GiB. Reference:
https://stake-engine.com/docs/math/math-file-format

## Commands

Use the repository Python environment with `OPENBLAS_NUM_THREADS=1` and
`OMP_NUM_THREADS=1`. Initial preparation (explicit immutable source paths):

```sh
python games/0_0_the_gates/production_prepare.py \
  --stage games/0_0_the_gates/production-staging \
  --source <existing-full-sized-v12-library> \
  --engine-source <frozen-v14-source_snapshot> \
  --minimum 500000 --workers 6 --chunk-size 128
```

Before fit, install the phase scripts/policies into the frozen snapshot and
write `production_phase_manifest.json` with SHA256 of every frozen source file
under `sourceHashes` (stage-relative paths). Do not change frozen source later.
Then run in separate processes so metadata/solver memory is reclaimed:

```sh
python games/0_0_the_gates/production_finish.py fit --stage <stage>
python games/0_0_the_gates/production_finish.py publish --stage <stage> --workers 6
python games/0_0_the_gates/production_verify.py --stage <stage> --workers 6
python games/0_0_the_gates/production_export.py --stage <stage> \
  --frontend <fresh-pnpm-build-game-output> --destination <new-Downloads-folder>
```

Qualification-only artifacts below500k require explicit `--qualification` and
can never pass the production exporter. The exporter preserves old Downloads
packages, verifies the complete production report and creates frontend.zip
with index.html at root, maths/index.json plus seven books/CSVs, and separate
validation/source/provenance evidence. SHA256 manifest is written last.

Unit tests:

```sh
python -m unittest games/0_0_the_gates/test_production_prepare.py \
  games/0_0_the_gates/test_production_solver.py \
  games/0_0_the_gates/test_production_verify.py
```

Use the game directory on PYTHONPATH when running those local-import tests.
No Studio upload, remote acceptance, live-RGS persistence or visual signoff is
implied by local upload-format validation. Exact output counts and resulting
sampling warnings are recorded in the final package, not assumed in advance.

## Predeclared long finite-LUT convergence check

If20M selections leave broad CIs, retain that evidence; do not change a seed or
repeat until pass. A single20B-per-mode run (140B total) was chosen from the
worst theoretical standard deviation (~38.45): its95% half-width~0.000533
fits comfortably inside the0.002 tolerance. Same seed20261126, unchanged LUT.
`production_sampling.py --stage <stage>` performs that fixed-budget multinomial
run. `production_promote_sampling.py --stage <stage> --bundle <Downloads-folder>`
preserves the initial20M report, verifies all identities/convergence, attaches
the long-run source/result and updates only QA reports/README/checksum manifest.
It never edits books, weights or frontend. This signoff applies to finite-LUT
statistical convergence only; not independent fresh gameplay or Studio approval.

## Single-frame compatibility repack (2026-12-02)

Studio synced the prior package, but Publish math returned generic ERR_INTERNAL.
This does not identify a math defect or prove a platform outage. Keep the failed
HTTP response/status/request ID for platform diagnosis (never share auth tokens).

The parallel publisher concatenates thousands of independent Zstandard frames.
That is valid Zstandard and passes the streaming local verifier. However, a
single-frame decoder reads only128 rounds from the first frame; Studio's decoder
behavior is not known. The SDK's final merge uses one continuous stream/frame.
Use `production_repack.py` for a conservative SDK-style transport compatibility
reupload. This is NOT a confirmed fix or proof of a server decoder defect.

```sh
python games/0_0_the_gates/production_repack.py \
  --source-bundle <verified-Downloads-production-bundle> \
  --destination <new-single-frame-Downloads-bundle> \
  --workers 2 --threads 3 --level 14
```

This never regenerates outcomes or edits JSON, weights, payouts, modes, costs,
RTP, sampling seed or frontend. Every source compressed hash is checked against
the original manifest. Every new book is independently decoded by a SINGLE-FRAME
decoder that must reach EOF only at physical file end. The whole decoded SHA256
and ordered line count must exactly match the source (all frames consumed).
All lookup/index/frontend hashes remain unchanged. The four-GiB file limit and
15GiB free disk reserve remain hard gates. Identical event payloads may retain
hard-linked names; each mode still has its original distinct weight CSV.

Only15 required files go in maths/; no Finder metadata is copied. New hashes and
byte/frame/count proof live in validation/repack_validation.json and READY.json.
Previous full math/sampling evidence remains clearly labeled validation/original/;
its compressed hashes describe the OLD bundle, not this transport repack.
Keep the original bundle untouched. Replace the seven remote book files and
check that Studio syncs changed compressed hashes before retrying Publish math.
If it still fails, stop guessing: use the failed publish response/request ID
and platform logs. Do not silently reduce the approved500k minimum or math law.

## Explicit100k-minimum shared-plan profile (2026-12-03)

User reduced requested volume after a publish failure on the7M-record package.
The existing shared bonus-plan invariant is retained:100k Normal plans,100k safe
Super plans,20k Hidden plans and20k each ordinary/Feature-core paths. Thus the
published counts are BASE/CHANCE260k each, FEATURE240k, BONUS/SUPER100k each,
MYSTERY/MYSTERY_EXTREME220k each;1.4M total. This is a100k MINIMUM profile, not
exactly100k per mixed mode. Exact100k everywhere would require different bonus
subsets or artificial entry-plan padding; neither is done here.

`production_profile.py` accepts that reduced floor only under the explicit
`user-approved-100k-shared-20261203` tag and exact shared-pool/count contract.
The original untagged500k floor remains intact. Qualification builds cannot be
exported as this approved-volume profile.

`production_reduce.py --source-stage <previous-full-stage> --stage <reduced-stage>`
selects deterministic unique paths by stable plan/event digest with seed20261203,
preserves all max-win/1000x anchors and low repair anchors, and copies original
private JSON lines unchanged. Every selected row is bound to the old complete
replay checkpoints, metadata hashes, origin IDs and paired Feature plan IDs.
Original pools and accepted/previous Downloads packages remain unchanged.

Refit from scratch on reduced support; never truncate a public CSV or reuse its
old weights after removing outcomes. All reward/scatter/experience, max-win,
Super duration/recoup, Mystery splits, RTP and shared-law gates remain hard.
Production publication now writes ONE final Zstandard frame directly, using
level12,2MiB window and bounded two-thread streaming. Independent chunk-to-final
decoded SHA256 checks and a single-frame decoder bind all verified rows to the
upload file, not just its first128 rounds. All published files stay<4GiB.

The validated single-frame publication path was qualified on60858 existing
small-fixture records; the actual reduced package must still pass its own full
scan and a single predeclared20B finite-LUT selections/mode (seed20261126).
This is not independent fresh gameplay simulation, server acceptance or proof
that size was the cause of the unknown Studio publish error.

Run fit/publish/verify/export as above without a qualification flag. Supply
`production_verify.py --draws 20000000000` for the predeclared long test.
Only new-stage logs and selected-support provenance enter reduced exports.
Frontend is the unchanged previously tested build; unfinished user font work
is not included or modified.
