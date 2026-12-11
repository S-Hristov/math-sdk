import hashlib,json,tempfile,unittest
from pathlib import Path
import zstandard as zstd
import production_verify as v
class ScanTests(unittest.TestCase):
 def fixture(self,folder,mutation=None):
  events=[{'type':'setWin','index':0,'amount':25},{'type':'finalWin','index':1,'amount':25}]
  b={'id':0,'events':events,'payoutMultiplier':25,'criteria':'base','baseGameWins':.25,'freeGameWins':0}
  if mutation:mutation(b)
  line=json.dumps(b,separators=(',',':'))+'\n';frame=folder/'0000000000.jsonl.zst';frame.write_bytes(zstd.ZstdCompressor().compress(line.encode()));done=folder/'0000000000.done.json'
  done.write_text(json.dumps({'start':0,'mode':'BASE','compressedSha256':v.sha(frame),'payouts':[25],'records':1,'events':2,'maximumRoundBytes':len(line.encode())}))
  return done
 def test_hundredths_and_all_frames_pass(self):
  with tempfile.TemporaryDirectory()as d:
   done=self.fixture(Path(d));scan=json.loads(Path(v.scan_frame(done)).read_text());self.assertEqual(scan['rows'],[[0,25,None,0,'0']])
 def test_wrong_payout_split_fails(self):
  with tempfile.TemporaryDirectory()as d:
   done=self.fixture(Path(d),lambda b:b.update(baseGameWins=.3))
   with self.assertRaises(ValueError):v.scan_frame(done)
 def test_wrong_event_index_fails(self):
  with tempfile.TemporaryDirectory()as d:
   done=self.fixture(Path(d),lambda b:b['events'][0].update(index=7))
   with self.assertRaises(ValueError):v.scan_frame(done)
 def test_tampered_compressed_frame_fails(self):
  with tempfile.TemporaryDirectory()as d:
   done=self.fixture(Path(d));frame=Path(d)/'0000000000.jsonl.zst';frame.write_bytes(frame.read_bytes()+b'x')
   with self.assertRaises(ValueError):v.scan_frame(done)

class SymbolScanTests(unittest.TestCase):
 def test_counts_paid_bonus_symbols_from_actual_published_events(self):
  with tempfile.TemporaryDirectory()as d:
   folder=Path(d)
   events=[{'type':'freeSpinTrigger','tier':'normal','source':'buy'},
    {'type':'updateFreeSpin'},
    {'type':'cascadeWin','wins':[{'symbol':'SUN_MEDALLION'},{'symbol':'AMBER_GEM'}]},
    {'type':'freeSpinEnd','spinsPlayed':1,'amount':270},
    {'type':'finalWin','amount':270}]
   events=[dict(e,index=i)for i,e in enumerate(events)]
   book={'id':0,'events':events,'payoutMultiplier':270,'criteria':'normal','baseGameWins':0,'freeGameWins':2.7}
   line=json.dumps(book,separators=(',',':'))+'\n';frame=folder/'0000000000.jsonl.zst';frame.write_bytes(zstd.ZstdCompressor().compress(line.encode()));done=folder/'0000000000.done.json'
   done.write_text(json.dumps({'start':0,'mode':'BONUS','compressedSha256':v.sha(frame),'payouts':[270],'records':1,'events':len(events),'maximumRoundBytes':len(line.encode())}))
   metrics=json.loads(Path(v.scan_frame(done)).read_text())['symbolMetrics'][0]
   self.assertEqual((metrics['clusters'],metrics['premiumClusters'],metrics['premiumBonus']),(2,1,1))
   self.assertEqual(metrics['SUN_MEDALLION'],1);self.assertEqual(metrics['AMBER_GEM'],1)

 def test_cache_is_invalidated_by_symbol_collector_source_hash(self):
  from unittest.mock import patch
  with tempfile.TemporaryDirectory()as d:
   done=ScanTests().fixture(Path(d));cache=Path(v.scan_frame(done));previous=json.loads(cache.read_text());original=v.sha
   with patch.object(v,'sha',side_effect=lambda p:'0'*64 if p.name=='symbol_participation.py'else original(p)):
    current=json.loads(Path(v.scan_frame(done)).read_text())
   self.assertNotEqual(previous['codeSha256'],current['codeSha256'])
   self.assertEqual(current['rows'],previous['rows'])

if __name__=='__main__':unittest.main()
