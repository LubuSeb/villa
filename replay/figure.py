"""Plot the first reported link in native scan coordinates and the paired CLI results."""
import argparse
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

def make_figure(annotations, results, dest):
    cli = json.loads((results/"cli.json").read_bytes())
    link = json.loads((results/"links.json").read_bytes())["links"][0]
    colors = {"horizontal":"#135b70","vertical":"#b44b20"}
    traces, ends = {}, {}
    for kind in colors:
        points = json.loads((annotations/link[kind]).read_bytes())["line_points"]
        index = link[kind+"_line_index"]
        traces[kind] = [(p[0],p[2]) for p in points[max(0,index-320):index+321]]
        ends[kind] = (points[index][0], points[index][2])
    image = Image.new("RGB",(1140,612),"#fafaf6")
    draw=ImageDraw.Draw(image)
    def font(n,b=False):
        for v in (("segoeuib.ttf" if b else "segoeui.ttf"),("DejaVuSans-Bold.ttf" if b else "DejaVuSans.ttf")):
            try: return ImageFont.truetype(v,n)
            except OSError: pass
        return ImageFont.load_default(size=n)
    def txt(x,y,s,size=18,b=False,ink="#1b3037"):
        draw.text((x,y),s,font=font(size,b),fill=ink)
    txt(36,24,"Preparing fiber links on PHerc. 332",35,True)
    txt(38,80,"255 published annotations   ·   4 proposed links   ·   20 files edited identically",21)
    draw.line((38,126,1100,126),fill="#bac9c6",width=2)
    txt(38,143,"One of the four proposed links",23,True)
    txt(38,184,"X–Z projection, up to 320 vertices on each side",15)
    all_points=sum(traces.values(),[])
    xx,zz=zip(*all_points)
    scale=min(418/(max(xx)-min(xx)),270/(max(zz)-min(zz)))
    def xy(p):
        return (265+(p[0]-(max(xx)+min(xx))/2)*scale,
                355-(p[1]-(max(zz)+min(zz))/2)*scale)
    for kind,coords in traces.items():
        draw.line([xy(p) for p in coords],fill=colors[kind],width=3)
    for kind,p in ends.items():
        x,y=xy(p)
        draw.ellipse((x-5,y-5,x+5,y+5),fill=colors[kind],outline="white",width=1)
    txt(38,518,"Horizontal trace",16,True,colors["horizontal"])
    txt(206,518,"Vertical trace",16,True,colors["vertical"])
    txt(38,550,"Dots mark the proposed endpoints in projection.",14)
    draw.line((512,144,512,570),fill="#ccd7d3",width=1)
    for top,label,metric,unit,maxval in [(145,"Full command","seconds","s",15),(352,"Peak worker memory","peak_bytes","MiB",600)]:
        txt(545,top,label,23,True)
        txt(545,top+38,"Four runs per version, median shown",15)
        for i,(mode,n) in enumerate([("stock","Upstream"),("candidate","Patched")]):
            y=top+93+i*50
            txt(546,y-15,n,17)
            div=1 if metric=="seconds" else 1048576
            val=cli["medians"][mode][metric]/div
            origin,width=654,329
            stop=origin+width*val/maxval
            draw.rectangle((origin,y-8,stop,y+7),fill=("#91a0a5" if i==0 else "#268377"))
            for k,row in enumerate(r for r in cli["runs"] if r["mode"]==mode):
                x=origin+width*row[metric]/div/maxval
                draw.ellipse((x-2,y-2+(k%2)*3,x+2,y+2+(k%2)*3), fill="#16383c")
            txt(1000,y-17,(f"{val:.2f}" if metric=="seconds" else f"{val:.0f}")+" "+unit,19,True)
    txt(546,550,"Windows CPU · Python 3.14.6 · 5 December 2026",15)
    image.save(dest)
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("annotations",type=Path);p.add_argument("results",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args();make_figure(a.annotations,a.results,a.output)
