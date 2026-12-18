"""Offline Marathi line proposals in native master coordinates."""
import csv, io, re, subprocess
import cv2
import numpy as np


def recognize(image, mode):
    result = subprocess.run(
        ['tesseract', 'stdin', 'stdout', '--tessdata-dir', 'tessdata',
         '-l', 'mar', '--psm', str(mode), '-c', 'tessedit_create_tsv=1'],
        input=cv2.imencode('.png', image)[1].tobytes(), capture_output=True,
        timeout=12, check=True)
    return csv.DictReader(io.StringIO(result.stdout.decode()), delimiter='\t', quoting=csv.QUOTE_NONE)


def intersects(a,b):
    x,y,w,h=a
    u,v,s,t=b
    return x<u+s and u<x+w and y<v+t and v<y+h


def detect(path):
    image=cv2.imread(str(path))
    gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
    H,W=gray.shape
    groups={}
    for row in recognize(image,11):
        if row['level']!='5' or not row['text'].strip():continue
        key=tuple(row[k] for k in ('block_num','par_num','line_num'))
        groups.setdefault(key,[]).append(row)
    candidates=[]
    def add(words):
        x=min(i[0] for i in words)
        y=min(i[1] for i in words)
        w=max(i[0]+i[2] for i in words)-x
        h=max(i[1]+i[3] for i in words)-y
        text=' '.join(i[4] for i in words)
        if text.strip() in ('चि.', 'चि', 'श्री', 'सौ.'):
            candidates.append(((x,y,w,h),text))
            return
        letters=len(re.findall('[अ-ह०-९A-Za-z0-9]',text))
        if letters<2 or w<1.1*h or w>45*h or h>H*.24:return
        if max(i[5] for i in words)<40 or len(text)<3:return
        candidates.append(((x,y,w,h),text))
    for rows in groups.values():
        words=[]
        for r in sorted(rows,key=lambda r:int(r['left'])):
            x,y,w,h=(int(r[k]) for k in ('left','top','width','height'))
            if words and (x-words[-1][0]-words[-1][2]>1.8*h or r['text']=='आणि' or words[-1][4]=='आणि'):
                add(words)
                words=[]
            words.append((x,y,w,h,r['text'],float(r['conf'])))
        if words:add(words)

    # Recover large joined Devanagari words and reversed lettering missed by sparse OCR.
    for mask,reverse in [(gray<155,False),(gray>170,True)]:
        components=[]
        for x,y,w,h,_ in cv2.connectedComponentsWithStats(mask.astype('uint8'))[2][1:]:
            x,y,w,h=map(int,(x,y,w,h))
            if W*.06<w<W*.6 and H*.022<h<H*.09 and 1.65*h<w<6*h:
                components.append((x,y,w,h))
        for _ in range(12):
            if not components:break
            x,y,w,h=components.pop(0)
            for u,v,s,t in components.copy():
                if abs(v-y)<h*.25 and 0<=u-x-w<h:
                    components.remove((u,v,s,t))
                    w=u+s-x
                    h=max(y+h,v+t)-min(y,v)
                    y=min(y,v)
            box=(x,y,w,h)
            if any(intersects(box,b) for b,_ in candidates):continue
            crop=gray[max(0,y-3):y+h+3,max(0,x-3):x+w+3]
            crop=cv2.copyMakeBorder(255-crop if reverse else crop,12,12,12,12,cv2.BORDER_CONSTANT,value=255)
            words=[r for r in recognize(crop,7) if r['level']=='5']
            text=' '.join(r['text'] for r in words)
            if '>' not in text and len(text)>=4 and w>2*h and w<10*h and max((float(r["conf"]) for r in words),default=0)>25 and re.search('[अ-ह]',text):
                candidates.append((box,text))

    fields=[]
    for (x,y,w,h),text in sorted(candidates,key=lambda item:item[0][1]):
        for pad in (3,2,1,0):
            a,b=max(0,x-pad),max(0,y-pad)
            c,e=min(W,x+w+pad)-a,min(H,y+h+pad)-b
            if not any(intersects((a,b,c,e),tuple(f[k] for k in ('x','y','width','height'))) for f in fields):
                break
        else:continue
        patch=gray[y:y+h,x:x+w]
        dark=np.median(patch)>145
        ink=patch<=np.percentile(patch,15) if dark else patch>=np.percentile(patch,85)
        rgb=np.median(image[y:y+h,x:x+w][ink],axis=0).astype(int)[::-1]
        fields.append(dict(id=f'line{len(fields)+1}',value=text,x=a,y=b,width=c,height=e,
                           size=max(6,int(e*.74)),fill='#%02x%02x%02x'%tuple(rgb),weight=700 if h>H*.03 else 400))
    return fields[:60]
