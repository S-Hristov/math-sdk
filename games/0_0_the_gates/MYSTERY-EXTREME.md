# Mystery Extreme — corrected product contract

Supersedes the mistaken 50% Normal specification. Current contract:

- Price400× base bet; RTP target96.1% (absolute tolerance1e-8).
- Exactly50% no bonus: two Keys only, no paid connection, zero payout, no Free Spins.
- Exactly35% Super; exactly15% Hidden. Normal is forbidden in every positive-weight Extreme book.
- Super conditional input-plan law stays identical to the existing Super buy/natural routes.
- Separate Hidden weights: required mean56699/30≈1889.9666667×, including entry credit.
  0.50×0 +0.35×288.3 +0.15×(56699/30) =384.4×;384.4/400=96.1%.
- Original Mystery stays65% Normal/30% Super/5% Hidden, price400×.

## Entry / suspense contract for BOTH Mystery modes

One Key on reel1 and one on reel2; anticipation hints on every reel3 through6.
For a bonus, one Key lands on reel6; remaining Keys occupy distinct middle reels.
No-bonus has exactly the first two Keys, no other Keys on any reveal and no win.
The initial base reveal carries `mysteryEntry:true, anticipation:[0,0,1,1,1,1]`.
Playback consumes these flags for sequential slow contacts/highlighting on reels3–6,
including fast/turbo; explicit skip and reduced motion remain supported.
No RNG, prize or tier selection happens in the frontend.

New entry boards are constructed BEFORE evaluation and fully mathematically replayed.
Retained bonus events/input plans and evaluated awards are unchanged. Existing entry
credits (scatter award plus0/0.2/0.5/1.5× legal Amber win) are reproduced by ordinary
paytable evaluation, not assigned to a cosmetic replacement. The other five modes'
public books and lookups remain byte-identical to the verified source release.

## Previous limits retained

25,000× round cap; Super30+ played Free Spins pay>=500× bonus-only and occur<=1%;
>=80% of Super20+ outcomes return>=300× bonus-only. Gate/reward/tail/CVaR/atom constraints
and bonus premium floors remain hard. Premium floors are CONDITIONAL ON ACTUAL BONUSES;
the50% no-bonus outcomes are not bonuses and do not enter that denominator.

## Build / checks

Use `build_mystery_entry.py prepare/fit/publish/verify --stage mystery-staging`.
Prepare requires `--source-stage symbol-staging`. The old pilot builder is retired. Export with `export_mystery_entry.py --stage mystery-staging --destination <new Downloads folder>` only after verification.
100k minimum/mode: Extreme20k blank+100k Super+20k Hidden=140k unique records;
original Mystery220k. No accepted source libraries or previous Downloads files overwritten.
Every changed book is fully replayed during publication and again independently;
retained bonus digests, payouts, experience and symbol/reward metrics must match source.
Exact mixture/zero payout/no-Normal/reel placement, positive integer CSV weights,
single-frame Zstd, all seven finite-LUT RTPs and fixed20B selections/mode are checked.
Local verification is not Studio acceptance or live-RGS certification.
