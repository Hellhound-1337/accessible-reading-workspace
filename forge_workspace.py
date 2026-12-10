"""Build an attended offline A10 reading workspace with optional Mac system speech."""
import argparse
from array import array
import hashlib
import io
import json
import platform
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

import a10
from html_source import html_outline
import speech_file as sf
from pdf_source import PDF_LIMIT, read_pdf


PANEL = '''
<section aria-labelledby="workspace-heading" class="workspace">
  <h2 id="workspace-heading">Find and resume</h2>
  <p>Search this document, bookmark sections, or save your position to an explicit JSON checkpoint.
  Nothing is saved automatically. Choose a location-only file or explicitly include private note text and quotes.</p>
  <div id="workspace-outline" hidden>
    <h3>Source headings</h3><ol id="workspace-headings"></ol>
  </div>
  <label for="workspace-query">Find text in this source</label>
  <div class="controls">
    <input id="workspace-query" type="search" maxlength="100">
    <button id="workspace-search" type="button">Find sections</button></div>
  <div id="matches-navigation" hidden>
    <p id="matches-range" tabindex="-1"></p>
    <div class="controls" role="group" aria-label="Search result pages">
      <button id="matches-prev" type="button">Previous 40 matches</button>
      <button id="matches-next" type="button">Next 40 matches</button>
    </div>
  </div>
  <ol id="workspace-results" aria-label="Search matches"></ol>
  <div class="controls">
    <button id="bookmark" type="button">Bookmark current section</button>
    <button id="workspace-save" type="button">Save reading position only</button>
    <button id="workspace-save-notes" type="button">Save position and private notes</button>
  </div>
  <label for="workspace-load">Load a checkpoint for this exact source</label>
  <input id="workspace-load" type="file" accept=".json,application/json">
  <ol id="bookmark-list" aria-label="Bookmarked sections"></ol>
  <p id="workspace-status" role="status" aria-live="polite"></p>
</section>'''

OLD_TERMINATOR = '''  render();
}());
</script></body></html>'''
NEW_TERMINATOR = '''  render();
  window.A10Workspace.mount({lines, source, getNotes:()=>notes, applyNotes(incoming){
    notes.splice(0,notes.length,...incoming);
    $("notes").replaceChildren();
    for(const n of notes) {
      const li=document.createElement("li");
      li.textContent="Line "+n.line+": "+n.note;
      $("notes").appendChild(li);
    }
  }, getIndex:()=>i, jump(index){
    speech.stop();
    i=A10.position(index,lines.length);
    render();
  }});
}());
</script></body></html>'''


OLD_MOVE = '  function move(offset) {if(!lines.length)return; speech.stop();i=A10.position(i+offset,lines.length);render();}'
WORKSPACE_MOVE = """  function move(offset) {
    if(!lines.length)return;
    const focused=document.activeElement;
    const button=focused===$("previous")||focused===$("next");
    speech.stop();
    i=A10.position(i+offset,lines.length);
    render();
    if(button && focused.disabled)$("reader").focus();
  }"""


DRAFT_PANEL = """<p id="note-anchor" role="status"></p>
<button id="return-to-draft" type="button" hidden>Return to draft section</button>"""

DRAFT_CONTROLLER = """  let draftIndex=null;
  function renderDraft() {
    const moved=draftIndex!==null&&i!==draftIndex;
    const context=draftIndex===null?"Drafts attach to the section where you start typing.":
      "Draft for section "+(draftIndex+1)+" · source line "+lines[draftIndex].line+
      (moved?". Return to that section before adding this note.":".");
    if($("note-anchor").textContent!==context)$("note-anchor").textContent=context;
    $("return-to-draft").hidden=!moved;
    $("add-note").disabled=!lines[i]||moved;
  }
  $("note").addEventListener("input",()=>{
    if(!$("note").value.trim())draftIndex=null;
    else if(draftIndex===null&&lines[i])draftIndex=i;
    renderDraft();
  });
  $("return-to-draft").addEventListener("click",()=>{
    if(draftIndex===null)return;
    speech.stop(); i=draftIndex; render(); $("note").focus();
  });
"""


def document(raw, title, outline=None):
    base = a10.build(raw, title, outline=outline)
    if base.count(OLD_TERMINATOR)!=1 or base.count(OLD_MOVE)!=1:
        raise ValueError('Legacy reader is missing a unique controller integration point.')
    base = base.replace(OLD_MOVE, WORKSPACE_MOVE, 1)
    workspace = (a10.HOME / 'workspace.js').read_text(encoding='utf-8')
    # Load the extension before the unchanged reader base initializes its controls.
    base = base.replace("</head>", "<script>"+workspace+"</script></head>", 1)
    base = base.replace(OLD_TERMINATOR, NEW_TERMINATOR, 1)
    base = base.replace('maxlength="4000"></textarea>', 'maxlength="4000" aria-describedby="note-anchor"></textarea>'+DRAFT_PANEL,1)
    base = base.replace('    $("add-note").disabled=!yes;', '    renderDraft();',1)
    base = base.replace('  $("add-note").addEventListener("click",()=>{', DRAFT_CONTROLLER+
                        '  $("add-note").addEventListener("click",()=>{\n'
                        '    if(draftIndex!==null&&draftIndex!==i)return;',1)
    base = base.replace('$("note").value="";message(', '$("note").value="";draftIndex=null;renderDraft();message(',1)
    base = base.replace('    const n=A10.noteAt','    if(notes.length>=24){message("Save your notes before starting a new reading session (24 notes maximum).");return;}\n    const n=A10.noteAt',1)
    base = base.replace('    const url=URL.createObjectURL(new Blob','    if(source.outline)Object.assign(payload,{source_format:source.outline.format,container_sha256:source.outline.container_sha256});\n    const url=URL.createObjectURL(new Blob',1)
    base = base.replace('<h2 id="title">', '<p><a href="#workspace-heading">Find or resume reading</a></p><h2 id="title">',1)
    if outline is not None:
        base=base.replace("Original text and source fingerprint","Extracted reading text and source fingerprints",1)
        is_pdf=outline['format']=='a10-pdfkit-v1'
        kind='PDF' if is_pdf else 'HTML'
        base=base.replace('<p>SHA-256:','<p>Original '+kind+' bytes SHA-256: <code>'+outline["container_sha256"]+'</code></p><p>Extracted UTF-8 SHA-256:',1)
        if is_pdf:
            blanks=outline['pages_without_native_text']
            warning=(' No native text on page(s) '+', '.join(str(x) for x in blanks)+'. Nothing from those pages was read.' if blanks else '')
            block=('<p id="pdf-reading-order">Native PDFKit text. Reading order, scanned content, tags, figures '
                   'and tables are not interpreted. Check the original PDF before relying on extraction.'+warning+'</p>'
                   '<p id="pdf-location" role="status"></p>')
            base=base.replace('<section id="reader"',block+'<section id="reader"',1)
            base=base.replace('    $("line").textContent=', '    if(yes){const loc=source.outline.locations[i], b=loc.line_box_points; $("pdf-location").textContent="PDF page "+loc.page+" of "+source.outline.page_count+(b?" · box "+b.map(x=>x.toFixed(2)).join(", ")+" pt":" · line geometry unavailable");}\n    $("line").textContent=',1)
            base=base.replace('    if(source.outline)Object.assign(payload,', '    if(source.outline?.locations)payload.pdf_locations=notes.map(n=>source.outline.locations[n.line-1]);\n    if(source.outline)Object.assign(payload,',1)
            base=base.replace('<h3>Source headings</h3>','<h3>Pages with native text</h3>',1)
    return base.replace("</main>", PANEL+"</main>",1)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def selected_mac(raw, first, last):
    rows = [r for r in sf.segments(raw.decode('utf-8'))
            if (first is None or r['source_line']>=first) and (last is None or r['source_line']<=last)]
    if not 1<=len(rows)<=16 or any(len(r['quote'])>350 for r in rows) or sum(len(r['quote']) for r in rows)>2400:
        raise ValueError('Select 1–16 nonblank lines, up to 350 characters per line and 2,400 total.')
    if any('[[' in r['quote'] or ']]' in r['quote'] for r in rows):
        raise ValueError('Inline system speech control markers are not supported.')
    if any(not any(ch.isalnum() for ch in r['quote']) or any(not ch.isprintable() and ch!='\t' for ch in r['quote']) for r in rows):
        raise ValueError('Selected speech lines must contain readable text without control characters.')
    return rows


def mac_voice_render(raw, rows, pace):
    if platform.system() != 'Darwin':
        raise ValueError('The macOS system voice is unavailable on this platform. Use a visual workspace or the separately supported Flite tool.')
    parts, cursor, peak, clips = [], 0, 0, 0
    deadline = time.monotonic()+45
    with tempfile.TemporaryDirectory(prefix='forge-a10-speech-') as scratch:
        root=Path(scratch)
        for n,row in enumerate(rows):
            src=root/f'{n}.txt'; aiff=root/f'{n}.aiff'; wav=root/f'{n}.wav'
            src.write_text(row['quote'],encoding='utf-8')
            for cmd in (['/usr/bin/say','-v','Samantha','-r',str(pace),'-f',str(src),'-o',str(aiff)],
                        ['/usr/bin/afconvert','-f','WAVE','-d',f'LEI16@{sf.RATE}','-c','1',str(aiff),str(wav)]):
                left=deadline-time.monotonic()
                if left<=0:
                    raise ValueError('Local voice rendering exceeded its time budget.')
                result=subprocess.run(cmd,capture_output=True,timeout=min(left,12))
                if result.returncode!=0:
                    raise ValueError('Installed Samantha voice or platform converter could not render the selection; no fallback was used.')
            if wav.stat().st_size>sf.RATE*2*36:
                raise ValueError('A selected audio segment is too long.')
            with wave.open(str(wav),'rb') as reader:
                if (reader.getnchannels(),reader.getsampwidth(),reader.getframerate(),reader.getcomptype())!=(1,2,sf.RATE,'NONE'):
                    raise ValueError('Unexpected conversion format.')
                count=reader.getnframes()
                pcm=reader.readframes(count)
                if not count or len(pcm)!=count*2:
                    raise ValueError('Empty or truncated voice output.')
            values=array('h'); values.frombytes(pcm)
            if sys.byteorder!='little':values.byteswap()
            line_peak=max(abs(v) for v in values)
            if not line_peak:
                raise ValueError('Silent voice output.')
            if n:
                parts.append(bytes(2*sf.GAP_FRAMES));cursor+=sf.GAP_FRAMES
            row.update(start_frame=cursor,end_frame=cursor+count,audio_frames=count)
            cursor+=count; parts.append(pcm)
            if cursor>sf.RATE*sf.MAX_TOTAL_SECONDS:
                raise ValueError('Selected audio exceeds 180 seconds.')
            peak=max(peak,line_peak);clips+=sum(v in (-32768,32767) for v in values)
    encoded=io.BytesIO()
    with wave.open(encoded,'wb') as dest:
        dest.setparams((1,2,sf.RATE,0,'NONE','not compressed'))
        for part in parts:dest.writeframesraw(part)
    result=encoded.getvalue()
    return result, {'schema':'a10-speech-cues-v1',
        'source_sha256':sha(raw),'wav_sha256':sha(result),
        'scope':'Attended macOS system voice rendered to a file, without speaker playback or network requests by A10.',
        'reader_offset_unit':'UTF-16 code units, zero-based and end-exclusive',
        'audio_offset_unit':'PCM frame, zero-based and end-exclusive',
        'engine':{'version':platform.mac_ver()[0],
                  'synthesis':'installed macOS Samantha via /usr/bin/say; /usr/bin/afconvert PCM',
                  'configured_words_per_minute':pace},
        'wav':{'channels':1,'sample_width_bytes':2,'sample_rate_hz':sf.RATE,'frames':cursor,
               'duration_seconds':cursor/sf.RATE,'gap_frames_between_lines':sf.GAP_FRAMES,
               'peak_pcm_absolute':peak,'clipped_sample_count':clips},
        'segments':rows}


SYNC_AUDIO = """<button type="button" id="narration-toggle">Play generated narration</button>
<p id="narration-position">No narrated line selected.</p>
<script id="a10-narration-sync">(function(){
  const audio=document.querySelector("#a10-file-audio");
  const cues=JSON.parse(document.querySelector("#a10-audio-cues").textContent);
  const rows=[...document.querySelectorAll("#a10-cue-table tbody tr")];
  const current=document.querySelector("#narration-position");
  const toggle=document.querySelector("#narration-toggle");
  const feedback=document.querySelector("#a10-file-status");
  function syncButton(){
    toggle.textContent=audio.paused||audio.ended?"Play generated narration":"Pause generated narration";
  }
  toggle.addEventListener("click",()=>{
    if(!audio.paused&&!audio.ended){audio.pause();return;}
    audio.play().catch(()=>{feedback.textContent="Generated narration could not play. Use the native media controls or inspect the local WAV.";});
  });
  for(const name of ["play","pause","ended"])audio.addEventListener(name,syncButton);
  let last=-2;
  function update(){
    // Media currentTime can quantize a frame-exact seek to one microsecond
    // below the intended boundary. Round to the nearest actual PCM frame.
    const frame=Math.round(audio.currentTime*cues.wav.sample_rate_hz);
    const at=audio.ended?-1:cues.segments.findIndex(s=>s.start_frame<=frame&&frame<s.end_frame);
    if(at===last)return;
    if(last>=0)rows[last].removeAttribute("aria-current");
    if(at>=0)rows[at].setAttribute("aria-current","true");
    current.textContent=at<0?"Between narrated lines or playback ended.":
      "Narration line "+cues.segments[at].source_line+": "+cues.segments[at].quote;
    last=at;
  }
  for(const name of ["loadedmetadata","play","timeupdate","seeking","seeked","ended"])audio.addEventListener(name,update);
})()</script>"""


def narration_view(page):
    # Keep the archived Flite renderer and its byte reproduction unchanged.
    page=page.replace('controls preload="none" aria-label="Generated reading audio"',
                      'controls preload="metadata" aria-label="Generated reading audio"',1)
    page=page.replace('<table><caption>Recorded line cues','<table id="a10-cue-table"><caption>Recorded line cues',1)
    return page.replace('</main>', '''<style>
#a10-cue-table { width:100%; border-collapse:collapse; table-layout:fixed; overflow-wrap:anywhere }
#a10-cue-table th,#a10-cue-table td { padding:.35rem; text-align:left }
#a10-cue-table tr[aria-current=true] { background:#dff2ff; outline:2px solid #1d4ed8; outline-offset:-2px }
#a10-file-audio { max-width:100% }
#a10-cue-table button { max-width:100%; white-space:normal }
</style>'''+SYNC_AUDIO+'</main>',1)


def load_source(source, *, strict=False):
    if source.is_symlink() or not source.is_file():
        raise ValueError('Choose a regular local source file, not a link.')
    suffix=source.suffix.lower()
    if strict and suffix not in {'.txt','.html','.htm','.pdf'}:
        raise ValueError('Library items must be UTF-8 TXT, local HTML or supported native-text PDF.')
    limit=PDF_LIMIT if suffix=='.pdf' else a10.LIMIT
    with source.open('rb') as f:
        raw=f.read(limit+1)
    if len(raw)>limit:
        raise ValueError('Source exceeds the native PDF 2 MiB or visual text 256 KiB limit.')
    original_sha=sha(raw)
    outline=None
    if suffix in {'.html','.htm'}:
        raw,kinds=html_outline(raw)
        outline={'format':'a10-inert-html-v1','container_sha256':original_sha,'kinds':kinds}
    if suffix=='.pdf':
        raw,outline=read_pdf(raw)
    if strict:
        txt=raw.decode('utf-8')
        if not txt.lstrip('\ufeff').strip() or any((ord(c)<32 and c not in '\r\n\t') or ord(c)==127 for c in txt):
            raise ValueError('Library documents require readable text without control characters.')
    return raw,outline,original_sha


def write_workspace(output, outputs):
    output.mkdir(mode=0o700)
    written=[]
    try:
        for name,data in outputs.items():
            item=output/name
            with item.open('xb') as f:
                written.append(item)
                f.write(data)
    except BaseException:
        # Only remove files created by this invocation, never a collided file.
        for item in written:
            item.unlink(missing_ok=True)
        try:
            output.rmdir()
        except OSError:
            pass
        raise


def main(argv):
    p=argparse.ArgumentParser(prog='a10.py workspace',description=__doc__)
    p.add_argument('source',type=Path,help='authorized local UTF-8 text/HTML up to 256 KiB, or bounded native PDF up to 2 MiB')
    p.add_argument('output',type=Path,help='new private workspace directory')
    p.add_argument('--title',default='Local reading source')
    p.add_argument('--audio',choices=['macos'],help='explicit opt-in audio rendering, never autoplay')
    p.add_argument('--from-line',type=int)
    p.add_argument('--to-line',type=int)
    p.add_argument('--words-per-minute',type=int,choices=[120,165,210],default=165)
    a=p.parse_args(argv)
    try:
        if a.output.exists() or a.output.is_symlink():
            raise ValueError('Choose a new output directory; existing data is preserved.')
        if a.source.is_symlink() or not a.source.is_file():
            raise ValueError('Choose a regular local source file, not a link.')
        if (any(v is not None and v<1 for v in (a.from_line,a.to_line)) or
            (a.from_line is not None and a.to_line is not None and a.from_line>a.to_line)):
            raise ValueError('Invalid inclusive source line range.')
        if not a.audio and (a.from_line is not None or a.to_line is not None):
            raise ValueError('Line selection requires an explicit audio engine.')
        raw,outline,_=load_source(a.source)
        is_pdf=bool(outline and outline['format']=='a10-pdfkit-v1')
        page=document(raw,a.title,outline); outputs={}
        if is_pdf:
            outputs['pdf-reading-source.json']=(json.dumps(outline,indent=2,allow_nan=False)+'\n').encode()
        if a.audio=='macos':
            wav,cues=mac_voice_render(raw,selected_mac(raw,a.from_line,a.to_line),a.words_per_minute)
            if outline:cues['container_sha256']=outline['container_sha256']
            if is_pdf:
                for row in cues['segments']:
                    row['pdf_location']=outline['locations'][row['source_line']-1]
            page=narration_view(sf.reader(page,wav,cues))
            outputs['reading.wav']=wav
            outputs['speech-cues.json']=(json.dumps(cues,indent=2,ensure_ascii=False)+'\n').encode()
        outputs['reader.html']=page.encode()
        write_workspace(a.output,outputs)
        print(a.output/'reader.html')
    except (ValueError,OSError,subprocess.SubprocessError,wave.Error) as error:
        p.exit(2,f'A10 workspace: {error}\n')
