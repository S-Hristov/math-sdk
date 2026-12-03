"""Deterministic100k shared-plan support reduction, never truncate a public LUT.
Retain evaluated outcomes unchanged; preserve all max-win/1000x anchors, refit
all modes separately afterward under the existing exact math constraints.
"""
from __future__ import annotations
import argparse,gc,hashlib,heapq,io,json,os,shutil
from pathlib import Path
import zstandard as zstd
from production_profile import PROFILE_100K,minimum_records
from production_finish import sha,dump,array_rows,frames

COUNTS={'zero':20000,'base':20000,'feature':20000,'normal':100000,'super':100000,'hidden':20000}
MODE_COUNTS={'BASE':260000,'CHANCE':260000,'FEATURE':240000,'BONUS':100000,'SUPER':100000,'MYSTERY':220000,'MYSTERY_EXTREME':220000}
SEED=20261203


def select_indices(records,count,group):
    if len(records)<count:raise ValueError('Insufficient unique source support')
    required={i for i,r in enumerate(records)if r['payoutMultiplier']==2500000 or r['has1000Reward']}
    if group=='base'and any(records[i]['payoutMultiplier']==2500000 for i in required):raise ValueError('Natural base core cannot have max-win paths')
    # Keep low adjacent payout anchors for exact integer-moment repair.
    representatives={}
    for i,r in enumerate(records):representatives.setdefault(r['payoutMultiplier'],i)
    for value in sorted(representatives)[:4]:required.add(representatives[value])
    if len(required)>count:raise ValueError('Too many mandatory anchors')
    def key(i):
        r=records[i];identity=r['generation'].get('sharedPlanDigest',r['eventDigest'])
        return hashlib.sha256(f'{SEED}:{group}:{identity}'.encode()).digest(),i
    chosen=required|set(heapq.nsmallest(count-len(required),(i for i in range(len(records))if i not in required),key=key))
    indices=sorted(chosen);selected=[records[i]for i in indices]
    if len({r['poolId']for r in selected})!=count:raise ValueError('Duplicate origin ID')
    digests=[r['generation'].get('sharedPlanDigest',r['eventDigest'])for r in selected]
    if len(set(digests))!=count:raise ValueError('Duplicate canonical RNG plan/event path')
    for r in selected:
        if r['triggerTier']=='super'and r['experience']['freeSpins']>=30 and r['freeGameWins']<500:raise ValueError('Unsafe source Super')
    return indices


def copy_subset(source,out,indices,metadata,expected_source_hash,expected_source_count):
    if sha(source)!=expected_source_hash:raise ValueError('Full replayed source pool changed')
    before=source.stat();out.parent.mkdir(parents=True,exist_ok=True);wanted=iter(indices);next_index=next(wanted,None);selected=0;seen=0
    temp=out.with_suffix(out.suffix+'.tmp')
    with temp.open('wb')as raw,zstd.ZstdCompressor(level=6).stream_writer(raw)as target:
        for i,line in enumerate(frames(source)):
            seen+=1
            if i!=next_index:continue
            b=json.loads(line);r=metadata[selected]
            if b['poolId']!=r['poolId']or b['payoutMultiplier']!=r['payoutMultiplier']:raise ValueError('Source book/metadata row mismatch')
            if b['generation'].get('sharedPlanDigest')!=r['generation'].get('sharedPlanDigest'):raise ValueError('Source plan identity mismatch')
            target.write(line.encode());selected+=1;next_index=next(wanted,None)
            if selected%10000==0:print(f'COPY {out}: {selected:,}/{len(indices):,}',flush=True)
    after=source.stat()
    if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):raise ValueError('Original pool changed while reading')
    if next_index is not None or selected!=len(indices)or seen!=expected_source_count:raise ValueError('Truncated source or subset')
    os.replace(temp,out)


def prepare(source,stage):
    source,stage=source.resolve(),stage.resolve()
    if source==stage or stage.is_relative_to(source):raise ValueError('Separate canonical staging required')
    if not(source/'fit_complete.json').exists()or not(source/'prepared.json').exists():raise ValueError('Requires completed full-size replayed support')
    stage.mkdir(parents=True,exist_ok=True)
    if not(stage/'source_snapshot').exists():
        shutil.copytree(source/'source_snapshot',stage/'source_snapshot',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
        for name in ['production_profile.py','production_reduce.py','production_finish.py','production_verify.py','production_export.py','production_repack.py','production_solver.py']:
            shutil.copyfile(Path(__file__).parent/name,stage/'source_snapshot'/name)
    plan={'buildProfile':PROFILE_100K,'minimumBooksPerMode':100000,'poolCounts':COUNTS,'modeCounts':MODE_COUNTS,'source':str(source),'seed':SEED,'modelVersion':'the-gates-100k-shared-super30-20261203','status':'REDUCING_VERIFIED_SUPPORT_NOT_UPLOAD_READY','interpretation':'100k minimum; complete identical canonical bonus-plan law retained, mixed modes contain220k–260k. No outcome cloning.'}
    minimum_records(plan)
    pp=stage/'production_plan.json'
    if pp.exists()and json.loads(pp.read_text())!=plan:raise ValueError('Resume profile changed')
    dump(pp,plan)
    hashes={str(p.relative_to(stage)):sha(p)for p in sorted((stage/'source_snapshot').iterdir())if p.is_file()}
    manifest={'status':'FROZEN_REDUCED_BUILD_SOURCES','sourceHashes':hashes,'sourceOriginalPhaseManifestSha256':sha(source/'production_phase_manifest.json'),'sourceOriginalPreparedSha256':sha(source/'prepared.json'),'originalOutcomesFullyReplayed':True}
    phase=stage/'production_phase_manifest.json'
    if phase.exists()and json.loads(phase.read_text())!=manifest:raise ValueError('Frozen reduced source changed')
    dump(phase,manifest)
    summary={}
    for group,count in COUNTS.items():
        if shutil.disk_usage(stage).free<15*1024**3:raise RuntimeError('15GiB reserve reached; earlier packages unchanged')
        cp=stage/'checkpoints'/f'{group}.json'
        if cp.exists():
            proof=json.loads(cp.read_text())
            for path,key in [(stage/f'pools/{group}.jsonl.zst','booksSha256'),(stage/f'pools/{group}.metadata.json','metadataSha256')]+([(stage/f'feature_tiers/pools/{group}.jsonl.zst','featureBooksSha256'),(stage/f'feature_tiers/pools/{group}.metadata.json','featureMetadataSha256')]if group in ('normal','super','hidden')else[]):
                if sha(path)!=proof[key]:raise ValueError('Completed reduced pool changed')
            summary[group]=proof;print('REUSED reduced '+group,flush=True);continue
        original=json.loads((source/'checkpoints'/f'{group}.json').read_text());meta=source/f'pools/{group}.metadata.json'
        if sha(meta)!=original['metadataSha256']:raise ValueError('Full source metadata changed')
        records=json.loads(meta.read_text());indices=select_indices(records,count,group);selected=[records[i]for i in indices];source_count=len(records);del records;gc.collect()
        out=stage/f'pools/{group}.jsonl.zst';mpath=stage/f'pools/{group}.metadata.json'
        copy_subset(source/f'pools/{group}.jsonl.zst',out,indices,selected,original['booksSha256'],source_count)
        mpath.write_text(json.dumps(selected,separators=(',',':'))+'\n')
        feature_book=feature_meta=None
        if group in ('normal','super','hidden'):
            fm=source/f'feature_tiers/pools/{group}.metadata.json'
            if sha(fm)!=original['featureMetadataSha256']:raise ValueError('Full Feature metadata changed')
            records=json.loads(fm.read_text());fs=[records[i]for i in indices];del records;gc.collect()
            for r,v in zip(selected,fs):
                if r['generation']['sharedPlanDigest']!=v['generation']['sharedPlanDigest']:raise ValueError('Canonical/Feature plan identity mismatch')
            feature_book=stage/f'feature_tiers/pools/{group}.jsonl.zst';feature_meta=stage/f'feature_tiers/pools/{group}.metadata.json'
            copy_subset(source/f'feature_tiers/pools/{group}.jsonl.zst',feature_book,indices,fs,original['featureBooksSha256'],source_count)
            feature_meta.write_text(json.dumps(fs,separators=(',',':'))+'\n');del fs
        dump(stage/'selection'/f'{group}.json',{'sourceRecords':source_count,'selectedRecords':count,'seed':SEED,'sourceIndices':indices,'sourceCheckpointSha256':sha(source/'checkpoints'/f'{group}.json'),'sourceBooksSha256':original['booksSha256'],'sourceMetadataSha256':original['metadataSha256'],'uniquePlansOrEventPaths':count,'maxAnd1000RewardAnchorsRetained':True})
        proof={'group':group,'records':count,'booksSha256':sha(out),'metadataSha256':sha(mpath),'featureBooksSha256':sha(feature_book)if feature_book else None,'featureMetadataSha256':sha(feature_meta)if feature_meta else None}
        dump(cp,proof);summary[group]=proof;del selected;gc.collect();print(f'REDUCED {group}: {count:,} unique unchanged records',flush=True)
    dump(stage/'prepared.json',{'status':'REDUCED_SHARED_SUPPORT_PREPARED','buildProfile':PROFILE_100K,'modeCounts':MODE_COUNTS,'poolCounts':COUNTS,'origin':'Fully replayed original production pools; exact retained private lines, IDs and metadata; all selections hash-bound to original replay checkpoints','checkpoints':summary})

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source-stage',type=Path,required=True);p.add_argument('--stage',type=Path,required=True);a=p.parse_args();prepare(a.source_stage,a.stage)
