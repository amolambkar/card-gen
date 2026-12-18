"""Read-only spend report and offline cost calculator."""
import argparse,json
from pathlib import Path
from provider import cost,rates

def report():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model',choices=list(rates))
    for key in ('input','output','cached','write','image'):
        p.add_argument('--'+key,type=int,default=0,help='token count')
    args=p.parse_args()
    if args.model:
        if min(v for k,v in vars(args).items() if k!='model')<0:
            p.error('Counts must be nonnegative')
        value=cost(args.model,dict(input_tokens=args.input,output_tokens=args.output,
            input_tokens_details=dict(cached_tokens=args.cached,cache_write_tokens=args.write,image_tokens=args.image)))
        if value is None:p.error('Cannot price this combination')
        print(f'{args.model} estimated USD {value:.9f}')
        return
    combined={}
    missing=0
    for path in sorted(Path('jobs').glob('*/costs.json')):
        ledger=json.loads(path.read_text())
        print(path.parent.name)
        for c in ledger['calls']:
            usd=c['usd']
            missing+=usd is None
            print(' ',c['stage'],c['model'],'unknown' if usd is None else f'${usd:.9f}')
        print(f"  Known USD {ledger['knownUSD']:.9f}")
        for m,amount in ledger['models'].items():combined[m]=combined.get(m,0)+amount
    for model in rates.keys()|combined.keys():print(f'{model:30} ${combined.get(model,0):.9f}')
    print(f'Known total USD {sum(combined.values()):.9f} · {missing} unknown calls')

if __name__=='__main__':report()
