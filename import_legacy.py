import json, base64, re, shutil
from pathlib import Path

def build(src):
    for i,name in enumerate(['Royal Peshwai','Royal Paithani','Mangalsutra'],1):
        d=Path('fixtures')/name
        d.mkdir(parents=True, exist_ok=True)
        if i<3:
            origin=next((src/'Patrika/templates').glob(f'{i:03}-*'))
            shutil.copyfile(origin/'artwork.png',d/'artwork.png')
            fields=json.loads((origin/'config.json').read_text())['fields']
        else:
            html=(src/'mangalsutra_editor.html').read_text()
            (d/'artwork.png').write_bytes(base64.b64decode(re.search('data:image/png;base64,([A-Za-z0-9+/=]+)',html)[1]))
            fields=json.JSONDecoder().raw_decode(html.split('const fields=')[1])[0]
            for f in fields:
                f.update(fontSize=f['size'],maxWidth=f['width'],fill=f['color'],fontWeight=f['weight'],anchor='middle',minFontSize=10)
        (d/'fields.json').write_text(json.dumps(fields,ensure_ascii=False,indent=2))

if __name__=='__main__':
    build(Path.home()/'Downloads')
