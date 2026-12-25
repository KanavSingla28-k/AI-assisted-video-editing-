const assert=require('assert');
const fs=require('fs');
const path=require('path');
const {validate:check}=require('./validate-timeline.cjs');
const original=JSON.parse(fs.readFileSync(path.resolve(__dirname,'../examples/diary.json'),'utf8'));
const fixtures=path.resolve(__dirname,'../samples/mix');
const validate=t=>check(t,fixtures);
for (const track of original.tracks) for(const layer of track.layers){
  if(layer.file) layer.file={visual:'sail-0.mp4',audio:'pulse.wav',image:'coast-1.png'}[track.kind];
}
const change=fn=>{const copy=structuredClone(original);fn(copy);return validate(copy);};
assert.deepEqual(validate(original),[]);
assert(change(t=>t.scenes[1].transitionIn.overlapFrames=9).some(e=>e.includes('actual scene overlap')));
assert(change(t=>t.tracks[0].layers[0].file='missing.mp4').some(e=>e.includes('does not exist')));
assert(change(t=>t.tracks[2].layers[0].keyframes={scale:[{frame:20,value:1},{frame:10,value:2}]}).some(e=>e.includes('frame must increase')));
assert(change(t=>t.tracks[2].layers[0].sceneId='missing').some(e=>e.includes('unknown scene')));
// Cut effects, on a film of straight cuts.
const film=(n,length,effects)=>({version:1,project:{id:'x',width:540,height:960,fps:30,durationFrames:n*length},
  scenes:Array.from({length:n},(_,i)=>({id:'s'+i,startFrame:i*length,durationFrames:length,...(effects[i]?{cutEffect:effects[i]}:{})})),
  tracks:[{id:'v',kind:'visual',layers:Array.from({length:n},(_,i)=>({id:'v'+i,sceneId:'s'+i,startFrame:i*length,durationFrames:length,file:'sail-0.mp4'}))},
    {id:'t',kind:'text',layers:[{id:'t0',sceneId:'s0',startFrame:0,durationFrames:length+5,text:'x',acrossCuts:true,z:2}]}]});
const flash={type:'flash',before:2,after:4,level:.5,gain:.5,color:'#ffffff'};
const has=(t,part)=>validate(t).some(e=>e.includes(part));
assert.deepEqual(validate(film(4,8,[,flash,flash,flash])),[]);
assert(has(film(5,7,[,flash,flash,flash,flash]),'more than 3'));
assert.deepEqual(validate(film(5,10,[,flash,flash,flash,flash])),[]);
assert(has(film(3,8,[flash]),'no cut before'));
assert(has(film(3,8,[,flash,{...flash,before:5}]),'too short'));
const strict=film(2,8,[]);delete strict.tracks[1].layers[0].acrossCuts;
assert(has(strict,'fit its scene'));
const lean=film(2,8,[]);lean.tracks[0].layers[0].keyframes={tiltX:[{frame:0,value:30}]};lean.tracks[0].layers[0].backdrop=true;
assert.deepEqual(validate(lean),[]);
lean.scenes[1].cutEffect={type:'whip',before:2,after:2};
assert(has(lean,'not beside a whip'));
const drawn=film(2,8,[]);drawn.tracks.push({id:'g',kind:'graphics',layers:[{id:'g0',sceneId:'s0',startFrame:0,durationFrames:8,shape:'pen',strokes:[[[0,0]]]}]});
assert(has(drawn,'at least two points'));
console.log('Validator checks passed: valid input, overlap, missing asset, keyframe order, scene reference, cut effects, flash limit, overlays across cuts.');
