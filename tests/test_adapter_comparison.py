"""Numerical regression tests for the comparison notebook's actual utility cell."""
import json
import itertools
import math
from pathlib import Path
import re
import unittest
import numpy as np
import torch

NOTEBOOK = Path(__file__).resolve().parents[1] / 'notebooks/rank8_gsm8k_codealpaca_dolly/adapter_comparison_rank8.ipynb'
notebook=json.loads(NOTEBOOK.read_text())
scope=dict(torch=torch,np=np,math=math,re=re,DTYPE=torch.float64)
exec(next(''.join(c['source']) for c in notebook['cells'] if 'CORE_UTILITIES' in ''.join(c['source'])),scope)

class ComparisonNumericsTest(unittest.TestCase):
    def setUp(self):
        torch.manual_seed(7)
        self.A=torch.randn(3,9,dtype=torch.float64)
        self.B=torch.randn(11,3,dtype=torch.float64)
        self.d=scope['thin_svd'](self.A,self.B,2)
        self.dense=2*self.B@self.A

    def test_singular_values_and_norms_match_dense(self):
        torch.testing.assert_close(self.d['s'],torch.linalg.svdvals(self.dense)[:3])
        reconstructed=(self.d['U']*self.d['s'])@self.d['V'].T
        torch.testing.assert_close(reconstructed,self.dense)
        metrics=scope['spectral_metrics'](self.d)
        self.assertAlmostEqual(metrics['frobenius'],float(torch.linalg.norm(self.dense)))
        self.assertAlmostEqual(metrics['rms_update'],float(self.dense.square().mean().sqrt()))
        self.assertEqual(scope['module_info']('base_model.model.model.layers.12.self_attn.q_proj'),(12,'q_proj'))

    def test_pair_geometry_and_gauge_invariance(self):
        R=torch.randn(3,3,dtype=torch.float64)+3*torch.eye(3,dtype=torch.float64)
        changed=scope['thin_svd'](R@self.A,self.B@torch.linalg.inv(R),2)
        self.assertAlmostEqual(scope['cosine'](self.d,changed),1)
        self.assertAlmostEqual(scope['projected_energy_fraction'](self.d,changed,'V',3),1)
        for side in ['U','V']:
            self.assertLess(np.max(scope['principal_angles'](self.d,changed,side,3)),1e-5)
        second=scope['thin_svd'](self.A+0.5,self.B-0.2,2)
        self.assertAlmostEqual(scope['inner'](self.d,second),float((self.dense*(2*(self.B-.2)@(self.A+.5))).sum()))

    def test_merge_compression_and_cancellation(self):
        second=scope['thin_svd'](self.A+0.5,self.B-0.2,2)
        merged=scope['merged_svd']([self.d,second],[.3,.7])
        expected=.3*self.dense+.7*(2*(self.B-.2)@(self.A+.5))
        torch.testing.assert_close((merged['U']*merged['s'])@merged['V'].T,expected)
        opposite=scope['thin_svd'](self.A,self.B,-2)
        self.assertAlmostEqual(scope['cosine'](self.d,opposite),-1)
        cancelled=scope['merged_svd']([self.d,opposite],[.5,.5])
        self.assertLess(scope['energy'](cancelled),1e-20)
        # Zero updates are valid and have undefined cosine, not fabricated alignment.
        zero=scope['thin_svd'](self.A,torch.zeros_like(self.B),2)
        self.assertEqual(scope['spectral_metrics'](zero)['numerical_rank'],0)
        self.assertTrue(math.isnan(scope['cosine'](zero,self.d)))
        scope['merged_svd']([zero,zero],[.5,.5])

if __name__=='__main__':unittest.main()
