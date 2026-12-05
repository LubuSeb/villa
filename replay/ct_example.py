"""Show two independent PHerc. 332 bracketing outputs on their registered CT slice."""
import argparse
import concurrent.futures
import hashlib
import json
import math
from pathlib import Path
import sqlite3
from urllib.request import Request, urlopen
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps

VOLUME = '20251211183505'
ROOT = 'https://vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com/PHerc0332/volumes/20251211183505-2.399um-0.2m-78keV-masked.zarr/'
def sha(b): return hashlib.sha256(b).hexdigest()
def read(p): return json.loads(p.read_bytes())
def get_image_slice():
    with urlopen(ROOT+'0/.zarray',timeout=12) as res: meta=json.load(res)
    assert meta['chunks']==[128,128,128] and meta['dtype']=='|u1' and meta['compressor'] is None and meta['order']=='C'
    n=160; z=21751; x0=6592; y0=6577
    jobs=[(y,x) for y in range(y0//128,(y0+n-1)//128+1) for x in range(x0//128,(x0+n-1)//128+1)]
    start=(z%128)*128*128; size=128*128
    def load(pos):
        y,x=pos
        key=f'0/{z//128}/{y}/{x}'
        req=Request(ROOT+key, headers={'Range':f'bytes={start}-{start+size-1}', 'Accept-Encoding':'identity'})
        with urlopen(req,timeout=20) as res:
            data=res.read()
            if res.status==206:
                assert res.headers['Content-Range'].split('/')[0]==f'bytes {start}-{start+size-1}'
            else:
                assert len(data)==128**3
                data=data[start:start+size]
        assert len(data)==size
        return y,x,Image.frombytes('L',(128,128),data),{'key': key, 'byte_range':[start,start+size-1],'sha256':sha(data)}
    crop=Image.new('L',(n,n)); receipts=[]
    with concurrent.futures.ThreadPoolExecutor(4) as threads:
        for y,x,picture,receipt in threads.map(load,jobs):
            crop.paste(picture,(x*128-x0,y*128-y0));receipts.append(receipt)
    return crop,x0,y0,z,receipts

def inputs(cli, database):
    tallies={}
    for folder in ('fibers','backup'):
        digest=lambda mode:{p.name:sha(p.read_bytes()) for p in (cli/f'apply-{mode}'/folder).glob('*.json')}
        a,b=digest('stock'),digest('candidate')
        assert a==b
        tallies[folder]=len(a)
    outputs={}
    db=sqlite3.connect(database.resolve().as_uri()+'?mode=ro',uri=True)
    for mode in ('stock','candidate'):
        run=cli/('apply-'+mode)
        links=read(run/'links.json')['links']
        assert len(links)==4
        link=links[0]; endpoints={}
        for role in ('horizontal','vertical'):
            name=link[role]; index=link[role+'_line_index']
            obj=read(run/'fibers'/name)
            position=obj['line_points'][index]
            frame=json.loads(db.execute("select json_extract(meta,'$.coordinates') from objects where hex(uuid)=upper(replace(?,'-',''))",(obj['uuid'],)).fetchone()[0])
            assert frame=={'volume_uuid':VOLUME,'scale_factor':1}
            endpoints[role]={'file':name,'vertex':index,'xyz':position,'volume':frame}
        outputs[mode]=endpoints
    db.close()
    assert outputs['stock']==outputs['candidate'] and tallies=={'fibers':255,'backup':20}
    return outputs,tallies

def build(cli, database, out):
    out.mkdir(parents=True,exist_ok=False)
    data,counts=inputs(cli,database);crop,x0,y0,z,parts=get_image_slice()
    raw_hash=sha(crop.tobytes());crop.save(out/'ct-crop.png')
    levels=sorted(crop.tobytes());lo,hi=levels[len(levels)//100],levels[-len(levels)//100]
    assert hi-lo>8
    gray=crop.point(lambda v:max(0,min(255,round(255*(v-lo)/(hi-lo)))))
    metric=read(cli/'replication.json')['medians']
    cells={};bounds=(x0,y0,z);width=382
    for mode,ends in data.items():
        cell=gray.resize((width,width),Image.Resampling.BILINEAR).convert('RGB');pen=ImageDraw.Draw(cell)
        for role,info in ends.items():
            x,y,zz=info['xyz'];assert abs(zz-z)<1
            X,Y=(x-x0+.5)*width/crop.width,(y-y0+.5)*width/crop.height
            box=(X-9,Y-9,X+9,Y+9);outer=(X-11,Y-11,X+11,Y+11)
            if role=='horizontal':
                pen.ellipse(outer,outline='#12232d',width=5);pen.ellipse(box,outline='#55dfef',width=3)
            else:
                pen.rectangle(outer,outline='#2d2119',width=5);pen.rectangle(box,outline='#ffc75b',width=3)
        cells[mode]=cell
    assert ImageChops.difference(cells['stock'],cells['candidate']).getbbox() is None
    bg='#f8f8f4';fg='#1a2e33';muted='#465f64'
    im=Image.new('RGB',(924,620),bg); d=ImageDraw.Draw(im)
    def text(x,y,s,n,b=False,color=fg):
        try:
            font=ImageFont.truetype('segoeuib.ttf' if b else 'segoeui.ttf',n)
        except OSError:
            try: font=ImageFont.truetype('DejaVuSans-Bold.ttf' if b else 'DejaVuSans.ttf',n)
            except OSError: font=ImageFont.load_default(size=n)
        d.text((x,y),s,font=font,fill=color,anchor='lt')
    text(32,23,'PHerc. 332  ·  one proposed fiber link',31,True)
    text(33,70,'CT slice 21,751  ·  native X–Y view  ·  same crop and contrast',19,False,muted)
    for mode,title,left in [('stock','Before  ·  upstream Villa',38),('candidate','After  ·  fiber patch',504)]:
        text(left,113,title,23,True)
        im.paste(cells[mode],(left,151))
        val=metric[mode]
        text(left,551,f"{val['seconds']:.2f} s   /   {val['peak_bytes']/2**20:.0f} MiB",24,True)
    text(39,594,'Median full-command time and peak worker memory, four runs per version',16,False,muted)
    im.save(out/'pherc332-before-after.png')
    (out/'comparison.json').write_text(json.dumps({'volume':ROOT,'crop_xyz':bounds,'width_px':crop.width,'ct_raw_sha256':raw_hash,'contrast_u8':[lo,hi],'chunk_validation':parts,'endpoints':data,'identical_applied_files':counts,'medians':metric,'matched_overlay_pixels':width*width},indent=2))
    print('Compared',counts,'files; raw crop range',crop.getextrema(),'contrast',lo,hi,'medians',metric)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cli',required=True,type=Path,help='Complete replay output containing both apply runs')
    parser.add_argument('--db',required=True,type=Path,help='Working copy of the frozen database next to its WAL')
    parser.add_argument('--out',required=True,type=Path,help='New output directory')
    args=parser.parse_args()
    build(args.cli,args.db,args.out)

