const {test}=require("node:test"),assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm");
const A10=require("./core.js");
test("lines and UTF-16 offsets map verbatim",()=>{
  const source=" \r\nAlpha🌙 \rBeta\n\t\nGamma";
  const records=A10.segments(source);
  assert.deepEqual(records.map(r=>r.line),[2,3,5]);
  records.forEach(r=>assert.equal(source.slice(r.start,r.end),r.text));
  assert.deepEqual(A10.segments(" \n"),[]);
});
test("notes preserve exact quote and refuse invalid bodies",()=>{
  const [r]=A10.segments("  A text.");
  assert.deepEqual(A10.noteAt(" My note. ",r),
    {line:1,start:0,end:9,quote:"  A text.",note:" My note. "});
  assert.equal(A10.noteAt(" ",r),null);assert.equal(A10.noteAt("x".repeat(4001),r),null);
});
test("progress clamps at both ends and empty",()=>{
  assert.equal(A10.position(-1,4),0);assert.equal(A10.position(9,4),3);
  assert.equal(A10.position(5,0),0);
});
test("only browser-identified local voices qualify",()=>{
  const one={name:"local",localService:true};
  assert.equal(A10.localVoice([{}, {localService:false},one]),one);
  assert.equal(A10.localVoice([{localService:false}]),null);
});
test("play, pause, resume, stop discard late callbacks",()=>{
  const calls=[];let launched;
  const api={cancel:()=>calls.push("cancel"),speak:u=>{launched=u;calls.push("speak")},
    pause:()=>calls.push("pause"),resume:()=>calls.push("resume")};
  const s=A10.makeSpeech(api,text=>({text}),()=>({localService:true}),{
    state:x=>calls.push(x),end:()=>calls.push("end"),error:()=>calls.push("error")});
  assert(s.speak("One section.",1.25));
  assert.equal(launched.voice.localService,true);assert.equal(launched.rate,1.25);
  assert(s.toggle());assert.equal(s.state(),"paused");assert(s.toggle());assert.equal(s.state(),"speaking");
  s.stop();launched.onend();launched.onerror();
  assert.equal(s.state(),"idle");
  assert.deepEqual(calls,["cancel","idle","speaking","speak","pause","paused","resume","speaking","cancel","idle"]);
});
test("offline/manual speech mode and length bound",()=>{
  const bad=()=>{throw Error("should not dispatch speech")};
  for(const api of [null,{cancel:bad,speak:bad}]) {
    const s=A10.makeSpeech(api,bad,()=>null,{state:()=>{},end:bad,error:bad});
    assert(!s.speak("x",1));
    assert(!s.toggle());
  }
  const s=A10.makeSpeech({cancel:bad,speak:bad},bad,()=>({localService:true}),{});
  assert(!s.speak("x".repeat(1501),1));
});
class El {
  constructor(){this.handlers={};this.value="";this.disabled=false;this.textContent="";this.children=[];this.classList={toggle(){}};this.style={setProperty(){}};}
  addEventListener(k,v){this.handlers[k]=v;}
  click(){if(!this.disabled)this.handlers.click?.();}
  appendChild(x){this.children.push(x);}
}
test("actual controller: keyboard navigation, notes, optional audio and progress",()=>{
  const ids=new Proxy({}, {get(r,k){return r[k]??=(new El());}});
  ids["source-record"].textContent=JSON.stringify({text:"First line\r\n\r\nSecond line\nThird line",title:"Trial",sha256:"x"});
  const voices=[{localService:true}]; let utterance, clickDownload, out;
  const document={getElementById:id=>ids[id],createElement:tag=>{
    const el=new El();
    if(tag==="a")el.click=()=>{clickDownload=el.download;};
    return el;}};
  const window={addEventListener(){},setTimeout:f=>f(),SpeechSynthesisUtterance:function(t){this.text=t;},speechSynthesis:{
    getVoices:()=>voices,addEventListener(){},cancel(){},pause(){},resume(){},speak:u=>{utterance=u;}}};
  class Blob {constructor(parts){out=parts.join("");}}
  const URL={createObjectURL:()=>"blob:manual",revokeObjectURL(){}};
  vm.runInNewContext(fs.readFileSync("app.js","utf8"),{A10,document,window,Blob,URL,SpeechSynthesisUtterance:window.SpeechSynthesisUtterance});
  assert.equal(ids.line.textContent,"First line");assert.equal(ids.progress.max,3);assert.equal(ids.progress.value,1);
  ids.reader.handlers.keydown({target:ids.reader,key:"ArrowRight",preventDefault(){}});
  assert.equal(ids.line.textContent,"Second line");assert.equal(ids.position.textContent,"Section 2 of 3 · source line 3");
  ids.note.value="My note";ids["add-note"].click();
  assert.equal(ids.notes.children[0].textContent,"Line 3: My note");
  ids.export.click();assert.equal(clickDownload,"a10-notes.json");assert.equal(JSON.parse(out).notes[0].quote,"Second line");
  ids.rate.value="1.25";ids.play.click();assert.equal(utterance.text,"Second line");
  ids.toggle.click();assert.equal(ids.toggle.textContent,"Resume");
  ids.next.click();utterance.onend();assert.equal(ids.line.textContent,"Third line");
  assert.equal(ids.next.disabled,true);assert.equal(ids.original.textContent,"First line\r\n\r\nSecond line\nThird line");
});
