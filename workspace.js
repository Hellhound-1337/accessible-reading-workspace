(function () {
  "use strict";
  const MAX_BOOKMARKS=48, MAX_CHECKPOINT=262144, MAX_NOTES=24, PAGE_SIZE=40;
  function checkpoint(sha256, current, bookmarks) {
    return {schema:"a10-checkpoint-v1",sha256,section_index:current,bookmarked_indices:[...bookmarks].sort((a,b)=>a-b)};
  }
  function validate(raw,sha256,size) {
    if(typeof raw!=="string" || raw.length>MAX_CHECKPOINT) throw Error("Checkpoint is too large.");
    const p=JSON.parse(raw);
    if(!p || p.schema!=="a10-checkpoint-v1" || p.sha256!==sha256 ||
       !/^[0-9a-f]{64}$/u.test(sha256)) throw Error("Checkpoint does not belong to this exact source.");
    const index=v=>Number.isSafeInteger(v)&&v>=0&&v<size;
    if(!((size===0&&p.section_index===0)||index(p.section_index)) ||
       !Array.isArray(p.bookmarked_indices) || p.bookmarked_indices.length>MAX_BOOKMARKS ||
       p.bookmarked_indices.some(v=>!index(v)) ||
       new Set(p.bookmarked_indices).size!==p.bookmarked_indices.length) throw Error("Invalid checkpoint section or bookmarks.");
    return p;
  }
  function boundCheckpoint(source, current, marks, notes=null) {
    const p=checkpoint(source.sha256,current,marks);
    if(source.outline || notes!==null) {
      p.schema="a10-checkpoint-v2";
      p.container_sha256=source.outline?.container_sha256 ?? null;
      if(notes!==null)p.notes=notes;
    }
    return p;
  }
  function restore(raw, source, lines) {
    if(typeof raw!=="string" || raw.length>MAX_CHECKPOINT)throw Error("Checkpoint is too large.");
    const p=JSON.parse(raw);
    if(p?.schema==="a10-checkpoint-v1" && !source.outline && !("notes" in p))
      return validate(raw,source.sha256,lines.length);
    if(p?.schema!=="a10-checkpoint-v2" || p.container_sha256!==(source.outline?.container_sha256 ?? null))
      throw Error("Checkpoint does not belong to this exact source.");
    validate(JSON.stringify({schema:"a10-checkpoint-v1",sha256:p.sha256,
      section_index:p.section_index,bookmarked_indices:p.bookmarked_indices}),source.sha256,lines.length);
    if("notes" in p) {
      if(!Array.isArray(p.notes) || p.notes.length>MAX_NOTES)throw Error("Invalid checkpoint notes.");
      const byLine=new Map(lines.map(row=>[row.line,row]));
      for(const n of p.notes) {
        const row=byLine.get(n?.line);
        if(!row || n.start!==row.start || n.end!==row.end || n.quote!==row.text ||
          typeof n.note!=="string" || !n.note.trim() || n.note.length>4000)
          throw Error("A private note does not match its source section.");
      }
      p.notes=p.notes.map(({line,start,end,quote,note})=>({line,start,end,quote,note}));
    }
    return p;
  }
  function search(lines, query, page=0) {
    const q=query.trim().slice(0,100).toLocaleLowerCase();
    if(!q)return {total:0,indices:[]};
    const offset=Number.isSafeInteger(page)&&page>=0&&page<=Math.ceil(lines.length/PAGE_SIZE)
      ?page*PAGE_SIZE:0;
    const indices=[];let total=0;
    for(let i=0;i<lines.length;i++)if(lines[i].text.toLocaleLowerCase().includes(q)){
      if(total>=offset && indices.length<PAGE_SIZE)indices.push(i);
      total++;
    }
    return {total,indices};
  }
  function mount(options) {
    const {lines,source,getIndex,jump,getNotes,applyNotes}=options;
    const $=id=>document.getElementById(id), marks=new Set();
    let restoreGeneration=0;
    const status=s=>{$("workspace-status").textContent=s;};
    const makeButton=(label,fn)=>{
      const btn=document.createElement("button");btn.type="button";btn.textContent=label;
      btn.addEventListener("click",fn);return btn;
    };
    const location=i=>"Section "+(i+1)+" · line "+lines[i].line+
      (source.outline?.locations?" · PDF page "+source.outline.locations[i].page:"");
    if(source.outline){
      const target=$("workspace-headings");
      const seenPages=new Set();
      if(source.outline.locations)for(const [i,row] of source.outline.locations.entries()){
        if(seenPages.has(row.page))continue;
        seenPages.add(row.page);
        const li=document.createElement("li");
        li.append(makeButton("Page "+row.page,()=>navigate(i)));target.append(li);
      }
      for(const [i,kind] of source.outline.kinds.entries()){
        if(!/^h[1-6]$/u.test(kind))continue;
        if(target.children.length===200)break;
        const li=document.createElement("li");
        li.append(makeButton("Heading "+kind[1]+": "+lines[i].text.slice(0,120),()=>navigate(i)));
        target.append(li);
      }
      $("workspace-outline").hidden=!target.children.length;
    }
    function navigate(i){
      jump(i);$("reader").focus();status(location(i)+".");
    }
    function listBookmarks(){
      const list=$("bookmark-list");list.replaceChildren();
      if(!marks.size){const li=document.createElement("li");li.textContent="No bookmarks yet.";list.appendChild(li);}
      for(const i of [...marks].sort((a,b)=>a-b)){
        const li=document.createElement("li");
        li.append(makeButton("Go to "+location(i),()=>navigate(i)),
          makeButton("Remove bookmark at "+location(i),()=>{marks.delete(i);listBookmarks();$("bookmark").focus();status("Bookmark removed.");}));
        list.appendChild(li);
      }
    }
    $("bookmark").disabled=!lines.length;
    $("bookmark").addEventListener("click",()=>{
      const i=getIndex();
      if(!lines[i])return;
      if(marks.has(i)){status(location(i)+" is already bookmarked.");return;}
      if(marks.size>=MAX_BOOKMARKS){status("Bookmark limit reached. Remove an existing bookmark.");return;}
      marks.add(i);listBookmarks();status("Bookmarked "+location(i)+".");
    });
    function save(includeNotes) {
      const notes=includeNotes?getNotes().slice():null;
      if(notes!==null && notes.length>MAX_NOTES){status("The checkpoint can include at most 24 notes; export notes separately.");return;}
      const p=boundCheckpoint(source,getIndex(),marks,notes);
      const blob=new Blob([JSON.stringify(p,null,2)+"\n"],{type:"application/json"});
      if(blob.size>MAX_CHECKPOINT){status("This checkpoint is too large. Save position only and export notes separately.");return;}
      const url=URL.createObjectURL(blob);
      const link=document.createElement("a");link.download=(includeNotes?"a10-private-notes-":"a10-position-")+source.sha256.slice(0,12)+".json";
      link.href=url;link.click();window.setTimeout(()=>URL.revokeObjectURL(url),1000);
      status(includeNotes?"Private checkpoint download started. It includes note text and source quotes.":
        "Checkpoint download started. It contains positions and fingerprints, not source text or notes.");
    }
    $("workspace-save").addEventListener("click",()=>save(false));
    $("workspace-save-notes").addEventListener("click",()=>save(true));
    $("workspace-load").addEventListener("change",async event=>{
      const input=event.target, file=input.files&&input.files[0];input.value="";
      if(!file)return;
      const generation=++restoreGeneration;
      try{
        if(file.size>MAX_CHECKPOINT)throw Error("Checkpoint is too large.");
        const raw=await file.text();
        if(generation!==restoreGeneration)return;
        const p=restore(raw,source,lines);
        if(p.notes && getNotes().length)throw Error("To protect unsaved notes, open a fresh reader tab before restoring private notes.");
        marks.clear();for(const i of p.bookmarked_indices)marks.add(i);listBookmarks();
        if(p.notes)applyNotes(p.notes);
        jump(p.section_index);
        if(lines.length)$("reader").focus();
        status("Checkpoint restored"+(lines.length?" at "+location(p.section_index):"")+".");
      }catch(error){if(generation===restoreGeneration)status("Checkpoint not applied: "+error.message);}
    });
    let currentQuery="", resultPage=0;
    const previousMatches=$("matches-prev"), nextMatches=$("matches-next"), range=$("matches-range");
    function displayMatches(){
      const result=search(lines,currentQuery,resultPage), list=$("workspace-results");
      const start=resultPage*PAGE_SIZE, pages=Math.ceil(result.total/PAGE_SIZE);
      $("matches-navigation").hidden=pages<=1;
      previousMatches.disabled=resultPage===0;
      nextMatches.disabled=resultPage+1>=pages;
      range.textContent=result.total?"Showing matches "+(start+1)+"–"+(start+result.indices.length)+" of "+result.total+".":"No matching sections.";
      list.start=start+1;
      list.replaceChildren();
      for(const i of result.indices){
        const li=document.createElement("li");
        li.append(makeButton(location(i),()=>navigate(i)));
        const excerpt=document.createElement("span");
        excerpt.textContent=" "+lines[i].text.slice(0,100);
        li.append(excerpt);list.appendChild(li);
      }
      status(range.textContent);
      if(document.activeElement===previousMatches&&previousMatches.disabled ||
         document.activeElement===nextMatches&&nextMatches.disabled) range.focus();
    }
    function query(){
      currentQuery=$("workspace-query").value;resultPage=0;displayMatches();
    }
    previousMatches.addEventListener("click",()=>{if(!previousMatches.disabled){resultPage--;displayMatches();}});
    nextMatches.addEventListener("click",()=>{if(!nextMatches.disabled){resultPage++;displayMatches();}});
    $("workspace-search").addEventListener("click",query);
    $("workspace-query").addEventListener("keydown",event=>{if(event.key==="Enter"){event.preventDefault();query();}});
    listBookmarks();
  }
  if(typeof module==="object"&&module.exports)module.exports={checkpoint,validate,search,boundCheckpoint,restore};
  else window.A10Workspace={mount};
}());
