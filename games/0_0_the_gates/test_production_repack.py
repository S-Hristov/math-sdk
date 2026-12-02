import hashlib,json,tempfile,unittest
from pathlib import Path
import zstandard as z
import production_repack as p

class SingleFrameTests(unittest.TestCase):
    def source(self, root):
        source = root/'source';(source/'maths').mkdir(parents=True)
        a = b'{"id":0,"events":[],"payoutMultiplier":25}\n'
        b = b'{"id":1,"events":[],"payoutMultiplier":100}\n'
        for mode in ['BASE','CHANCE']:
            (source/f'maths/books_{mode}.jsonl.zst').write_bytes(z.ZstdCompressor().compress(a)+z.ZstdCompressor().compress(b))
            (source/f'maths/{mode}.csv').write_text('0,1,25\n1,2,100\n')
        (source/'maths/index.json').write_text(json.dumps({'modes':[{'name':m,'cost':1,'events':f'books_{m}.jsonl.zst','weights':f'{m}.csv'}for m in ['BASE','CHANCE']]}))
        manifest={str(f.relative_to(source)):p.sha(f)for f in source.rglob('*')if f.is_file()}
        p.dump(source/'READY.json',{'recordsByMode':{'BASE':2,'CHANCE':2},'sha256':manifest,'finiteLutStatisticalConvergence':True})
        return source,a+b

    def test_multiple_frames_rejected_by_independent_scan(self):
        with tempfile.TemporaryDirectory()as d:
            source,_=self.source(Path(d))
            with self.assertRaises(ValueError):p.scan_single_frame(source/'maths/books_BASE.jsonl.zst')

    def test_full_repack_keeps_all_rounds_and_decoded_bytes(self):
        with tempfile.TemporaryDirectory()as d:
            root=Path(d);source,raw=self.source(root);dest=root/'repack'
            before=p.sha(source/'maths/books_BASE.jsonl.zst')
            report=p.run(source,dest,workers=1,threads=1,level=1,qualification=True)
            for m in ['BASE','CHANCE']:
                self.assertEqual(p.scan_single_frame(dest/f'maths/books_{m}.jsonl.zst')['decodedSha256'],hashlib.sha256(raw).hexdigest())
                self.assertEqual(report['modes'][m]['records'],2)
                self.assertTrue(report['modes'][m]['lookupUnchanged'])
            self.assertEqual(p.sha(source/'maths/books_BASE.jsonl.zst'),before)
            p.run(source,dest,workers=1,threads=1,level=1,qualification=True)
            self.assertEqual(len(list((dest/'maths').iterdir())),5)

    def test_source_hash_mismatch_fails_closed(self):
        with tempfile.TemporaryDirectory()as d:
            root=Path(d);source,_=self.source(root)
            (source/'maths/BASE.csv').write_text('0,1,999\n')
            with self.assertRaises(ValueError):p.run(source,root/'repack',qualification=True)

    def test_truncated_frame_rejected(self):
        with tempfile.TemporaryDirectory()as d:
            f=Path(d)/'truncated.zst';f.write_bytes(z.ZstdCompressor().compress(b'one\n')[:-1])
            with self.assertRaises(ValueError):p.scan_single_frame(f)

if __name__=='__main__':unittest.main()
