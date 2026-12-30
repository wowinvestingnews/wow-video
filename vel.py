import io, json, urllib.request
from PIL import Image, ImageDraw
UA={'User-Agent':'WoWInvesting/1.0 (https://wow-investing.com)'}
for naam,o in json.load(open('lijst.json')).items():
    us,kol,bw,bh=o['urls'],o.get('kol',4),o.get('b',400),o.get('h',300)
    rij=-(-len(us)//kol); vel=Image.new('RGB',(kol*bw,rij*bh),'white'); dr=ImageDraw.Draw(vel)
    for i,u in enumerate(us):
        try:
            im=Image.open(io.BytesIO(urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=40).read())).convert('RGB'); m=im.size; im.thumbnail((bw-8,bh-24)); px,py=(i%kol)*bw+4,(i//kol)*bh+4; vel.paste(im,(px,py)); dr.text((px,py+bh-20),f"{i} {u.split('/')[-1][:40]} {m[0]}x{m[1]}",fill='black')
        except Exception as e: print(u,e); dr.text(((i%kol)*bw+4,(i//kol)*bh+40),str(e)[:50],fill='red')
    vel.save(naam+'.jpg',quality=90); print(naam,len(us))
