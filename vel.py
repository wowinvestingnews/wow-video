import json as _j, sys as _s
_d=_j.load(open('lijst.json'))
if '_quiz' in _d or '_haal' in _d:
    import quizfoto; quizfoto.draai(_d); _s.exit(0)
import io, json, time, urllib.request
from PIL import Image, ImageDraw, ImageFont
UA={'User-Agent':'WoWInvesting/1.0 (https://wow-investing.com; wow.investing.news@gmail.com)'}
try: F=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',20)
except Exception: F=None
K,B,H=1,1210,690
for naam,o in json.load(open('lijst.json')).items():
    rij=-(-len(o)//K); vel=Image.new('RGB',(K*B,rij*H),'white'); dr=ImageDraw.Draw(vel)
    for i,(nr,u) in enumerate(o):
        px,py=(i%K)*B+3,(i//K)*H+3
        try:
            im=Image.open(io.BytesIO(urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=40).read())).convert('RGB'); im.thumbnail((B-6,H-6)); vel.paste(im,(px,py)); time.sleep(.15)
        except Exception as e: print(nr,u,e); dr.text((px,py+60),str(e)[:30],fill='red')
        dr.rectangle((px,py,px+52,py+24),fill='yellow'); dr.text((px+4,py+1),str(nr),fill='black',font=F)
    vel.save(naam+'.jpg',quality=84); print(naam,len(o))
