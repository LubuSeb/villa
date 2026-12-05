"""Test the public helper against the original NumPy expression and real fitter calls."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import statistics
import sys
import time
import warnings

import numpy as np
import scipy
import torch

HERE = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
for name in ("stock", "candidate", "pherc139", "pherc332", "output"):
    parser.add_argument("--"+name, type=Path, required=True)
args = parser.parse_args()
sys.path.insert(0, str(args.candidate.resolve()))
from fiber_trace_geometry import nearest_fiber_line_indices
import spiral_helpers as new_fitter

def original(file):
    spec = importlib.util.spec_from_file_location('upstream_fitter', file)
    old = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = old
    spec.loader.exec_module(old)
    return old

old_fitter = original(args.stock.resolve()/'spiral_helpers.py')

def oracle(line, control):
    return ((line[None, :, :] - control[:, None, :]) ** 2).sum(axis=-1).argmin(axis=1)

def stress():
    counts = {}
    combos = [(np.float16,np.float16),(np.float32,np.float32),(np.float64,np.float64),
              (np.float32,np.float64),(np.float64,np.float32),(np.int16,np.float32),
              (np.int64,np.float64),(np.uint8,np.uint8),(np.int16,np.int16),(np.int64,np.int64)]
    rng = np.random.default_rng(20261203)
    with np.errstate(over='ignore',invalid='ignore',under='ignore'):
        for line_dtype, control_dtype in combos:
            pair=line_dtype.__name__ + '/' + control_dtype.__name__
            checks = 0
            for i in range(108):
                line = rng.normal(size=(64,3)).astype(line_dtype)
                control = line[rng.integers(0,len(line),18)].astype(control_dtype)
                if i%2==0:
                    control[1]=control[1]+control_dtype(1)
                if i%3==0:
                    line[13:17]=line[12]
                    control[2]=line[12]
                if i%4==0:
                    line[:, :2]=0
                    control[:, :2]=0
                if i%5==0:
                    line=line[:, ::-1];control=control[:,::-1]
                if i%7==0 and np.issubdtype(line_dtype,np.floating):
                    line[2,0]=np.inf
                if i%11==0 and np.issubdtype(control_dtype,np.floating):
                    control[3,1]=np.nan
                if i%13==0 and np.issubdtype(line_dtype,np.floating) and np.issubdtype(control_dtype,np.floating):
                    scale=np.sqrt(np.finfo(np.result_type(line,control)).smallest_subnormal)
                    line=(line*scale).astype(line_dtype);control=(control*scale).astype(control_dtype)
                if i%17==0 and np.issubdtype(line_dtype,np.floating):
                    line[1,2]=np.finfo(line_dtype).max
                    line[2,2]=-np.finfo(line_dtype).max
                if i%19==0:
                    line=line[::-1]
                for n in (0,1,len(control)):
                    a=nearest_fiber_line_indices(line,control[:n]);b=oracle(line,control[:n])
                    np.testing.assert_array_equal(a,b);checks+=n
            counts[pair]=checks
    for v in (1,2,8):
        line=np.zeros((1,3),np.float64);ctrl=np.full((v,3),.25)
        np.testing.assert_equal(oracle(line,ctrl),nearest_fiber_line_indices(line,ctrl))
    # Every mixed dtype has exactly 2,052 checked indices, plus 11 checks above.
    return counts

def read_all(path,dtype):
    values=[]
    for p in sorted(path.glob('*.json')):
        d=json.loads(p.read_bytes())
        c=[x['position'] if isinstance(x,dict) else x for x in d.get('control_points',[])]
        line=np.asarray(d.get('line_points',[]),dtype=dtype).reshape((-1,3))
        controls=np.asarray(c,dtype=dtype).reshape((-1,3))
        values.append((p.name,controls,line))
    return values

def run_fitter(values):
    named={'upstream':old_fitter.fiber_control_span,'candidate':new_fitter.fiber_control_span}
    expected={}
    totals={key:[] for key in named}
    for repeat in range(4):
        for name in (['upstream','candidate'] if repeat in (0,3) else ['candidate','upstream']):
            total=0.
            for path, c, l in values:
                start=time.perf_counter()
                span,offset,indices=named[name](c,l)
                total+=time.perf_counter()-start
                digest=(int(offset),hashlib.sha256(span.tobytes()).hexdigest(),hashlib.sha256(indices.astype('<i8').tobytes()).hexdigest())
                if path in expected: assert expected[path]==digest,(name,path)
                else: expected[path]=digest
            totals[name].append(total)
    return dict(files=len(values),controls=sum(len(c) for _,c,l in values),vertices=sum(len(l) for _,c,l in values),
                seconds=totals,medians={k:statistics.median(v) for k,v in totals.items()},
                digest=hashlib.sha256(json.dumps(expected,sort_keys=True).encode()).hexdigest())

if __name__=='__main__':
    report={'python':sys.version,'numpy':np.__version__,'scipy':scipy.__version__,'torch':torch.__version__,'cuda_runtime':torch.version.cuda,
            'stress_indices':stress(),'fitter':{}}
    for scroll,folder in [('PHerc0332',args.pherc332),('PHerc0139',args.pherc139)]:
        for dtype in (np.float64,np.float32):
            result=run_fitter(read_all(folder,dtype))
            report['fitter'][scroll+'_'+dtype.__name__]=result
            assert result['files']=={'PHerc0332':255,'PHerc0139':60}[scroll]
            print(scroll,dtype.__name__,result['medians'],flush=True)
    args.output.write_text(json.dumps(report,indent=2))
    print(sum(report['stress_indices'].values())+11,'stress indices matched',flush=True)

