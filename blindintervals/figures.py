"""Draw the two vector figures from the archived aggregate outputs."""
from pathlib import Path
from fractions import Fraction
import csv
import json

from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor
import reportlab

INK="#152A3D"
SUB="#42566B"
BLUE="#075B9B"
RED="#9E4217"
TEAL="#046D64"
GOLD="#B97614"
PALE="#D6EBF3"
GRID="#CDD7DC"

for alias,file in (("regular","Vera.ttf"),("strong","VeraBd.ttf")):
    pdfmetrics.registerFont(TTFont(alias,str(Path(reportlab.__file__).parent/"fonts"/file)))


def text(c,x,y,s,size=8,fg=INK,font="regular",align="left"):
    c.setFillColor(HexColor(fg))
    c.setFont(font,size)
    {"left":c.drawString,"right":c.drawRightString,"center":c.drawCentredString}[align](x,y,str(s))


def line(c,x1,y1,x2,y2,color=GRID,weight=.5,dash=()):
    c.setStrokeColor(HexColor(color))
    c.setLineWidth(weight)
    c.setDash(list(dash))
    c.line(x1,y1,x2,y2)
    c.setDash([])


def curve(c,xy,color,weight=1.5,fill=None,dash=()):
    path=c.beginPath()
    path.moveTo(*xy[0])
    for p in xy[1:]:
        path.lineTo(*p)
    if fill:
        path.close()
        c.setFillColor(HexColor(fill))
    c.setStrokeColor(HexColor(color))
    c.setLineWidth(weight)
    c.setDash(list(dash))
    c.setLineJoin(1)
    c.drawPath(path,stroke=1 if weight else 0,fill=1 if fill else 0)
    c.setDash([])


def new(name,h):
    c=Canvas(str(Path("paper")/name),pagesize=(456,h),invariant=True,
             pageCompression=1,initialFontName="regular")
    c.setTitle(name.split(".")[0].capitalize())
    c.setAuthor("")
    c.setCreator("")
    return c


def envelopes():
    data=json.loads(Path("results/histories.json").read_text())
    pts=json.loads(Path("examples.json").read_text())["slope_only"]["points"]
    c=new("envelopes.pdf",176)
    x=lambda t: 22+20.8*float(Fraction(t))
    y=lambda q: 28+14.5*float(Fraction(q))
    text(c,0,162,"Rate (kg/h)",9,INK,"strong")
    for q in range(0,9,2):
        line(c,x(0),y(q),x(12),y(q))
        text(c,x(0)-6,y(q)-3,q,align="right",fg=SUB)
    for t in range(0,13,2):
        text(c,x(t),15,t,8,SUB,align="center")
    text(c,145,2,"Time (h)",8,SUB,align="center")
    case=data["slope_only"]
    def poly(k):
        return [(x(t),y(v)) for t,v in case[k]["knots"]]
    curve(c,poly("lower")+poly("upper")[::-1],PALE,0,PALE)
    for label,color in (("upper",BLUE),("lower",TEAL)):
        curve(c,poly(label),color,1.55)
    line(c,x(0),y(6),x(12),y(6),RED,1,(3,2))
    for t,v,_ in pts:
        c.setFillColor(HexColor(INK))
        c.setStrokeColor(HexColor("#FFFFFF"))
        c.setLineWidth(.8)
        c.circle(x(t),y(v),3.2,fill=1,stroke=1)
    for i,(label,color) in enumerate([("Upper",BLUE),("Lower",TEAL),("Peak",RED)]):
        line(c,95+59*i,165,108+59*i,165,color,1.5,(3,2) if i==2 else ())
        text(c,112+59*i,162,label,7.8,SUB)
    text(c,296,162,"Compatible mass (kg)",9,INK,"strong")
    for pos,label in [(296,"Restriction"),(399,"Min"),(454,"Max")]:
        text(c,pos,137,label,8, SUB,"strong","left" if pos==296 else "right")
    line(c,296,131,454,131,INK,.8)
    for i,(k,label) in enumerate([("snapshots","None"),("peak_only","Peak"),
                           ("slope_only","Slope"),("slope_and_peak","Both")]):
        z=data[k]
        y0=113-21*i
        text(c,296,y0,label,8.5,INK,"strong" if i==2 else "regular")
        for col,side in [(399,"lower"),(454,"upper")]:
            a=z[side]
            value="No limit" if a is None else f"{float(Fraction(a['kg'])):g}"
            text(c,col,y0,value,8.3,INK,align="right")
        line(c,296,y0-7,454,y0-7,GRID,.45)
    text(c,296,22,"Peak 6 kg/h",8,SUB)
    text(c,296,9,"Slope 2 kg/h²",8,SUB)
    c.showPage()
    c.save()


def read(name):
    with (Path("results")/name).open(newline="") as f:
        return list(csv.DictReader(f))


def frontier():
    data=read("frontier.csv")
    split=read("widths.csv")
    c=new("design.pdf",196)
    text(c,0,182,"A   Expected worst width (kg)",9,INK,"strong")
    text(c,242,182,"B   Width at 12 attempts (kg)",9,INK,"strong")
    x=lambda k: 32+(k-4)*8.85
    y=lambda cost: 34+cost*.060
    for tick in (0,500,1000,1500,2000):
        line(c,x(4),y(tick),x(24),y(tick))
        text(c,27,y(tick)-2.5,tick,7.3,SUB,align="right")
    for k in range(4,25,4):
        text(c,x(k),21,k,7.5,SUB,align="center")
    text(c,120,5,"Attempts",8,SUB,align="center")
    for i,(key,label,color,dash) in enumerate([
       ("random","Random",SUB,(1.8,2)),("uniform","Uniform",RED,(5,2)),
       ("adaptive","Adaptive",BLUE,())]):
        series=[(x(int(z["attempts"])),y(float(z["expected_worst_width"]))) for z in data
                if z["strategy"]==key and float(z["probability"])==.7
                and float(z["error_radius"])==0 and int(z["attempts"])>=4]
        curve(c,series,color,1.6,dash=dash)
        line(c,7+i*70,166,20+i*70,166,color,1.5,dash)
        text(c,23+i*70,163,label,7.4,SUB)
    x2=lambda z: 246+z*192/2400
    for j,(id_,txt,color) in enumerate([("sampling","Gaps",BLUE),("retrieval","Loss",GOLD),
                                         ("detector","Reports",TEAL)]):
        c.setFillColor(HexColor(color))
        c.rect(246+60*j,163,10,6,stroke=0,fill=1)
        text(c,260+60*j,162,txt,7.4,SUB)
    for j,(key,label) in enumerate([("perfect","Exact"),("outages","Independent loss"),
                  ("clustered","Clustered loss"),("dependent","Clustered loss + noisy reports")]):
        row,=[r for r in split if r["dataset"]=="simulation" and r["strategy"]=="adaptive"
              and r["channel"]==key and r["attempts"]=="12"]
        base=128-30*j
        text(c,246,base+13,label,7.5,INK)
        pos=0.
        for field,color in [("sampling",BLUE),("retrieval",GOLD),("detector",TEAL)]:
            val=max(float(row[field]),0.)
            c.setFillColor(HexColor(color))
            c.rect(x2(pos),base,x2(val)-x2(0),9,stroke=0,fill=1)
            pos+=val
        text(c,x2(pos)+3,base+1,f"{pos:.0f}",7.2,SUB)
    line(c,246,32,x2(2400),32)
    for tick in [0,600,1200,1800,2400]:
        text(c,x2(tick),20,tick,7.3,SUB,align="center")
    text(c,342,5,"Mean on compatible reports",8,SUB,align="center")
    c.showPage()
    c.save()


if __name__=="__main__":
    envelopes()
    frontier()
