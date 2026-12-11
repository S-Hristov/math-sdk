"""Export only verified production upload payloads. Never modifies prior packages."""
import argparse,datetime,hashlib,json,os,shutil,subprocess,zipfile
from pathlib import Path
from production_profile import minimum_records
from production_finish import sha,dump,COSTS


def export(stage,destination,frontend):
 plan=json.loads((stage/'production_plan.json').read_text());minimum=minimum_records(plan)
 report=json.loads((stage/'configs/production_validation.json').read_text())
 if report['status']!='PASS_LOCAL_UPLOAD_FORMAT_AND_EXACT_MATH'or set(report['modes'])!=set(COSTS)or min(v['records']for v in report['modes'].values())<minimum:raise ValueError('Only full verified production package can export')
 if not(frontend/'index.html').is_file():raise ValueError('Missing built frontend index')
 if shutil.disk_usage(destination.parent if destination.parent.exists()else destination.parent.parent).free<15*1024**3:raise RuntimeError('Insufficient free reserve for export')
 marker=destination/'READY.json'
 if marker.exists():
  previous=json.loads(marker.read_text())
  for file,h in previous['sha256'].items():
   if sha(destination/file)!=h:raise ValueError('Existing export changed')
  print('REUSED verified production export '+str(destination));return
 if destination.exists()and any(destination.iterdir()):raise ValueError('Refuse to overwrite a nonempty export; use existing partial manifest for recovery')
 destination.mkdir(parents=True,exist_ok=True);maths=destination/'maths';maths.mkdir()
 # APFS same-volume hard links save space; publication payloads are immutable.
 # All names exist independently in Downloads and survive removal of staging.
 index=json.loads((stage/'publish_files/index.json').read_text());names=['index.json']+[x[k]for x in index['modes']for k in ('events','weights')]
 for name in names:
  src=stage/'publish_files'/name;dst=maths/name
  try:os.link(src,dst)
  except OSError:shutil.copy2(src,dst)
  if sha(dst)!=sha(src):raise ValueError('Export changed publication')
 archive=destination/'frontend.zip'
 with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6)as z:
  for p in sorted(frontend.rglob('*')):
   if p.is_file()and not p.name.startswith('.'):z.write(p,p.relative_to(frontend))
 with zipfile.ZipFile(archive)as z:
  if 'index.html'not in z.namelist()or z.testzip()is not None:raise ValueError('Invalid frontend ZIP')
 validation=destination/'validation';shutil.copytree(stage/'configs',validation/'configs');shutil.copytree(stage/'forces',validation/'forces');shutil.copytree(stage/'source_snapshot',validation/'source_snapshot',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
 for name in ['production_plan.json','production_phase_manifest.json','prepared.json','fit_complete.json','fit_reports.json','fit_duration.json','fit_shared.json','fit_diagnostics.json','published_complete.json']:
  shutil.copy2(stage/name,validation/name)
 for name in ['checkpoints','inputs','selection','published']+(['phase_attempts']if(stage/'phase_attempts').exists()else[]):
  if(stage/name).exists():shutil.copytree(stage/name,validation/name)
 for name in ['generation_source','symbol_measurements','support_refresh']:
  if(stage/name).exists():shutil.copytree(stage/name,validation/name,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
 if(stage/'fresh_symbol_plans').exists():
  for p in (stage/'fresh_symbol_plans').rglob('*.done.json'):
   out=validation/'fresh_symbol_plan_proofs'/p.relative_to(stage/'fresh_symbol_plans');out.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,out)
 reduced_logs=['/private/tmp/gates-reduced-prepare.log','/private/tmp/gates-reduced-fit.log','/private/tmp/gates-reduced-publish.log','/private/tmp/gates-reduced-verify.log','/private/tmp/gates-reduced-unit-tests.log']
 for source in reduced_logs if plan.get('buildProfile') else ['/private/tmp/gates-production-scaling.json','/private/tmp/gates-production-group-compression.json','/private/tmp/gates-production-unit-tests.log','/private/tmp/gates-production-large-solver-qualification.log','/private/tmp/gates-production-frontend-tests.log','/private/tmp/gates-production-typescript.log','/private/tmp/gates-production-frontend-build.log','/private/tmp/gates-production-fit.log','/private/tmp/gates-production-prepare.log','/private/tmp/gates-production-publication.log','/private/tmp/gates-production-verification.log']:
  p=Path(source)
  if p.is_file():shutil.copy2(p,validation/p.name)
 mode_text='\n'.join(f'| {name} | {COSTS[name]}x | {v["records"]:,} | {v["rtp"]:.12%} | {v["compressedBytes"]/(1<<30):.3f} |'for name,v in report['modes'].items())
 warnings='\n'.join('- '+w for w in report['warnings'])or'- None.'
 (destination/'README.txt').write_text(f'''The Gates — full-volume 7-mode production artifact build

UPLOAD PAYLOADS
frontend.zip: frontend, index.html at ZIP root.
maths/: index.json + all seven books and matching integer weight tables.
Do not upload validation/ as a mode payload.

Mode | Cost | Unique records | Exact finite-book RTP | compressed GiB
{mode_text}

MATH AND QA
- At least {minimum:,} actual unique outcomes per mode; no pilot duplication.
- {plan['poolCounts']['normal']:,} distinct canonical Normal and {plan['poolCounts']['super']:,} distinct safe Super RNG plans.
- Mixed modes retain complete canonical bonus-plan support; Feature entries are recompiled and fully mathematically replayed.
- Super 30+ actually played spins: bonus-only payout >=500x, conditional probability <=1%.
- At least 80% of Super 20+ spin rounds pay >=300x bonus-only; exact observed rates in validation/configs/production_validation.json.
- Mystery 65/30/5; Mystery Extreme 50/35/15; both cost400x. Extreme separately fitted Hidden law.
- All seven serialized LUT RTPs recomputed exactly; target96.1%; tolerance1e-8.
- Every unique canonical and Feature book mathematically re-evaluated. Every published math event stream matched by exact canonical digest. Every unique published file independently decoded/scanned; shared identical payloads hash-verified for their other mode.
- Nonnegative integer hundredths valid under current official file spec: https://stake-engine.com/docs/math/math-file-format
- Every round <=1MiB, every compressed game-logic file <4GiB; ONE Zstd frame/book, SDK-style2MiB window.
- Included frontend is the unchanged previously tested build:394 tests + TypeScript + pnpm run build-game the-gates passed for that build; user font edits are not included.
- Existing source pools, accepted libraries, prior Downloads bundles and unfinished user font edits unchanged.

LIMITS / NO FALSE SIGNOFF
This is a full-volume, locally validated upload-format-ready artifact package.
No Studio upload, remote platform acceptance, live-RGS persistence check or visual signoff was performed.
{report['drawsPerMode']:,} seeded selections per mode ({report['drawsPerMode']*7:,} total) exercise the published finite LUT; not independent fresh gameplay generation.
Exact RTP is distinguished from finite-sampling RTP/CI. Statistical production signoff: {report['statisticalProductionSignoff']}.
Sampling warnings:
{warnings}

PROVENANCE
Frozen engine/policy/build source and phase/input/checkpoint hashes: validation/.
No boards, rewards, paytable or evaluated payouts edited to force RTP.
Downloads book files are immutable same-volume hard links where possible, not symbolic links. They remain valid independently of staging path existence.
''')
 hashes={str(p.relative_to(destination)):sha(p)for p in sorted(destination.rglob('*'))if p.is_file()}
 dump(marker,{'status':'FULL_VOLUME_LOCAL_UPLOAD_READY_NOT_STUDIO_ACCEPTED','builtUtc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'recordsByMode':{k:v['records']for k,v in report['modes'].items()},'minimumBooksPerMode':minimum,'buildProfile':plan.get('buildProfile','original-500k-production'),'volumeInterpretation':plan.get('interpretation','Original500k minimum'),'sha256':hashes})
 print('EXPORTED verified full production '+str(destination),flush=True)

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stage',type=Path,required=True);p.add_argument('--destination',type=Path,required=True);p.add_argument('--frontend',type=Path,required=True);a=p.parse_args();export(a.stage.resolve(),a.destination.resolve(),a.frontend.resolve())
