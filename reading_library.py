"""Build a bounded offline bookshelf of separately source-bound readers."""
import argparse
from html import escape
import json
from pathlib import Path
import subprocess

from forge_workspace import document, load_source, write_workspace

MAX_DOCUMENTS = 6


def assemble(sources):
    if not 2 <= len(sources) <= MAX_DOCUMENTS:
        raise ValueError('Select two to six authorized local documents.')
    outputs = {}
    records = []
    seen = set()
    for index, source in enumerate(sources, 1):
        title = source.stem
        raw, outline, original = load_source(source, strict=True)
        if original in seen:
            raise ValueError(f'Document {index} duplicates earlier source bytes. Supply distinct sources.')
        seen.add(original)
        name = f'document-{index:02d}'
        suffix = source.suffix.lower()
        kind = 'Native-text PDF' if suffix == '.pdf' else 'Local HTML' if suffix in {'.html','.htm'} else 'UTF-8 text'
        page = document(raw, title, outline)
        page = page.replace('<main>', '<main><p><a href="index.html">Return to reading library</a></p>', 1)
        outputs[name+'.html'] = page.encode()
        if kind == 'Native-text PDF':
            outputs[name+'.pdf-reading-source.json'] = (json.dumps(outline, indent=2)+'\n').encode()
        records.append(f'<li><a href="{name}.html">{escape(title)}</a><p>{kind} · independently saved position and note checkpoints.</p></li>')
    library = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';base-uri 'none';form-action 'none'">
<title>A10 · Private reading library</title>
<style>
body{max-width:52rem;margin:auto;padding:1.5rem;font:1.1rem/1.65 system-ui;color:#14253a;background:#fff;overflow-wrap:anywhere}
li{border:1px solid #6f8198;border-radius:.45rem;padding:.75rem 1rem;margin:.65rem 0}
li p{margin:0}a{display:inline-block;padding:.2rem;color:#154681}a:focus-visible{outline:3px solid #0750a4;outline-offset:3px}
</style><main><h1>Private reading library</h1>
<p>Choose an offline reader below. Each keeps separate, exact-source reading position and notes. Back up notes before changing documents; nothing is saved automatically.</p>
<p>Reader pages contain the authorized reading text. Keep this folder private. This library does not generate narration; build an individual reader with opt-in audio when wanted.</p>
<nav aria-label="Local documents"><ol>""" + ''.join(records) + '</ol></nav></main></html>'
    return {'index.html': library.encode(), **outputs}


def main(argv):
    p=argparse.ArgumentParser(prog='a10.py library', description=__doc__)
    p.add_argument('output', type=Path, help='new private output directory')
    p.add_argument('--source', type=Path, action='append', required=True, help='repeat for each authorized local TXT, HTML or native-text PDF')
    a=p.parse_args(argv)
    try:
        if a.output.exists() or a.output.is_symlink():
            raise ValueError('Choose a new output directory; existing data is preserved.')
        write_workspace(a.output, assemble(a.source))
        print(a.output/'index.html')
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        p.exit(2, f'A10 library: {error}\n')
