"""Build an A10 offline reader and private file-only speech from an approved text."""
import argparse,base64,hashlib,html,io,json,os,re,shutil,subprocess,sys,tempfile,time,wave
from array import array
from pathlib import Path
import a10

RATE=16000
GAP_FRAMES=3200
MAX_ROWS=24
MAX_TEXT=2800
MAX_LINE=450
MAX_TOTAL_SECONDS=180
PACE={".75":"0.75","0.75":"0.75","1":"1","1.25":"1.25"}
WS="\t\v\f \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"
CSP="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"
ASCII_ENGLISH=re.compile(r"[\t\x20-\x7e]+",re.ASCII)


def utf16(s):
    return len(s.encode("utf-16-le"))//2


def segments(text):
    out=[];offset=0
    for i,match in enumerate(re.finditer(r"[^\r\n]*(?:\r\n|\n|\r|$)",text),1):
        chunk=match[0]
        if not chunk:continue
        body=chunk.rstrip("\r\n")
        if body.strip(WS):
            out.append({"id":f"line-{i}","source_line":i,"start":offset,"end":offset+utf16(body),"quote":body})
        offset+=utf16(chunk)
    return out


def selection(raw, first, last):
    if len(raw)>a10.LIMIT:raise ValueError("source exceeds 256 KiB")
    rows=[r for r in segments(raw.decode("utf-8"))
          if (first is None or r["source_line"]>=first) and (last is None or r["source_line"]<=last)]
    if not 1<=len(rows)<=MAX_ROWS or sum(len(r["quote"]) for r in rows)>MAX_TEXT:
        raise ValueError("select 1–24 nonblank source lines, at most 2,800 characters in total")
    for r in rows:
        if len(r["quote"])>MAX_LINE or not ASCII_ENGLISH.fullmatch(r["quote"]) or not re.search(r"[A-Za-z0-9]",r["quote"]):
            raise ValueError(f"line {r['source_line']}: choose supported basic English text with letters or digits, at most 450 characters. Original visual reading still supports UTF-8.")
    return rows


def engine():
    p=shutil.which("ffmpeg")
    if not p:raise ValueError("installed FFmpeg with libflite is required; original visual reader still runs")
    r=subprocess.run([p,"-version"],capture_output=True,text=True,check=True,timeout=4)
    info=r.stdout.splitlines()
    if not info or "--enable-libflite" not in r.stdout:
        raise ValueError("this FFmpeg build did not report libflite; no network or voice fallback")
    return p,info[0]


def spoken_chunk(executable,tmp,text,speed,timeout):
    # Untrusted text never enters argv, a shell, or the filter graph. The text
    # file name and cwd are selected internally and removed with temp dir cleanup.
    (tmp/"line.txt").write_bytes(text.encode("ascii"))
    cmd=[executable,"-nostdin","-hide_banner","-loglevel","error","-n","-f","lavfi",
         "-i","flite=textfile=line.txt:voice=kal","-map_metadata","-1","-vn",
         "-af","aformat=sample_fmts=flt,volume=0.80,atempo="+speed,"-ac","1","-ar",str(RATE),
         "-t","46","-c:a","pcm_s16le","-f","s16le","line.pcm"]
    pcm_path=tmp/"line.pcm"
    if pcm_path.exists():pcm_path.unlink()
    p=subprocess.run(cmd,cwd=tmp,capture_output=True,timeout=timeout)
    if p.returncode!=0 or not pcm_path.is_file():
        raise ValueError("FFmpeg/libflite could not render a selected line; no output bundle created")
    b=pcm_path.read_bytes()
    if not 0<len(b)<45*RATE*2 or len(b)%2:
        raise ValueError("line did not yield bounded complete audio")
    pcm=array("h");pcm.frombytes(b)
    if sys.byteorder!="little":pcm.byteswap()
    peak=max(abs(x) for x in pcm)
    if peak==0:raise ValueError("line audio was silent")
    return b,peak,sum(x in (-32768,32767) for x in pcm)


def digest(b):
    return hashlib.sha256(b).hexdigest()


def synthesize(raw,chosen,speed):
    executable,version=engine()
    parts=[];cursor=0;peak=0;clips=0
    deadline=time.monotonic()+45
    with tempfile.TemporaryDirectory(prefix="a10-audio-") as t:
        for n,row in enumerate(chosen):
            if n:
                parts.append(bytes(2*GAP_FRAMES));cursor+=GAP_FRAMES
            left=deadline-time.monotonic()
            if left<=0:raise ValueError("speech time budget exhausted")
            pcm,max_peak,clipped=spoken_chunk(executable,Path(t),row["quote"],speed,min(left,9))
            nframes=len(pcm)//2
            row.update(start_frame=cursor,end_frame=cursor+nframes,audio_frames=nframes)
            parts.append(pcm);cursor+=nframes
            peak=max(peak,max_peak);clips+=clipped
            if cursor>RATE*MAX_TOTAL_SECONDS:raise ValueError("selected output exceeds 180 seconds")
    b=io.BytesIO()
    with wave.open(b,"wb") as wav:
        wav.setparams((1,2,RATE,0,"NONE","not compressed"))
        for part in parts:wav.writeframesraw(part)
    result=b.getvalue()
    audit={"schema":"a10-speech-cues-v1","source_sha256":digest(raw),"wav_sha256":digest(result),
           "scope":"Private synthetic speech files for supported English text; no autoplay or network",
           "reader_offset_unit":"UTF-16 code units, zero-based and end-exclusive",
           "audio_offset_unit":"PCM frame, zero-based and end-exclusive",
           "engine":{"version":version,"synthesis":"installed FFmpeg libflite fixed kal voice; no cloned voice","tempo":speed,"fixed_volume_gain":0.8},
           "wav":{"channels":1,"sample_width_bytes":2,"sample_rate_hz":RATE,"frames":cursor,
                  "duration_seconds":cursor/RATE,"gap_frames_between_lines":GAP_FRAMES,"peak_pcm_absolute":peak,
                  "clipped_sample_count":clips},
           "segments":chosen}
    return result,audit


def clean_json(x):
    return json.dumps(x,ensure_ascii=True,separators=(",",":")).replace("<",r"\u003c").replace(">",r"\u003e").replace("&",r"\u0026")


def reader(base,wav,audit):
    # Embedded audio avoids depending on varying browser local-file origin rules.
    # WAV and cue JSON are also standalone files and never fetched by the page.
    track=base64.b64encode(wav).decode("ascii")
    cells="".join(f'<tr><th scope="row">{r["source_line"]} · {r["id"]}</th><td>{html.escape(r["quote"])}</td>'
                  f'<td>{r["start_frame"]/RATE:.3f}</td><td><button type="button" data-offset="{r["start_frame"]/RATE:.9f}">Cue line {r["source_line"]}</button></td></tr>'
                  for r in audit["segments"])
    player=f'''<section aria-labelledby="file-heading"><h2 id="file-heading">Private offline audio file</h2>
<p>This fixed synthesized English recording is separate from browser speech above. Nothing starts automatically. Cue buttons position this player; press Play to listen on your device.</p>
<audio id="a10-file-audio" controls preload="none" aria-label="Generated reading audio" src="data:audio/wav;base64,{track}"></audio>
<p id="a10-file-status" role="status">Audio ready. {audit["wav"]["duration_seconds"]:.2f} seconds.</p>
<p><a href="reading.wav" download>Save the WAV</a> · <a href="speech-cues.json" download>Save source cues</a></p>
<table><caption>Recorded line cues</caption><thead><tr><th scope="col">Source line</th><th scope="col">Exact source quote</th>
<th scope="col">Start seconds</th><th scope="col">Position player</th></tr></thead><tbody>{cells}</tbody></table></section>
<script id="a10-audio-cues" type="application/json">{clean_json(audit)}</script>
<script id="a10-cue-controls">(function() {{
 const a=document.getElementById("a10-file-audio"), status=document.getElementById("a10-file-status");
 for(const button of document.querySelectorAll("[data-offset]")) button.addEventListener("click", function() {{
   const seconds=Number(button.dataset.offset);
   try {{ a.currentTime=seconds; status.textContent="Cued to "+seconds.toFixed(2)+" seconds. Use Play to listen."; }}
   catch {{ status.textContent="Could not cue here; use the audio player's time controls."; }}
 }});
}})();</script>'''
    if base.count(CSP)!=1 or base.count("</main>")!=1:raise ValueError("unexpected original reader template")
    return base.replace(CSP,CSP+"; media-src data:",1).replace("</main>",player+"</main>",1)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path);parser.add_argument("output",type=Path)
    parser.add_argument("--title",default="Local reading source")
    parser.add_argument("--from-line",type=int);parser.add_argument("--to-line",type=int)
    parser.add_argument("--tempo",choices=sorted(PACE),default="1")
    a=parser.parse_args()
    try:
        if a.output.exists() or a.output.is_symlink():raise ValueError("choose a new output directory")
        if any(v is not None and v<1 for v in (a.from_line,a.to_line)) or (
            a.from_line and a.to_line and a.from_line>a.to_line):raise ValueError("invalid inclusive source line range")
        if not a.source.is_file() or a.source.stat().st_size>a10.LIMIT:raise ValueError("expected a local regular UTF-8 text source up to 256 KiB")
        with a.source.open("rb") as f:raw=f.read(a10.LIMIT+1)
        base=a10.build(raw,a.title)
        chosen=selection(raw,a.from_line,a.to_line)
        wav,audit=synthesize(raw,chosen,PACE[a.tempo])
        page=reader(base,wav,audit)
        a.output.mkdir(exist_ok=False,mode=0o700)
        for name,data in (("reading.wav",wav),("reader.html",page.encode()),
                          ("speech-cues.json",(json.dumps(audit,indent=2,ensure_ascii=False)+"\n").encode())):
            with (a.output/name).open("xb") as f:f.write(data)
    except (OSError,ValueError,subprocess.SubprocessError) as e:
        parser.exit(2,f"A10 file speech: {e}\n")


if __name__=="__main__":main()
