"""Build an isolated seven-mode candidate from a verified shared-pool package.

Old six modes remain byte-identical. Only the new mode has different Hidden
weights; no event, board or evaluated payout is modified. Not an upload action.
"""
import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import sys
from fractions import Fraction as F
from mystery_extreme import MODE, COST, RTP, MIX, hidden_mean, integer_scale, verify_law


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(8 * 1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def link_or_copy(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(source, target)
    except OSError:
        shutil.copyfile(source, target)
    if sha(source) != sha(target):
        raise ValueError('Reused artifact hash mismatch')


def capture_sources(folder):
    return {p.name: p.read_bytes() for p in folder.glob('*mystery_extreme*.py')}


def build(base, output):
    builder_sources = capture_sources(Path(__file__).parent)
    if output.exists():
        raise ValueError('Candidate already exists; never replace an accepted or diagnostic package implicitly')
    snapshot = base / 'source_snapshot'
    if not (snapshot / 'max_win_policy.py').is_file():
        raise ValueError('This builder requires a verified shared-pool v13/v14 package with source_snapshot')
    # Execute this explicitly selected local package's evaluator/fitter, not a
    # different revision found incidentally on the ambient import path.
    sys.path.insert(0, str(snapshot))
    super_policy = (base/'configs/super_duration_generation.json').is_file()
    if super_policy:
        from super_duration import install_fitter_policy
        install_fitter_policy()
    from artifacts import summarize_book, weighted_cvar_001_x
    from book_storage import jsonl_reader
    from experience import check_experience
    from gate_weights import fit_gate_weights
    from math_targets import (TIER_POOL_SCALE, MAX_WIN_AMOUNT, MYSTERY_MIX,
        MYSTERY_TAIL_5000_TARGET, MYSTERY_TAIL_10000_TARGET,
        MYSTERY_TAIL_20000_TARGET, MYSTERY_CVAR_001_LIMIT_X, TAIL_LIMITS)
    from max_win_policy import TIER_MAX_PROBABILITY
    from reward_contract import check_reward_contract
    from validate_gates_artifacts import validate_book

    index = json.loads((base / 'publish_files/index.json').read_text())
    if [m['name'] for m in index['modes']] != ['BASE','CHANCE','FEATURE','BONUS','SUPER','MYSTERY']:
        raise ValueError('Expected six original modes, no implicit merging/replacement')
    mystery = next(m for m in index['modes'] if m['name'] == 'MYSTERY')
    if mystery['cost'] != COST:
        raise ValueError('Original Mystery must cost 400x')
    original_hashes = {str(p.relative_to(base)): sha(p) for folder in ['publish_files','configs','forces']
                       for p in (base / folder).rglob('*') if p.is_file()}
    original_lut = [tuple(map(int, row)) for row in csv.reader((base/'publish_files'/mystery['weights']).open())]
    scale = sum(w for _, w, _ in original_lut)
    pool_meta = {t: json.loads((base/f'pools/{t}.metadata.json').read_text()) for t in MIX}
    metas = [r for t in MIX for r in pool_meta[t]]
    if len(metas) != len(original_lut):
        raise ValueError('Shared pool and published Mystery counts differ')
    records = {t: [] for t in MIX}
    print('Replaying every source Mystery book and checking retained metadata...', flush=True)
    count = 0
    with jsonl_reader(base/'publish_files'/mystery['events']) as stream:
        for line in stream:
            book = json.loads(line)
            if count >= len(metas):
                raise ValueError('Extra published book')
            ident, weight, payout = original_lut[count]
            meta = metas[count]
            if ident != count or book['id'] != ident or payout != book['payoutMultiplier'] or weight <= 0:
                raise ValueError('Book/lookup mismatch')
            validate_book(book, 'MYSTERY')
            augmented = {**book, 'poolId': meta['poolId'], 'triggerTier': meta['triggerTier'], 'generation': meta['generation']}
            actual = summarize_book(augmented)
            for key in ['payoutMultiplier','baseGameWins','freeGameWins','triggerTier','has1000Reward',
                        'gates','cascades','eventDigest','experience','rewardMetrics','scatterMetrics','scatterNatural','featureEntryGates']:
                if actual[key] != meta[key]:
                    raise ValueError(f'Metadata differs from replay at {ident}/{key}')
            records[actual['triggerTier']].append(actual)
            count += 1
    if count != len(metas):
        raise ValueError('Truncated source books')
    print(f'{count:,} books replayed; fitting separate Hidden distribution...', flush=True)
    old_weights = {}; offset = 0
    for tier in MIX:
        size = len(records[tier])
        rows = original_lut[offset:offset+size]
        if F(sum(w for _,w,_ in rows),scale) != MYSTERY_MIX[tier]:
            raise ValueError('Source tier mass mismatch')
        old_weights[tier] = integer_scale([w for _,w,_ in rows],TIER_POOL_SCALE)
        offset += size
    means = {t: F(sum(r['payoutMultiplier']*w for r,w in zip(records[t],old_weights[t])),100*TIER_POOL_SCALE) for t in MIX}
    target_hidden = hidden_mean(means['normal'],means['super'])
    extra = []
    for level, limit in [(500000,MYSTERY_TAIL_5000_TARGET),(1000000,MYSTERY_TAIL_10000_TARGET),(2000000,MYSTERY_TAIL_20000_TARGET)]:
        other = sum(MIX[t]*F(sum(w for r,w in zip(records[t],old_weights[t]) if r['payoutMultiplier']>=level),TIER_POOL_SCALE) for t in ['normal','super'])
        allowance = (limit-other)/MIX['hidden']
        if allowance <= 0:
            raise ValueError('Unchanged Normal/Super exhaust tail allowance')
        extra.append(('tail',level,allowance))
    eta = 18000
    other_excess = sum(MIX[t]*F(sum(max(0,r['payoutMultiplier']-eta*100)*w for r,w in zip(records[t],old_weights[t])),100*TIER_POOL_SCALE) for t in ['normal','super'])
    allowance = ((MYSTERY_CVAR_001_LIMIT_X-eta)/1000-other_excess)/MIX['hidden']
    if allowance <= 0:
        raise ValueError('Unchanged Normal/Super exhaust CVaR allowance')
    extra.append(('excess',eta,allowance))
    conditional = {t: old_weights[t] for t in ['normal','super']}
    conditional['hidden'], fit = fit_gate_weights(records['hidden'],TIER_POOL_SCALE,target_hidden,
        atom_cap=F(1,100),max_probability=TIER_MAX_PROBABILITY['hidden'],extra_constraints=extra)
    weights = {t: integer_scale(conditional[t],scale*MIX[t]) for t in MIX}
    rows = [(r,w) for t in MIX for r,w in zip(records[t],weights[t])]
    report = verify_law(rows,scale)
    report['books'] = count
    report['fullEventReplay'] = True
    report['tierExperience'] = {t: check_experience(list(zip(records[t],weights[t])),MODE+'/'+t,payout_cap=F(1,100) if t=='hidden' else F(3,100)) for t in MIX}
    report['rewardContract'] = check_reward_contract(rows,MODE)
    for tier in MIX:
        actual = F(sum(w for r,w in zip(records[tier],conditional[tier]) if r['payoutMultiplier']==MAX_WIN_AMOUNT),TIER_POOL_SCALE)
        if actual != TIER_MAX_PROBABILITY[tier]:
            raise ValueError('Conditional max-win mass changed')
    limits = {**TAIL_LIMITS,500000:MYSTERY_TAIL_5000_TARGET,1000000:MYSTERY_TAIL_10000_TARGET,2000000:MYSTERY_TAIL_20000_TARGET}
    report['tailProbabilities'] = {}
    for level,limit in limits.items():
        probability = F(sum(w for r,w in rows if r['payoutMultiplier']>=level),scale)
        if probability > limit:
            raise ValueError('Tail budget exceeded after integerization')
        report['tailProbabilities'][str(level//100)] = float(probability)
    cvar = weighted_cvar_001_x(rows)
    if cvar > MYSTERY_CVAR_001_LIMIT_X:
        raise ValueError('CVaR budget exceeded')
    report['cvar001x'] = float(cvar)
    mean = COST*RTP
    second = sum(F(r['payoutMultiplier']**2*w,10000*scale) for r,w in rows)
    report['stdDevBaseBetX'] = math.sqrt(float(second-mean**2))
    report['maxWinProbability'] = float(F(sum(w for r,w in rows if r['payoutMultiplier']==MAX_WIN_AMOUNT),scale))
    report['separateHiddenMeanExact'] = str(target_hidden)
    report['normalSuperConditionalDistributionsUnchanged'] = True
    report['scope'] = 'NEW_MODE_ONLY; source Super policy retained'
    if super_policy:
        from super_duration import verify as verify_super
        report['superDuration'] = verify_super(rows,MODE)
    report['status'] = 'LOCAL_CANDIDATE_NOT_UPLOADED_NOT_PRODUCTION_APPROVED'

    output.mkdir(parents=True)
    # Reuse immutable, evaluated books. No output is written before all math gates pass.
    for m in index['modes']:
        for key in ['events','weights']:
            link_or_copy(base/'publish_files'/m[key],output/'publish_files'/m[key])
    books_name = f'books_{MODE}.jsonl.zst'; lut_name = f'lookUpTable_{MODE}_0.csv'
    link_or_copy(base/'publish_files'/mystery['events'],output/'publish_files'/books_name)
    with (output/'publish_files'/lut_name).open('w') as f:
        for i,(record,weight) in enumerate(rows):
            f.write(f"{i},{weight},{record['payoutMultiplier']}\n")
    index['modes'].append({'name':MODE,'cost':COST,'events':books_name,'weights':lut_name})
    dump(output/'publish_files/index.json',index)
    shutil.copytree(base/'configs',output/'configs')
    shutil.copytree(base/'forces',output/'forces')
    # Configuration copies are edited, never the hard-linked original files.
    fe_name = 'config_fe_0_0_the_gates.json'
    fe = json.loads((output/'configs'/fe_name).read_text())
    fe['betModes'][MODE] = {'cost':COST,'rtp':float(RTP),'max_win':25000,'feature':False,'buyBonus':True}
    fe.setdefault('game_rules',{})['mysteryExtreme'] = {'cost':COST,'mix':report['tierMix'],'separatePayoutDistribution':True}
    dump(output/'configs'/fe_name,fe)
    force = json.loads((output/'forces/force.json').read_text());force[MODE]={};dump(output/'forces/force.json',force)
    dump(output/f'forces/force_record_{MODE}.json',[])
    config = json.loads((output/'configs/config.json').read_text())
    config['frontendConfig']['sha256'] = sha(output/'configs'/fe_name)
    config['standardForceFile']['sha256'] = sha(output/'forces/force.json')
    config['bookShelfConfig'].append({'name':MODE,'cost':COST,'rtp':float(RTP),'feature':False,'buyBonus':True,'autoEndRoundDisabled':False,'maxWin':25000,'bookLength':count,'std':report['stdDevBaseBetX']/COST,
        'booksFile':{'file':books_name,'sha256':sha(output/'publish_files'/books_name)},
        'tables':[{'file':lut_name,'sha256':sha(output/'publish_files'/lut_name)}],
        'forceFile':{'file':f'force_record_{MODE}.json','sha256':sha(output/f'forces/force_record_{MODE}.json')}})
    dump(output/'configs/config.json',config)
    # Validate the bytes actually written, not only the in-memory fit.
    written = [tuple(map(int,r)) for r in csv.reader((output/'publish_files'/lut_name).open())]
    if len(written)!=len(rows) or any(i!=j or w!=weight or payout!=r['payoutMultiplier'] for j,((i,w,payout),(r,weight)) in enumerate(zip(written,rows))):
        raise ValueError('Written lookup mismatch')
    verify_law([(r,w) for (r,_),(_,w,_) in zip(rows,written)],scale)
    for path,digest in original_hashes.items():
        if sha(base/path)!=digest:
            raise ValueError('Source package changed during build')
    for m in index['modes'][:-1]:
        for key in ['events','weights']:
            p='publish_files/'+m[key]
            if sha(output/p)!=original_hashes[p]:
                raise ValueError('Existing mode changed')
    report['sixOriginalModesByteIdentical'] = True
    report['sourceLibrary'] = str(base)
    report['sourceHashes'] = original_hashes
    report['newModeHashes'] = {books_name:sha(output/'publish_files'/books_name),lut_name:sha(output/'publish_files'/lut_name)}
    report['fit'] = fit
    dump(output/'configs/mystery_extreme_validation.json',report)
    dump(output/'configs/mystery_extreme_generation.json',{'sourceLibrary':str(base),'inputHashes':original_hashes,'sourceCodeHashes':{p.name:sha(p) for p in snapshot.glob('*.py')},'builderHashes':{name:hashlib.sha256(data).hexdigest() for name,data in builder_sources.items()},'existingValidationAppliesTo':'six original modes only; see mystery_extreme_validation.json for new mode','strictSdkQuarterUnitCompatibility':'not cleared; evaluated quarter-unit pays preserved','liveRgsAcceptance':'not performed'})
    shutil.copytree(snapshot,output/'source_snapshot')
    for name,data in builder_sources.items():
        (output/'source_snapshot'/name).write_bytes(data)
    (output/'README.md').write_text('# The Gates Mystery Extreme — local candidate\n\nSeven modes. Original six book/lookup pairs are byte-identical to the input library. New MYSTERY_EXTREME costs 400x and selects 50/35/15. Normal/Super conditional distributions are retained; Hidden is separately reweighted. No outcomes or evaluated payouts edited.\n\nNOT UPLOADED / NOT PRODUCTION APPROVED. Based on a local pilot, not a confirmed deployed package. Quarter-unit platform compatibility and live RGS acceptance remain open. Super follows the source package duration policy when present; see configs/super_duration_validation.json and the new-mode report.\n\nSee configs/mystery_extreme_validation.json for exact RTP, full new-mode replay, risk/experience checks and hashes. Historical copied reports refer only to the input six modes.\n')
    print(json.dumps({k:report[k] for k in ['mode','cost','books','rtpExact','tierMix','tierMeansX','cvar001x','maxWinProbability','sixOriginalModesByteIdentical','status']},indent=2),flush=True)
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base-library',required=True,type=Path)
    p.add_argument('--output',required=True,type=Path)
    a=p.parse_args()
    build(a.base_library.resolve(),a.output.resolve())
