"""Retired pilot builder. Use build_mystery_entry.py for corrected production maths."""
import argparse
from pathlib import Path

def capture_sources(folder):
 return {p.name:p.read_bytes() for p in folder.glob('*mystery_extreme*.py')}

def build(base,output):
 raise ValueError('Legacy Normal/Super/Hidden builder retired. Use build_mystery_entry.py with the corrected no-bonus contract.')

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__)
 p.error('Use build_mystery_entry.py prepare/fit/publish/verify; previous pilot semantics are forbidden')
