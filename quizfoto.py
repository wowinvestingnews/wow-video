import io,json,re,time,html,os,functools,urllib.request,urllib.parse
print=functools.partial(print,flush=True)
START=time.time()
TIJD=lambda:time.time()-START
from PIL import Image,ImageDraw,ImageFont
UA={'User-Agent':'WoWInvesting/1.0 (https://wow-investing.com; wow.investing.news@gmail.com)'}
API='https://commons.wikimedia.org/w/api.php?'
def haal(u,n=2):
    for k in range(n):
        try: return urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=20).read()
        except Exception as e:
            print('opnieuw',k,str(e)[:80],u[:120]); time.sleep(3+4*k)
    return None
def kaal(t): return re.sub(r'\s+',' ',html.unescape(re.sub('<[^>]+>','',t or ''))).strip()
def info(p):
    i=p['imageinfo'][0]; m=i.get('extmetadata',{}); g=lambda k:kaal(m.get(k,{}).get('value'))
    return dict(titel=p['title'],w=i['width'],h=i['height'],mime=i['mime'],klein=i.get('thumburl'),pagina=i['descriptionurl'],lic=g('LicenseShortName'),maker=g('Artist')[:90],keur=g('Assessments'),tekst=g('ImageDescription')[:160])
def vraag(**q):
    # Commons antwoordt soms met een foutmelding (te druk): dan rustig wachten en opnieuw vragen
    for k in range(3):
        r=haal(API+urllib.parse.urlencode(dict(action='query',format='json',prop='imageinfo',iiprop='url|size|mime|extmetadata',iiextmetadatafilter='LicenseShortName|Artist|ImageDescription|Assessments',**q)))
        d=json.loads(r) if r else {}
        if d.get('query'): return list(d['query'].get('pages',{}).values())
        e=d.get('error') or d.get('warnings'); print('leeg antwoord',k,json.dumps(e)[:160] if e else 'geen resultaten',q.get('gsrsearch') or q.get('titles'))
        if not d.get('error') and r: return []
        time.sleep(4+4*k)
    return []
def draai(d):
    try: F=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',22)
    except Exception: F=None
    try: meta=json.load(open('quiz_meta.json'))
    except Exception: meta={}
    os.makedirs('quizfoto',exist_ok=True)
    for onderwerp,titel in d.get('_haal',{}).items():
        for p in vraag(titles=titel,iiurlwidth=1920):
            x=info(p); b=haal(x['klein'])
            if b:
                im=Image.open(io.BytesIO(b)).convert('RGB'); im.thumbnail((1920,1920)); im.save('quizfoto/'+onderwerp+'.jpg',quality=86); meta.setdefault('_gekozen',{})[onderwerp]=x; print(onderwerp,im.size)
        time.sleep(1)
    for onderwerp,zoek in d.get('_quiz',{}).items():
        c={}
        for z in zoek:
            if TIJD()>330: print('tijd op'); break
            for p in (vraag(generator='categorymembers',gcmtitle=z,gcmtype='file',gcmlimit=50,iiurlwidth=500) if z.startswith('Category:') else vraag(generator='search',gsrsearch=z+' filetype:bitmap',gsrnamespace=6,gsrlimit=30,iiurlwidth=500)):
                if 'imageinfo' not in p: continue
                x=info(p); r=x['w']/max(1,x['h'])
                if x['mime']!='image/jpeg' or x['w']<1700 or not 1.25<=r<=2.6 or not re.match(r'(CC0|Public domain|CC BY)',x['lic'],re.I): continue
                x['rang']=p.get('index',99)-(25 if 'featured' in x['keur'] else 12 if 'quality' in x['keur'] else 0); c.setdefault(x['titel'],x)
            time.sleep(1.5)
        o=sorted(c.values(),key=lambda x:x['rang'])[:16]; meta[onderwerp]=o
        rij=-(-len(o)//4); vel=Image.new('RGB',(4*486,max(1,rij)*330),'white'); dr=ImageDraw.Draw(vel)
        for i,x in enumerate(o):
            px,py=(i%4)*486+3,(i//4)*330+3; b=haal(x['klein'],3)
            if b:
                im=Image.open(io.BytesIO(b)).convert('RGB'); im.thumbnail((480,324)); vel.paste(im,(px,py))
            dr.rectangle((px,py,px+44,py+28),fill='yellow'); dr.text((px+6,py+1),str(i),fill='black',font=F); time.sleep(.3)
        vel.save('quiz_'+onderwerp+'.jpg',quality=80); print(onderwerp,len(o))
    json.dump(meta,open('quiz_meta.json','w'),ensure_ascii=False,indent=0)
