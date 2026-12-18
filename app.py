import subprocess
from detection import detect
import io, re, shutil, uuid, threading, zipfile, base64, json, os, hashlib
from pathlib import Path
import cv2, numpy as np
from PIL import Image,ImageOps
from flask import Flask, request, send_file, abort
from dotenv import load_dotenv
from provider import call, save, data, rates

load_dotenv()
app=Flask(__name__,static_folder=None)
app.config.update(MAX_CONTENT_LENGTH=32*1024**2,TRUSTED_HOSTS=['localhost','127.0.0.1'])
jobs=Path('jobs')
jobs.mkdir(exist_ok=True)
lock=threading.Lock()
def check(ok,msg='Invalid input'):
    if not ok: raise ValueError(msg)

def read(p): return json.loads(p.read_text())
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()

def normalize(raw,p):
    with Image.open(io.BytesIO(raw),formats=['JPEG','PNG','WEBP']) as im:
        check(im.width*im.height<=10000000 and max(im.size)<=5000,'Image too large')
        im=ImageOps.exif_transpose(im).convert('RGBA')
        bg=Image.new('RGB',im.size,'white')
        bg.paste(im,mask=im.getchannel('A'))
        bg.save(p,format='PNG')
        return bg.size

def clean(d,regions):
    a=cv2.imread(str(d/'master.png'))
    h,w=a.shape[:2]
    mask=np.zeros((h,w),np.uint8)
    fields=[]
    check(0<len(regions)<=60,'Select 1–60 fields')
    for r in regions:
        x,y,b,t,s=[int(r[k]) for k in ('x','y','width','height','size')]
        check(0<=x<x+b<=w and 0<=y<y+t<=h and 6<=s<=t,'Check field coordinates and size')
        check(not mask[y:y+t,x:x+b].any(),'Overlapping masks')
        check(re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,40}',r['id']) and all(f['id']!=r['id'] for f in fields),'Use unique field IDs')
        check(re.fullmatch('#[A-Fa-f0-9]{6}',r['fill']) and isinstance(r['value'],str) and r['value'].strip(),'Check color and sample')
        mask[y:y+t,x:x+b]=255
        fields.append(dict(id=r['id'],label=str(r.get('label',r['id']))[:80],value=r['value'],box=dict(x=x,y=y,width=b,height=t),
            x=x+b/2,y=y+(t+s*.6)/2,fontSize=s,minFontSize=max(6,s//2),maxWidth=b,fill=r['fill'],fontWeight= r.get('weight',400) if r.get('weight') in [400,700] else 400,anchor='middle',required=True))
    plate=cv2.inpaint(a,mask,4,cv2.INPAINT_TELEA)
    plate[mask==0]=a[mask==0]
    check(cv2.imwrite(str(d/'artwork.png'),plate) and cv2.imwrite(str(d/'mask.png'),mask))
    check(np.array_equal(cv2.imread(str(d/'artwork.png'))[mask==0],a[mask==0]))
    return fields

def compile_card(d,fields):
    with Image.open(d/'artwork.png') as im: w,h=im.size
    sample={f['id']:f.pop('value') for f in fields}
    for f in fields:
        f.update(baselineY=f['y'],fontFamily='Noto Serif Devanagari',maxLines=1,overflow='reject')
        f.setdefault('box',dict(x=f['x']-f['maxWidth']/2,y=f['y']-f['fontSize'],width=f['maxWidth'],height=f['fontSize']*1.4))
    save(d/'config.json',dict(schemaVersion=2,templateId=d.name,version=1,locale='mr-IN',canvas=dict(width=w,height=h),
         artwork=dict(assetId='artwork.png',sha256=sha(d/'artwork.png')),fields=fields,imageSlots=[]))
    save(d/'sample.json',dict(fields=sample,imageSelections={}))

FONT_OPTIONS={'','ITF Devanagari','Devanagari MT','Kohinoor Devanagari','Devanagari Sangam MN','Noto Serif Devanagari','Noto Sans Devanagari'}
FALLBACK='Noto Serif Devanagari, Kohinoor Devanagari, serif'

POSITION_KEYS=('x','y','baselineY','anchor','box','maxWidth','fontSize','minFontSize')

def apply_positions(cfg,positions):
    if not positions:return
    fields={f['id']:f for f in cfg['fields']}
    check(set(positions)==set(fields) and set(positions.values())==set(fields),'Invalid field positions')
    geometry={k:{key:f[key] for key in POSITION_KEYS} for k,f in fields.items()}
    for key,slot in positions.items():
        fields[key].update(geometry[slot])

def attach_lettering(d,cfg):
    master_path=d/'master.png'
    if not master_path.exists():return
    with Image.open(master_path) as master:
        for f in cfg['fields']:
            if f.get('lettering'):continue
            box=f['box']
            x,y,w,h=(box[k] for k in ('x','y','width','height'))
            buf=io.BytesIO()
            master.crop((x,y,x+w,y+h)).save(buf,format='PNG')
            f['lettering']=dict(box=box.copy(),src='data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode())
            f['useOriginal']=True

def apply_styles(cfg,styles):
    for f in cfg['fields']:
        if f['id'] not in styles: continue
        style=styles[f['id']]
        if f.get('lettering'):f['useOriginal']=style.get('original',True) is True
        preferred=style.get('size')
        if preferred is not None:
            check(type(preferred) is int and 6<=preferred<=cfg['canvas']['height'],'Invalid font size')
            f['preferredSize']=preferred
        family=style['family']
        check(family in FONT_OPTIONS and style['weight'] in (400,500,600,700,800),'Invalid font selection')
        f.update(selectedFont=family,fontFamily=family or 'Noto Serif Devanagari',fontWeight=style['weight'])

def write_svg(d,cfg,layout):
    from xml.etree import ElementTree as ET
    w,h=cfg['canvas']['width'],cfg['canvas']['height']
    root=ET.Element('svg',xmlns='http://www.w3.org/2000/svg',width=str(w),height=str(h),viewBox=f'0 0 {w} {h}')
    ET.SubElement(root,'image',href=data(d/'artwork.png'),width=str(w),height=str(h))
    sample=read(d/'sample.json')['fields']
    for f in cfg['fields']:
        size,y=layout[f['id']]
        check(min(f['minFontSize'],f.get('preferredSize',f['fontSize']))<=size<=f.get('preferredSize',f['fontSize']) and 0<=y<=h)
        family=f.get('selectedFont','')
        attrs={'font-family':(family+', ' if family else '')+FALLBACK,
               'font-weight':str(f['fontWeight']),'font-size':str(size),'text-anchor':f.get('anchor','middle')}
        if f.get('useOriginal') and f['box']==f['lettering']['box']:
            ET.SubElement(root,'image',href=f['lettering']['src'],id='art-'+f['id'],
                          **{k:str(v) for k,v in f['box'].items()})
            attrs['display']='none'
        ET.SubElement(root,'text',attrs,id='field-'+f['id'],x=str(f['x']),y=str(y),fill=f['fill']).text=sample[f['id']]
    ET.ElementTree(root).write(d/'invitation.svg',encoding='utf-8')

def snapshot(d):
    j=read(d/'manifest.json')
    j.update(costs=read(d/'costs.json'),id=d.name)
    if j['mode']=='inspiration' and j['state'] in ('reference','review','map'):
        j['reference']=data(d/'reference.png')
    if (d/'master.png').exists(): j.update(master=data(d/'master.png'),revision=sha(d/'master.png'))
    if j['state'] in ['proof','approved']:
        j.update(config=read(d/'config.json'),sample=read(d/'sample.json'),art=data(d/'artwork.png'))
        if j['state']=='proof':attach_lettering(d,j['config'])
    return j

def auto_map(d,j):
    master=d/'master.png'
    check(sha(master)==j['masterHash'],'Master changed')
    try:
        j['regions']=detect(master)
        j['detection']='local'
    except (OSError, subprocess.SubprocessError, cv2.error, ValueError):
        j['detection']='unavailable'


def execute(q):
    action=q['action']
    if action=='new':
        d=jobs/uuid.uuid4().hex
        d.mkdir()
        save(d/'costs.json',dict(calls=[],models={},knownUSD=0))
        mode=q['mode']
        j=dict(mode=mode,state='proof',regions=[],rights=True)
        if mode in ['Royal Peshwai','Royal Paithani','Mangalsutra']:
            src=Path('fixtures')/mode
            shutil.copyfile(src/'artwork.png',d/'artwork.png')
            compile_card(d,read(src/'fields.json'))
        else:
            check(mode in ['licensed','inspiration'] and q.get('rights'),'Confirm permission first')
            raw=base64.b64decode(q['file'].split(',')[1],validate=True)
            (d/'original').write_bytes(raw)
            normalize(raw,d/'reference.png')
            if mode=='licensed':
                shutil.copyfile(d/'reference.png',d/'master.png')
                j['state']='review'
            else:
                j.update(state='reference',brief=q['brief'][:800])
        save(d/'manifest.json',j)
        return snapshot(d)
    check(re.fullmatch('[a-f0-9]{32}',q['id']))
    d=jobs/q['id']
    j=read(d/'manifest.json')
    state=j['state']
    m=d/'master.png'
    if action=='load':
        if state=='map' and not j['regions'] and 'detection' not in j:
            auto_map(d,j)
            save(d/'manifest.json',j)
        return snapshot(d)
    if action in ('generate','retryMaster','review','regions','qa'): check(q.get('consent'),'Confirm paid API use')
    if action=='generate' and state=='reference':
        if q.get('verifiedNoCharge') is True:
            ledger=read(d/'costs.json')
            for row in ledger['calls']:
                if row.get('error')=='URLError' and row['usd'] is None and not row.get('requestId') and row['stage']=='brief':
                    row.update(usd=0,reconciliation='Operator confirmed no charge',message='Previous connection failure · confirmed unbilled')
            save(d/'costs.json',ledger)
        brief=call(d,'brief',[d/'reference.png'],j['brief'])['report']
        check(normalize(call(d,'master',[d/'reference.png'],extra=j['brief']+'\n'+brief),m)==(1024,1536),'Unexpected master size')
        j.update(state='review',direction=brief)
    elif action=='retryMaster' and state in ('review','map') and j['mode']=='inspiration':
        previous=sha(m)
        check(q.get('previous')==previous,'Reload the latest version before retrying')
        extra=j['brief']+'\n'+q.get('feedback','')[:800]
        raw=call(d,'master',[d/'reference.png'],extra=extra)
        candidate=d/'candidate.tmp'
        check(normalize(raw,candidate)==(1024,1536),'Unexpected master size')
        check(sha(candidate)!=previous,'This version is already displayed. Change the feedback to request a different version.')
        archive=d/'versions'/previous
        archive.mkdir(parents=True,exist_ok=True)
        for name in ['master.png','manifest.json','costs.json']:
            shutil.copyfile(d/name,archive/name)
        candidate.replace(m)
        j=dict(mode='inspiration',state='review',rights=j['rights'],brief=j['brief'],regions=[],previous=previous)
    elif action=='review' and state=='review':
        inputs=[d/'reference.png',m] if j['mode']=='inspiration' else [m]
        j['report']=call(d,'review',inputs)['report']
    elif action=='approveMaster' and state=='review':
        j.update(state='map',masterHash=sha(m))
        auto_map(d,j)
    elif action=='regions' and state=='map':
        with Image.open(m) as im: size=im.size
        proposals=call(d,'regions',[m],str(size))['regions']
        check(proposals,'No AI proposals. Existing boxes retained.')
        j.update(regions=proposals,detection='vision')
    elif action=='clean' and state=='map':
        check(sha(m)==j['masterHash'])
        compile_card(d,clean(d,q['regions']))
        j.update(state='proof',regions=q['regions'],maskHash=sha(d/'mask.png'))
    elif action=='remap' and state=='proof' and m.exists():
        j.update(state='map',qa=None)
    elif action in ['approve','qa'] and state=='proof':
        cfg=read(d/'config.json')
        check(sha(d/'artwork.png')==cfg['artwork']['sha256'])
        png=base64.b64decode(q['preview'].split(',')[1])
        check(normalize(png,d/'preview.png')==tuple(cfg['canvas'][k] for k in ['width','height']))
        if action=='qa':
            j['qa']=call(d,'qa',([m] if m.exists() else [])+[d/'artwork.png',d/'preview.png'])['report']
        else:
            attach_lettering(d,cfg)
            apply_positions(cfg,q.get('positions',{}))
            apply_styles(cfg,q.get('styles',{}))
            cfg['fitBoxes']=bool(j['regions'])
            write_svg(d,cfg,q['layout'])
            save(d/'config.json',cfg)
            j.update(state='approved',hashes={p.name:sha(p) for p in d.glob('*.png')})
            save(d/'qa.json',dict(operatorApproved=True,vision=j.get('qa'),outsideMaskVerified=True if m.exists() else None,browser=q['browser']))
    else: raise ValueError('Reload job to check current stage')
    save(d/'manifest.json',j)
    return snapshot(d)

@app.get('/')
def index(): return send_file('studio.html')

@app.get('/list')
def listing():
    return dict(jobs=[dict(id=p.parent.name,**{k:read(p)[k] for k in ('mode','state')}) for p in sorted(jobs.glob('*/manifest.json'),key=lambda p:-p.stat().st_mtime)],
                rates=rates,vision=os.getenv('VISION_MODEL','gpt-6.2-sol'),image=os.getenv('IMAGE_MODEL','gpt-image-2.6-sunburst'),limit=os.getenv('JOB_LIMIT_USD','0'))

@app.post('/job')
def job():
    if request.headers.get('Origin')!=request.host_url.rstrip('/'): abort(403)
    with lock:
        try: return execute(request.json)
        except ValueError as e: return dict(error=str(e)[:160]),400
        except (KeyError,IndexError,TypeError,OSError,cv2.error): return dict(error='Check image, fields or job ID'),400

@app.get('/package/<uuid:key>')
def package(key):
    d=jobs/key.hex
    j=snapshot(d)
    if j['state']!='approved': abort(403)
    payload=json.dumps({k:j[k] for k in ('config','sample','art')}).replace('<','\\u003c')
    editor=Path('studio.html').read_text().replace('/*embedded*/null',payload)
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
        for p in d.iterdir():
            if p.suffix in ['.png','.json','.svg'] and p.name!='reference.png': z.write(p,p.name)
        z.writestr('editor.html',editor)
        z.writestr('README.md','Open editor.html in Chrome with a Devanagari font installed. Use SVG or PNG to rebuild the invitation. Keep this operator archive private.')
    buf.seek(0)
    return send_file(buf,download_name='invitation.zip',as_attachment=True)

if __name__=='__main__': app.run(port=18765,host=os.getenv('BIND','127.0.0.1'))
