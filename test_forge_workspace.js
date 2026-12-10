const {test}=require("node:test");
const assert=require("node:assert/strict");
const {checkpoint,validate,search}=require("./workspace.js");
const h="a".repeat(64);
const lines=Array.from({length:45},(_,i)=>({text:i?"Survey point":"Garden",line:i+1}));

test("checkpoint restores ordered location without source or note content",()=>{
  const payload=checkpoint(h,4,new Set([3,1]));
  const out=validate(JSON.stringify(payload),h,7);
  assert.deepEqual(out,{schema:"a10-checkpoint-v1",sha256:h,section_index:4,bookmarked_indices:[1,3]});
  assert.equal(Object.keys(out).length,4);
});
test("checkpoint refuses different source and invalid positions before applying",()=>{
  for (const p of [
    checkpoint("b".repeat(64),1,new Set()),
    checkpoint(h,55,new Set()),
    {...checkpoint(h,1,new Set()),bookmarked_indices:[0,0]},
    {...checkpoint(h,1,new Set()),bookmarked_indices:["1"]},
    {...checkpoint(h,1,new Set()),bookmarked_indices:Array.from({length:49},(_,i)=>i)}
  ]) assert.throws(()=>validate(JSON.stringify(p),h,50));
  assert.throws(()=>validate(" ".repeat(8193),h,10));
  assert.doesNotThrow(()=>validate(JSON.stringify(checkpoint(h,0,new Set())),h,0));
});
test("section search counts all matches and caps visible result navigation",()=>{
  const r=search(lines,"SURVEY");
  assert.equal(r.total,44);
  assert.equal(r.indices.length,40);
  assert.deepEqual(r.indices.slice(0,2),[1,2]);
  assert.deepEqual(search(lines," "),{total:0,indices:[]});
});

test("HTML checkpoints bind both byte streams and verify exact note citations",()=>{
  const {boundCheckpoint,restore}=require("./workspace.js");
  const source={sha256:h,outline:{container_sha256:"b".repeat(64)}};
  const rows=[{line:1,start:0,end:5,text:"Surge"}];
  const notes=[{line:1,start:0,end:5,quote:"Surge",note:"Observe again"}];
  const saved=boundCheckpoint(source,0,new Set([0]),notes);
  assert.deepEqual(restore(JSON.stringify(saved),source,rows),saved);
  assert.throws(()=>restore(JSON.stringify({...saved,notes:[{...notes[0],quote:"Fake!"}]}),source,rows));
  assert.throws(()=>restore(JSON.stringify(saved),{...source,outline:{container_sha256:"c".repeat(64)}},rows));
  assert.equal(boundCheckpoint(source,0,new Set()).notes,undefined);
  assert.throws(()=>restore(JSON.stringify(checkpoint(h,0,new Set())),source,rows));
});

test("later search pages expose every match in source order without expanding the DOM page",()=>{
  const source=Array.from({length:101},(_,i)=>({text:i%2===0?"River survey":"Exhibit note",line:i+1}));
  const first=search(source,"RIVER"), second=search(source,"River",1);
  assert.equal(first.total,51);
  assert.equal(first.indices.length,40);
  assert.deepEqual(second.indices,[80,82,84,86,88,90,92,94,96,98,100]);
  assert.equal(second.total,51);
  assert.deepEqual(search(source,"RIVER",2).indices,[]);
  assert.deepEqual(search(source,"RIVER",-1),first);
});
