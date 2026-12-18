import ssl, socket, urllib.error
import base64, json, os, time, urllib.request, hashlib
from pathlib import Path

rates=json.loads(Path('rates.json').read_text())
def cost(model,u):
    if not u or model not in rates: return None
    r=rates[model]
    d=u.get('input_tokens_details') or {}
    c=d.get('cached_tokens',0)
    w=d.get('cache_write_tokens',0) or d.get('cache_creation_tokens',0)
    i=d.get('image_tokens',0) if 'image' in r else 0
    n=u.get('input_tokens')
    o=u.get('output_tokens')
    if n is None or o is None or (i and c) or n<i+c+w or n>128000: return None
    return round(((n-i-c-w)*r['input']+i*r.get('image',0)+c*r['cached']+w*r.get('write',0)+o*r['output'])/1e6,9)

def save(path,obj):
    temp=path.with_suffix('.tmp')
    temp.write_text(json.dumps(obj,ensure_ascii=False,indent=2))
    temp.replace(path)

def data(path):
    return 'data:image/png;base64,'+base64.b64encode(path.read_bytes()).decode()

def schema(props):
    return dict(type='object',properties=props,required=list(props),additionalProperties=False)

region=schema({k:dict(type='integer' if k in ['x','y','width','height','size'] else 'string')
               for k in 'id value x y width height size fill'.split()})

def send(endpoint,body):
    req=urllib.request.Request('https://api.openai.com/v1/'+endpoint,json.dumps(body).encode(),
        {'Authorization':'Bearer '+os.environ['OPENAI_API_KEY'],'Content-Type':'application/json'})
    context=ssl.create_default_context()
    if not context.get_ca_certs() and Path('/etc/ssl/cert.pem').is_file():
        context.load_verify_locations(cafile='/etc/ssl/cert.pem')
    with urllib.request.urlopen(req,timeout=300,context=context) as response:
        return json.load(response),response.headers.get('x-request-id')

def call(folder,stage,images=(),extra=''):
    path=folder/'costs.json'
    ledger=json.loads(path.read_text())
    image=stage=='master'
    model=os.getenv('IMAGE_MODEL','gpt-image-2.6-sunburst') if image else os.getenv('VISION_MODEL','gpt-6.2-sol')
    if model not in rates or image != ('image' in rates[model]): raise ValueError('Check configured model and rates')
    prompt=Path(f'prompts/v1/{stage}.txt').read_text()+extra
    key=hashlib.sha256((prompt+model).encode()+b''.join(hashlib.sha256(p.read_bytes()).digest() for p in images)).hexdigest()
    cache=folder/key
    if cache.exists(): return cache.read_bytes() if image else json.loads(cache.read_text())
    if not os.getenv('OPENAI_API_KEY') or not float(os.getenv('JOB_LIMIT_USD','0'))>ledger['knownUSD']:
        raise ValueError('Set API key and positive job threshold in .env or check spend')
    if any(c['usd'] is None for c in ledger['calls']): raise ValueError('Reconcile unknown usage first')
    if sum(c['stage']==stage for c in ledger['calls'])>=3: raise ValueError('Attempt limit')
    if image:
        if not images: raise ValueError('Master generation requires a reference')
        body=dict(model=model,images=[dict(image_url=data(p)) for p in images],prompt=prompt,size='1024x1536',quality='high',output_format='png',n=1)
    else:
        spec=schema({'regions':dict(type='array',items=region)}) if stage=='regions' else schema({'report':dict(type='string')})
        content=[dict(type='input_text',text=prompt)]+[dict(type='input_image',image_url=data(p)) for p in images]
        body=dict(model=model,input=[dict(role='user',content=content)],store=False,max_output_tokens=6000,
                  text=dict(format=dict(type='json_schema',name=stage,strict=True,schema=spec)))
    entry=dict(stage=stage,model=model,rates=rates[model],prompt=prompt,key=key,usd=None,time=time.time(),
               settings={k:v for k,v in body.items() if k not in ('input','prompt','text','images')})
    ledger['calls'].append(entry)
    save(path,ledger)
    try:
        result,rid=send('images/edits' if image else 'responses',body)
        usage=result.get('usage')
        entry.update(requestId=rid,responseId=result.get('id'),returned=result.get('model'),usage=usage,usd=cost(model,usage))
        if entry['usd'] is not None:
            totals=ledger['models']
            totals[model]=round(totals.get(model,0)+entry['usd'],9)
            ledger['knownUSD']=round(sum(totals.values()),9)
        entry['seconds']=round(time.time()-entry['time'],2)
        save(path,ledger)
        print(stage,model,'USD',entry['usd'],'job subtotal',ledger['knownUSD'],flush=True)
        if image:
            raw=base64.b64decode(result['data'][0]['b64_json'])
            cache.write_bytes(raw)
            return raw
        obj=json.loads(next(t['text'] for m in result['output'] for t in m.get('content',[]) if t['type']=='output_text'))
        save(cache,obj)
        return obj
    except Exception as e:
        entry['error']=type(e).__name__
        reason=getattr(e,'reason',None)
        message='Provider failed. Check usage before retrying.'
        if isinstance(reason,(ssl.SSLCertVerificationError,socket.gaierror,ConnectionRefusedError)):
            message='Connection failed before sending. Check certificates and network, then retry.'
            entry.update(usd=0,error=type(reason).__name__)
        elif isinstance(e,urllib.error.HTTPError):
            entry.update(httpStatus=e.code,requestId=e.headers.get('x-request-id'))
            message=f'OpenAI HTTP {e.code}. Check API access, quota and model settings.'
            if e.code in (400,401,403,404,422,429):
                entry['usd']=0
        entry['message']=message
        save(path,ledger)
        raise ValueError(message) from None
