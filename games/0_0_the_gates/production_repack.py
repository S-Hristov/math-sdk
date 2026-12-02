"""Repack a verified Gates bundle to SDK-style single-frame Zstandard.
Compression transport only. Full decoded SHA256, ordered line count, unchanged
lookup/index/frontend hashes and original validation evidence are preserved.
Studio acceptance is NOT inferred from this local compatibility test.
"""
from __future__ import annotations
import argparse
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import multiprocessing
import os
from pathlib import Path
import shutil
import time
import zstandard as zstd

LIMIT = (1 << 32) - 1
RESERVE = 15 * 1024**3


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(8 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def dump(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, indent=2) + '\n')
    os.replace(temporary, path)


def scan_single_frame(path):
    """Independent decoder must finish once, only at physical end-of-file."""
    decoder = zstd.ZstdDecompressor().decompressobj()
    digest = hashlib.sha256()
    size = lines = 0
    last = b''
    with Path(path).open('rb') as f:
        while compressed := f.read(64 << 10):
            if decoder.eof:
                raise ValueError('More than one frame or trailing data')
            raw = decoder.decompress(compressed)
            if decoder.unused_data:
                raise ValueError('More than one frame or trailing data')
            digest.update(raw)
            size += len(raw)
            lines += raw.count(b'\n')
            if raw:
                last = raw[-1:]
        if not decoder.eof:
            raise ValueError('Truncated or empty Zstandard frame')
    if last != b'\n':
        raise ValueError('JSONL missing final newline')
    return {'decodedSha256': digest.hexdigest(), 'decodedBytes': size,
            'records': lines, 'zstdFrames': 1}


def repack_one(job):
    source, output, expected_hash, expected_rows, level, threads = job
    source, output = Path(source), Path(output)
    checkpoint = output.parent.parent / 'validation' / 'repack' / (output.name + '.json')
    source_hash = sha(source)
    if source_hash != expected_hash:
        raise ValueError('Original verified source changed: ' + str(source))
    code_hash = sha(Path(__file__))
    if checkpoint.exists():
        proof = json.loads(checkpoint.read_text())
        if (proof['sourceCompressedSha256'] != source_hash
                or proof['toolSha256'] != code_hash
                or sha(output) != proof['compressedSha256']
                or proof['records'] != expected_rows
                or proof['level'] != level or proof['threads'] != threads):
            raise ValueError('Resume checkpoint differs')
        print('REUSED verified single frame ' + output.name, flush=True)
        return proof
    if output.exists():
        raise ValueError('Unexpected completed output without checkpoint')
    if shutil.disk_usage(output.parent).free < RESERVE:
        raise RuntimeError('Free disk reserve reached; original bundle untouched')
    temporary = output.with_suffix(output.suffix + '.tmp')
    digest = hashlib.sha256()
    size = lines = 0
    next_progress = 1 << 30
    started = time.monotonic()
    compressor = zstd.ZstdCompressor(level=level, threads=threads, write_checksum=False)
    with source.open('rb') as f, zstd.ZstdDecompressor().stream_reader(f) as reader:
        with temporary.open('wb') as out, compressor.stream_writer(out) as writer:
            while raw := reader.read(4 << 20):
                digest.update(raw)
                size += len(raw)
                lines += raw.count(b'\n')
                writer.write(raw)
                if size >= next_progress:
                    print(f'REPACK {output.name}: {size / 1024**3:.1f} GiB decoded, {lines:,} rounds', flush=True)
                    next_progress = size + (1 << 30)
                    if shutil.disk_usage(output.parent).free < RESERVE:
                        raise RuntimeError('Free disk reserve reached; partial transport retained')
    if lines != expected_rows:
        raise ValueError('Original decoded count differs from production report')
    if temporary.stat().st_size >= LIMIT:
        raise ValueError('Single-frame book exceeds platform compressed-size limit')
    actual = scan_single_frame(temporary)
    if actual != {'decodedSha256': digest.hexdigest(), 'decodedBytes': size,
                  'records': lines, 'zstdFrames': 1}:
        raise ValueError('Decoded JSON changed during compression')
    if sha(source) != source_hash:
        raise ValueError('Original source changed during repack')
    os.replace(temporary, output)
    proof = {**actual, 'sourceCompressedSha256': source_hash,
             'compressedSha256': sha(output), 'compressedBytes': output.stat().st_size,
             'level': level, 'threads': threads, 'toolSha256': code_hash,
             'seconds': time.monotonic() - started,
             'status': 'PASS_EXACT_DECODED_BYTES_AND_SINGLE_FRAME'}
    dump(checkpoint, proof)
    print(f'REPACK PASS {output.name}: {lines:,} rounds, {output.stat().st_size:,} bytes; exact decoded SHA256 unchanged', flush=True)
    return proof


def copy_verified(source, output, expected):
    if sha(source) != expected:
        raise ValueError('Original manifest mismatch: ' + str(source))
    if output.exists():
        if sha(output) != expected:
            raise ValueError('Existing transport copy differs')
    else:
        shutil.copy2(source, output)
    if sha(output) != expected:
        raise ValueError('Copy hash mismatch')


def run(source, destination, workers=2, threads=3, level=15, qualification=False):
    source, destination = source.resolve(), destination.resolve()
    if source == destination:
        raise ValueError('Never overwrite source bundle')
    original_ready = source / 'READY.json'
    ready = json.loads(original_ready.read_text())
    index = json.loads((source / 'maths/index.json').read_text())
    if not qualification and (min(ready['recordsByMode'].values()) < 500000
            or len(index['modes']) != 7 or not ready.get('finiteLutStatisticalConvergence')):
        raise ValueError('Requires complete validated seven-mode production')
    if sha(source / 'maths/index.json') != ready['sha256']['maths/index.json']:
        raise ValueError('Original index changed')
    if destination.exists() and destination.is_relative_to(source):
        raise ValueError('Destination cannot be inside source')
    if destination.is_relative_to(source):
        raise ValueError('Destination cannot be inside source')
    plan = {'source': str(source), 'sourceReadySha256': sha(original_ready),
            'level': level, 'threads': threads, 'workers': workers,
            'toolSha256': sha(Path(__file__)), 'qualificationOnly': qualification}
    marker = destination / 'repack_plan.json'
    if destination.exists() and not marker.exists() and any(destination.iterdir()):
        raise ValueError('Refuse to overwrite unowned destination')
    destination.mkdir(parents=True, exist_ok=True)
    if marker.exists() and json.loads(marker.read_text()) != plan:
        raise ValueError('Resume plan changed')
    dump(marker, plan)
    maths = destination / 'maths'
    maths.mkdir(exist_ok=True)
    validation = destination / 'validation'
    validation.mkdir(exist_ok=True)
    copy_verified(source / 'maths/index.json', maths / 'index.json', ready['sha256']['maths/index.json'])
    jobs = []
    canonical_by_hash = {}
    aliases = {}
    for mode in index['modes']:
        name, events, weights = mode['name'], mode['events'], mode['weights']
        if Path(events).name != events or Path(weights).name != weights:
            raise ValueError('Expected safe artifact-local file names')
        copy_verified(source / 'maths' / weights, maths / weights,
                      ready['sha256']['maths/' + weights])
        h = ready['sha256']['maths/' + events]
        if h in canonical_by_hash:
            aliases[events] = canonical_by_hash[h]
        else:
            canonical_by_hash[h] = events
            jobs.append((source / 'maths' / events, maths / events, h,
                         ready['recordsByMode'][name], level, threads))
    ctx = multiprocessing.get_context('spawn')
    with ProcessPoolExecutor(max_workers=workers, mp_context=ctx) as pool:
        proofs = list(pool.map(repack_one, jobs))
    by_file = {Path(job[1]).name: proof for job, proof in zip(jobs, proofs)}
    for alias, canonical in aliases.items():
        proof = by_file[canonical]
        path = maths / alias
        if path.exists():
            if sha(path) != proof['compressedSha256']:
                raise ValueError('Reused event payload changed')
        else:
            os.link(maths / canonical, path)
        by_file[alias] = {**proof, 'identicalPayloadFrom': canonical}
    modes = {}
    for mode in index['modes']:
        proof = by_file[mode['events']]
        count = total = moment = 0
        with (maths / mode['weights']).open() as f:
            for i, line in enumerate(f):
                parts = line.rstrip('\n').split(',')
                if len(parts) != 3 or any(not v.isascii() or not v.isdecimal() for v in parts):
                    raise ValueError('Invalid plain uint64 CSV')
                identifier, weight, payout = map(int, parts)
                if identifier != i or not 0 < weight < 1 << 64 or not 0 <= payout < 1 << 64:
                    raise ValueError('Invalid lookup IDs/weights/payouts')
                count += 1
                total += weight
                moment += weight * payout
        if count != ready['recordsByMode'][mode['name']] or count != proof['records'] or not 0 < total < 1 << 64:
            raise ValueError('Repacked mode count/weight mismatch')
        from fractions import Fraction
        rtp = Fraction(moment, total * 100 * Fraction(str(mode['cost'])))
        if not qualification and abs(rtp - Fraction(961, 1000)) > Fraction(1, 100000000):
            raise ValueError('Unchanged lookup RTP differs from target')
        modes[mode['name']] = {**proof, 'cost': mode['cost'], 'exactRtp': str(rtp),
                              'lookupSha256': sha(maths / mode['weights']),
                              'lookupUnchanged': True, 'decodedJsonUnchanged': True}
    expected_names = {'index.json'} | {m[k] for m in index['modes'] for k in ('events', 'weights')}
    if {p.name for p in maths.iterdir()} != expected_names:
        raise ValueError('Unexpected upload files (no .DS_Store allowed)')
    if (source / 'frontend.zip').exists():
        copy_verified(source / 'frontend.zip', destination / 'frontend.zip', ready['sha256']['frontend.zip'])
    original_evidence = validation / 'original'
    if not original_evidence.exists() and (source / 'validation').exists():
        shutil.copytree(source / 'validation', original_evidence,
                        ignore=shutil.ignore_patterns('.DS_Store', '__pycache__', '*.pyc'))
    shutil.copy2(original_ready, validation / 'original_READY.json')
    shutil.copy2(Path(__file__), validation / 'production_repack.py')
    report = {'status': 'PASS_LOCAL_SINGLE_FRAME_COMPATIBILITY_NOT_STUDIO_ACCEPTED',
              'rootCause': 'UNCONFIRMED; generic server publish error. Multiframe decoder compatibility is a hypothesis, not a confirmed platform defect.',
              'change': 'Compressed container only; exact decoded JSON bytes/order, index, weights, payouts, modes and frontend unchanged.',
              'sourceBundle': str(source), 'sourceReadySha256': sha(original_ready),
              'modes': modes, 'zstdFramesPerBook': 1, 'sourceBundleModified': False,
              'originalMathAndSamplingEvidence': 'validation/original/',
              'studioPublicationAcceptance': 'NOT_TESTED'}
    dump(validation / 'repack_validation.json', report)
    (destination / 'README.txt').write_text(
        'THE GATES — SINGLE-FRAME COMPATIBILITY REUPLOAD\n\n'
        'Upload ONLY maths/ (15 files: index.json + 7 books + 7 CSVs).\n'
        'Replace the seven books in Studio so it actually syncs new compressed hashes, then retry Publish math.\n'
        'No frontend reupload needed; included frontend.zip is byte-identical to the prior package.\n\n'
        'All seven books now each have ONE SDK-style continuous Zstandard frame.\n'
        'Every decoded JSON byte and line order matches the original verified build.\n'
        'All weights/index/frontend hashes unchanged; no RTP, outcome, feature, reward or payout changes.\n'
        '7 modes; 7M records; min500k/mode; target96.1%; original Super and Mystery checks retained.\n'
        'Original full math/20B-per-mode finite-LUT sampling evidence: validation/original/.\n'
        'Current compressed hashes/sizes, raw-byte equality and frame/count checks: validation/repack_validation.json.\n\n'
        'IMPORTANT: This is a conservative transport compatibility test, not a proven fix for ERR_INTERNAL.\n'
        'Multiple concatenated frames are valid Zstandard but some decoders stop after the first frame.\n'
        'No Studio publish or remote acceptance has been performed. If it still fails, obtain the failed publish response/request ID and platform logs.\n'
        'Original Downloads package is untouched. Ignore its compressed-file hashes when checking this repack; use the new READY.json.\n')
    hashes = {str(p.relative_to(destination)): sha(p) for p in sorted(destination.rglob('*'))
              if p.is_file() and p.name != 'READY.json'}
    dump(destination / 'READY.json', {'status': report['status'],
        'recordsByMode': ready['recordsByMode'], 'finiteLutStatisticalConvergence': ready.get('finiteLutStatisticalConvergence'),
        'samplingEvidenceAppliesBecause': 'Exact uncompressed JSON and all selection weights unchanged',
        'sourceReadySha256': sha(original_ready), 'sha256': hashes,
        'qualificationOnly': qualification})
    print('COMPATIBILITY PACKAGE COMPLETE: ' + str(destination), flush=True)
    return report


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source-bundle', type=Path, required=True)
    p.add_argument('--destination', type=Path, required=True)
    p.add_argument('--workers', type=int, default=2)
    p.add_argument('--threads', type=int, default=3)
    p.add_argument('--level', type=int, default=15)
    a = p.parse_args()
    if not 1 <= a.workers <= 2 or not 1 <= a.threads <= 4 or not 1 <= a.level <= 19:
        p.error('Use bounded resources: workers1..2, threads1..4, level1..19')
    run(a.source_bundle, a.destination, a.workers, a.threads, a.level)
