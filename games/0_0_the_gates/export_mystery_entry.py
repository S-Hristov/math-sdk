"""Export only the independently verified corrected Mystery maths; never ZIP/frontend."""
import argparse,json,os,shutil,hashlib,datetime
from pathlib import Path

def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def export(stage,destination):
 S=stage.resolve();D=destination.resolve();R=Path(__file__).parent
 report=json.loads((S/'configs/production_validation.json').read_text());plan=json.loads((S/'production_plan.json').read_text())
 assert report['model']==plan['modelVersion'] and report['status']=='PASS_LOCAL_UPLOAD_FORMAT_AND_EXACT_MATH' and report['statisticalProductionSignoff'] and not report['warnings']
 assert report['modes']['MYSTERY_EXTREME']['tierMix']=={'none':.5,'super':.35,'hidden':.15}
 assert report['modes']['MYSTERY_EXTREME']['noNormalExtreme']
 assert min(p['records'] for p in report['modes'].values())>=100000
 if D.exists()and any(D.iterdir()):raise ValueError('Refuse to replace an earlier package')
 (D/'maths').mkdir(parents=True,exist_ok=True)
 index=json.loads((S/'publish_files/index.json').read_text());names=['index.json']+[m[k]for m in index['modes']for k in('events','weights')];assert len(set(names))==15
 for m in index['modes']:
  p=report['modes'][m['name']]
  assert sha(S/'publish_files'/m['events'])==p['sha256'] and sha(S/'publish_files'/m['weights'])==p['lookupSha256']
 for n in names:os.link(S/'publish_files'/n,D/'maths'/n)
 v=D/'validation';shutil.copytree(S/'configs',v/'configs');shutil.copytree(S/'source_snapshot',v/'source_snapshot',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
 for n in ['production_plan.json','production_phase_manifest.json','fit_complete.json','fit_report.json','fit_diagnostics.json','published_complete.json']:shutil.copy2(S/n,v/n)
 for n in ['inputs','published']:shutil.copytree(S/n,v/n)
 source=Path(plan['source']);shutil.copy2(source/'configs/production_validation.json',v/'source_release_validation.json')
 for n in ['unit','fit','publish','verify']:
  p=Path(f'/private/tmp/gates-mystery-{n}.log')
  if p.exists():shutil.copy2(p,v/p.name)
 shutil.copy2(R/'MYSTERY-EXTREME.md',v/'MYSTERY-EXTREME.md')
 (D/'README.txt').write_text('''The Gates — corrected Mystery release

 maths/: exactly15 upload files: index.json +7 books +7 integer lookup tables. No ZIP.
 Frontend suspense/copy build is separate; math flags alone cannot animate an old client.
 Do not upload validation/ or READY.json as mode payloads.

 Mystery Extreme400x: exactly50% no bonus (2 Keys, ZERO payout),35% Super,15% Hidden; NO Normal.
 Mystery Bonus400x remains65% Normal,30% Super,5% Hidden.
 Both: Keys on reels1/2, anticipation on every reel3..6; final bonus Key on reel6.
 Retained bonus input plans and paid outcomes unchanged; new entry boards fully evaluated.
 Other five modes' books/CSVs are byte-identical to the verified Dec11 source.
 Exact integer RTP checks meet96.1% within1e-8 tolerance;25,000x cap, premium floors,
 Super30+>=500x at<=1%, and80% Super20+>=300x remain enforced.
 100k minimum actual records/mode; Extreme140k=20k blanks+100k Super+20k Hidden.
 All changed books fully replayed during publication and again independently. Full decoded
 single-frame bytes match scanned chunks.35 targeted math tests PASS; legacy15GiB repack
 fixture remains environment-blocked and was not needed by this bounded rebuild.
 Fixed20B finite-LUT selections/mode PASS (not fresh gameplay simulations). No sampling warnings.
 Local upload-format verification is NOT Studio acceptance or live-RGS certification.
 ''')
 ready={'status':'MATH_LOCAL_UPLOAD_READY_NOT_STUDIO_ACCEPTED','modelVersion':plan['modelVersion'],'frontendIncluded':False,'frontendSuspenseBuildPending':True,'recordsByMode':{m:p['records']for m,p in report['modes'].items()},'sha256':{str(p.relative_to(D)):sha(p)for p in D.rglob('*')if p.is_file()}}
 (D/'READY.json').write_text(json.dumps(ready,indent=2)+'\n');print(D/'maths')

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stage',type=Path,required=True);p.add_argument('--destination',type=Path,required=True);a=p.parse_args();export(a.stage,a.destination)
