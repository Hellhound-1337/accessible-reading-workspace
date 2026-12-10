(function () {
  "use strict";
  function segments(text) {
    const rows = [];
    let offset = 0;
    for (const [i, chunk] of [...text.matchAll(/[^\r\n]*(?:\r\n|\n|\r|$)/g)].entries()) {
      if (!chunk[0]) continue;
      const line = chunk[0].replace(/(?:\r\n|\n|\r)$/, "");
      if (line.trim()) rows.push({line:i+1,start:offset,end:offset+line.length,text:line});
      offset += chunk[0].length;
    }
    return rows;
  }
  function localVoice(voices) { return voices.find(v => v && v.localService === true) || null; }
  function position(n,length) { return Math.max(0,Math.min(Number.isInteger(n)?n:0,Math.max(0,length-1))); }
  function noteAt(body,row) {
    if (!row || typeof body !== "string" || !body.trim() || body.length>4000) return null;
    return {line:row.line,start:row.start,end:row.end,quote:row.text,note:body};
  }
  function makeSpeech(api,create,choose,callbacks) {
    let gen=0,state="idle";
    function stop() {gen++; state="idle"; if(api)api.cancel();callbacks.state(state);}
    return {
      state:()=>state,
      stop,
      speak(text,rate) {
        if(!api || !choose() || !text || text.length>1500)return false;
        stop(); const token=++gen, u=create(text);
        const voice=choose();
        if(!voice || voice.localService!==true)return false;
        u.voice=voice;u.rate=rate;
        u.onend=()=>{if(token===gen){state="idle";callbacks.state(state);callbacks.end();}};
        u.onerror=()=>{if(token===gen){state="idle";callbacks.state(state);callbacks.error();}};
        state="speaking";callbacks.state(state);api.speak(u);return true;
      },
      toggle() {
        if(state==="speaking"){api.pause();state="paused";callbacks.state(state);return true;}
        if(state==="paused"){api.resume();state="speaking";callbacks.state(state);return true;}
        return false;
      }
    };
  }
  const exported={segments,localVoice,position,noteAt,makeSpeech};
  if(typeof module==="object"&&module.exports)module.exports=exported;
  else window.A10=exported;
}());
