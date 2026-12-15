import unittest
from fractions import Fraction as F
from mystery_extreme import COST, RTP, MIX, hidden_mean, integer_scale, verify_law

class ExtremeContract(unittest.TestCase):
    def test_economics_require_separate_hidden(self):
        self.assertEqual(hidden_mean(F(2883,10)), F(56699,30))
        self.assertNotIn('normal',MIX)
        self.assertEqual(MIX,{'none':F(1,2),'super':F(7,20),'hidden':F(3,20)})
        self.assertEqual(COST,400)
        self.assertEqual(RTP,F(961,1000))

    def test_exact_scaling_preserves_law(self):
        self.assertEqual(integer_scale([2,3,5],100),[20,30,50])
        for weights,mass in [([2,3],3),([0,1],5),([True,2],3),([],3)]:
            with self.assertRaises(ValueError): integer_scale(weights,mass)

    def fixture(self):
        # Integer book units; a true zero branch and1889.9667x Hidden mean.
        return [({'triggerTier':None,'payoutMultiplier':0},300),
                ({'triggerTier':'super','payoutMultiplier':28830},210),
                ({'triggerTier':'hidden','payoutMultiplier':188996},30),
                ({'triggerTier':'hidden','payoutMultiplier':188997},60)]

    def test_final_integer_law_exact(self):
        result=verify_law(self.fixture(),600)
        self.assertEqual(result['rtpExact'],'961/1000')
        self.assertEqual(result['tierMix'],{'none':.5,'super':.35,'hidden':.15})

    def test_normal_is_impossible(self):
        rows=self.fixture();rows[0][0]['triggerTier']='normal'
        with self.assertRaises(ValueError):verify_law(rows,600)

    def test_bad_mix_ev_payout_and_zero_weights_fail_closed(self):
        for mutate in ['mix','payout','zero','bool','cap']:
            rows=self.fixture()
            if mutate=='mix': rows[0]=(rows[0][0],299);rows[1]=(rows[1][0],211)
            elif mutate=='payout':rows[0][0]['payoutMultiplier']+=1
            elif mutate=='zero':rows[0]=(rows[0][0],0)
            elif mutate=='bool':rows[0]=(rows[0][0],True)
            else:rows[0][0]['payoutMultiplier']=2_500_001
            with self.assertRaises(ValueError):verify_law(rows,600)

    def test_builder_refuses_replacement_and_missing_engine_before_writing(self):
        import tempfile
        from pathlib import Path
        from build_mystery_extreme import build
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with self.assertRaises(ValueError): build(root,root)
            output=root/'candidate'
            with self.assertRaises(ValueError): build(root,output)
            self.assertFalse(output.exists())

    def test_build_provenance_uses_frozen_bytes_not_later_edits(self):
        import tempfile
        from pathlib import Path
        from build_mystery_extreme import capture_sources
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'mystery_extreme.py';p.write_text('original')
            snapshot=capture_sources(Path(tmp));p.write_text('later edit')
            self.assertEqual(snapshot[p.name],b'original')

if __name__=='__main__':unittest.main()
