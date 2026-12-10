(function () {
  "use strict";
  const $=id=>document.getElementById(id);
  const source=JSON.parse($("source-record").textContent);
  const lines=A10.segments(source.text);
  const notes=[];
  let i=0, active=false;
  const hasSpeech=typeof window.SpeechSynthesisUtterance==="function" && window.speechSynthesis;
  const speakApi=hasSpeech?window.speechSynthesis:null;
  const getVoice=()=>speakApi?A10.localVoice(speakApi.getVoices()):null;
  function message(t) {$("notice").textContent=t;}
  function render() {
    const row=lines[i], yes=Boolean(row);
    $("line").textContent=yes?row.text:"No non-blank lines in this source.";
    $("line").classList.toggle("speaking",active);
    $("progress").value=yes?i+1:0;
    $("progress").max=lines.length||1;
    $("position").textContent=yes?"Section "+(i+1)+" of "+lines.length+" · source line "+row.line:"No sections";
    $("previous").disabled=!yes||i===0;
    $("next").disabled=!yes||i===lines.length-1;
    $("play").disabled=!yes||!getVoice()||row.text.length>1500;
    $("add-note").disabled=!yes;
    $("speech-availability").textContent=!getVoice()?"No browser-reported local voice; visual reading is available.":
      yes&&row.text.length>1500?"This line exceeds the 1,500 character speech limit.": "Local voice available; press Play to hear one section.";
  }
  const speech=A10.makeSpeech(speakApi,t=>new SpeechSynthesisUtterance(t),getVoice,{
    state(s){ active=s==="speaking";$("toggle").disabled=s==="idle";$("stop").disabled=s==="idle";
      $("toggle").textContent=s==="paused"?"Resume":"Pause";render();},
    end(){message("Finished the current section.");},
    error(){message("The browser could not play this section.");}
  });
  function move(offset) {if(!lines.length)return; speech.stop();i=A10.position(i+offset,lines.length);render();}
  $("previous").addEventListener("click",()=>move(-1));
  $("next").addEventListener("click",()=>move(1));
  $("play").addEventListener("click",()=>{if(lines[i])speech.speak(lines[i].text, Number($("rate").value));});
  $("toggle").addEventListener("click",()=>speech.toggle());
  $("stop").addEventListener("click",()=>{speech.stop();message("Playback stopped.");});
  $("reader").addEventListener("keydown",e=>{
    if (e.target!==$("reader"))return;
    if(e.key==="ArrowLeft"||e.key==="ArrowRight"){e.preventDefault();move(e.key==="ArrowLeft"?-1:1);}
  });
  $("add-note").addEventListener("click",()=>{
    const n=A10.noteAt($("note").value,lines[i]);
    if(!n){message("Enter a note, up to 4,000 characters.");return;}
    notes.push(n);
    const li=document.createElement("li");
    li.textContent="Line "+n.line+": "+n.note;
    $("notes").appendChild(li);$("note").value="";message("Note added for line "+n.line+".");
  });
  $("export").addEventListener("click",()=>{
    const payload={schema:"a10-notes-v1",title:source.title,sha256:source.sha256,
                   offset_unit:"UTF-16 code units; zero-based, end-exclusive",notes};
    const url=URL.createObjectURL(new Blob([JSON.stringify(payload,null,2)+"\n"],{type:"application/json"}));
    const a=document.createElement("a");a.href=url;a.download="a10-notes.json";a.click();
    window.setTimeout(()=>URL.revokeObjectURL(url),1000);
  });
  for (const [id,variable,unit] of [["size","--text-size","rem"],["spacing","--line-height",""]]) {
    $(id).addEventListener("input",()=>{
      $("reader").style.setProperty(variable,$(id).value+unit);
      $(id+"-value").textContent=$(id).value;
    });
  }
  $("contrast").addEventListener("change",()=>$("reader").classList.toggle("high",$("contrast").checked));
  $("title").textContent=source.title;
  $("original").textContent=source.text;
  $("source-sha").textContent=source.sha256;
  if(speakApi)speakApi.addEventListener("voiceschanged",render);
  window.addEventListener("pagehide",()=>speech.stop());
  render();
}());
