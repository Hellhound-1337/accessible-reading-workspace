"""Build one offline A10 HTML reading workspace from a UTF-8 source file."""
import argparse,hashlib,json,re,sys
from pathlib import Path
HOME=Path(__file__).resolve().parent
LIMIT=262144

def build(raw,title, *, outline=None):
    if len(raw)>LIMIT:raise ValueError('source exceeds 256 KiB')
    title=title or 'Local reading source'
    if len(title)>200 or any(ord(c)<32 for c in title):raise ValueError('invalid title')
    source={'title':title,'text':raw.decode('utf-8'),'sha256':hashlib.sha256(raw).hexdigest()}
    if outline is not None:source['outline']=outline
    data=json.dumps(source,ensure_ascii=True).replace('<',r'\u003c').replace('>',r'\u003e').replace('&',r'\u0026')
    js='\n;\n'.join((HOME/n).read_text(encoding='utf-8') for n in ('core.js','app.js'))
    return re.sub(r'@@(SOURCE|SCRIPT)@@',lambda m:{'SOURCE':data,'SCRIPT':js}[m[1]],
                  (HOME/'template.html').read_text(encoding='utf-8'))
def main():
    if sys.argv[1:2]==['library']:
        from reading_library import main as library_main
        return library_main(sys.argv[2:])
    if sys.argv[1:2]==['workspace']:
        from forge_workspace import main as workspace_main
        return workspace_main(sys.argv[2:])
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--title',default='Local reading source')
    a=p.parse_args()
    try:
        if a.source.stat().st_size>LIMIT:raise ValueError('source exceeds 256 KiB')
        with a.source.open('rb') as f: out=build(f.read(LIMIT+1),a.title)
        with a.output.open('x',encoding='utf-8',newline='\n') as f:f.write(out)
    except (OSError,ValueError) as e:p.exit(2,f'Input error: {e}\n')
if __name__=='__main__':main()
