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
if __name__=='__main__':unittest.main()
