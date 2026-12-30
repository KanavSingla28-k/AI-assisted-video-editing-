const fs = require('fs');
const path = require('path');

const kinds = new Set(['visual','image','text','graphics','audio']);
const presets = new Set(['fade','slideUp','slideLeft','pop','swish','rise','flick','draw','none']);
const properties = new Set(['x','y','scale','opacity','rotate','volume','blur','brightness','contrast','saturate','tiltX','tiltY','along']);
const limits={tiltX:[-50,50],tiltY:[-50,50],blur:[0,200],brightness:[0,4],contrast:[0,4],saturate:[0,4]};
const easings=['linear','easeIn','easeOut','easeInOut','soft','snapIn','snapOut','overshoot','glide','gentleIn','lean'];
const transitionTypes = new Set(['dissolve','wipe','brush']);
const lines = s => Array.isArray(s)&&s.length&&s.every(a=>Array.isArray(a)&&a.length>1&&a.every(q=>Array.isArray(q)&&q.length===2&&q.every(Number.isFinite)));
const extensions = {visual:['.mp4','.mov','.webm','.mkv','.jpg','.jpeg','.png','.webp'],image:['.png','.jpg','.jpeg','.webp','.mp4','.mov','.webm','.mkv'],audio:['.mp3','.wav','.mp4','.m4a']};
const moving = /[.](mp4|mov|webm|mkv)$/i;
const int = (n,min=0) => Number.isInteger(n) && n>=min;

function validate(timeline, publicDir=path.resolve(__dirname,'../public')) {
  const errors=[];
  const fail=(at,message)=>errors.push(`${at}: ${message}`);
  if (!timeline || typeof timeline!=='object') return ['timeline: expected object'];
  if (timeline.version!==1) fail('version','must equal 1');
  const p=timeline.project||{};
  for(const key of ['width','height','fps','durationFrames']) if(!int(p[key],1)) fail(`project.${key}`,'must be a positive integer');
  if(typeof p.id!=='string'||!p.id) fail('project.id','required');
  if(!Array.isArray(timeline.scenes)||!timeline.scenes.length) fail('scenes','nonempty array required');
  if(!Array.isArray(timeline.tracks)||!timeline.tracks.length) fail('tracks','nonempty array required');
  const scenes=Array.isArray(timeline.scenes)?timeline.scenes:[];
  const sceneIds=new Set();
  scenes.forEach((s,i)=>{
    const at=`scenes[${i}]`;
    if(!s||typeof s.id!=='string'||!s.id||sceneIds.has(s.id)) fail(`${at}.id`,'unique nonempty ID required');
    if(s?.id) sceneIds.add(s.id);
    if(!int(s?.startFrame)||!int(s?.durationFrames,1)) fail(at,'startFrame and durationFrames must be valid');
    if(int(p.durationFrames,1)&&s.startFrame+s.durationFrames>p.durationFrames) fail(at,'scene exceeds project');
    if(i===0 && s.startFrame!==0) fail(at,'first scene must begin at frame 0');
    if(i>0){
      const prev=scenes[i-1];
      const overlap=prev.startFrame+prev.durationFrames-s.startFrame;
      const tr=s.transitionIn;
      if(tr){
        if(!transitionTypes.has(tr.type)||!int(tr.overlapFrames,1)) fail(`${at}.transitionIn`,'invalid transition');
        if(tr.type==='brush'&&!(lines(tr.strokes)&&tr.thickness>0)) fail(`${at}.transitionIn`,'a brush needs strokes and a thickness');
        if(overlap!==tr.overlapFrames) fail(`${at}.transitionIn`,'overlapFrames must equal actual scene overlap');
        if(tr.overlapFrames>=Math.min(prev.durationFrames,s.durationFrames)) fail(`${at}.transitionIn`,'overlap must be shorter than both scenes');
      } else if(overlap!==0) fail(at,'scene gap or overlap requires an explicit transition');
    }
  });
  if(scenes.length && int(p.durationFrames,1) && scenes.at(-1).startFrame+scenes.at(-1).durationFrames!==p.durationFrames) fail('scenes','last scene must end at project duration');
  // Cut effects sit around a straight cut and may not reach past either shot or into each other.
  const effects=scenes.filter(s=>s?.cutEffect);
  effects.forEach(s=>{
    const i=scenes.indexOf(s),e=s.cutEffect,at=`scenes[${i}].cutEffect`;
    if(!['flash','leak','whip','zoom','object','fade'].includes(e.type)||!int(e.before,1)||!int(e.after,1)) return fail(at,'invalid effect');
    if(e.type==='object'&&!(['left','right'].includes(e.side)&&Array.isArray(e.path)&&e.path.length===e.after&&e.before===1&&e.path.every(v=>v>=0&&v<=1))) return fail(at,'needs a side and one place for every frame');
    if(i===0) return fail(at,'the first shot has no cut before it');
    if(s.transitionIn) fail(at,'use a cut effect or an overlap, not both');
    const last=scenes[i-1],used=last.cutEffect?.after||last.transitionIn?.overlapFrames||0;
    const next=scenes[i+1]?.transitionIn?.overlapFrames||0;
    if(e.before+used>last.durationFrames) fail(at,'the shot before is too short for this effect');
    if(e.after+next>s.durationFrames) fail(at,'the shot after is too short for this effect');
  });
  // The fades that open and end the film stay inside the first and last shot, clear of the joins there.
  for(const [name,s,used] of [['fadeIn',scenes[0],scenes[1]?.cutEffect?.before||scenes[1]?.transitionIn?.overlapFrames||0],['fadeOut',scenes.at(-1),scenes.at(-1)?.cutEffect?.after||scenes.at(-1)?.transitionIn?.overlapFrames||0]]){
    if(p[name]===undefined) continue;
    if(!int(p[name],1)) fail(`project.${name}`,'must be a positive whole number');
    else if(s&&p[name]+used>s.durationFrames) fail(`project.${name}`,'longer than the shot it lies on');
  }
  if(scenes.length===1&&(p.fadeIn||0)+(p.fadeOut||0)>scenes[0].durationFrames) fail('project','the two fades overlap');
  // Safety limit for people with photosensitive epilepsy.
  const flashes=effects.filter(s=>s.cutEffect.type==='flash').map(s=>s.startFrame);
  flashes.forEach((f,i)=>{if(i>=3&&f-flashes[i-3]<p.fps) fail('scenes','more than 3 full-screen flashes within one second');});
  const trackIds=new Set(),layerIds=new Set();
  // What a layer or a group is seen through. n is how many frames it lasts.
  const seenThrough=(m,at,n,where)=>{
    const need={circle:['x','y','r'],box:['x','y','width','height'],text:['x','y','fontSize'],points:[],brush:['x','y','thickness'],person:['x','y']}[m?.kind];
    if(!need) return fail(at,'unsupported mask');
    for(const k of need) if(!Number.isFinite(m[k])||(!['x','y'].includes(k)&&m[k]<=0)) fail(at,`needs ${k}`);
    if(m.kind==='text'&&!m.text?.trim()) fail(at,'needs words');
    if(m.kind==='points'&&!(m.points?.length>2)) fail(at,'needs at least three points');
    if(m.kind==='brush'&&!lines(m.strokes)) fail(at,'needs strokes');
    if(m.kind==='person'){
      if(where!=='picture') fail(at,'only a picture, a second video, a drawing or words can be seen through a person');
      if(typeof m.file!=='string'||path.basename(m.file)!==m.file||!fs.existsSync(path.join(publicDir,m.file))) fail(at,'cut-out file does not exist');
    }
    for(const [prop,keys] of Object.entries(m.keyframes||{})){
      if(prop==='draw'&&m.kind!=='brush') fail(at,'only a brush can be drawn');
      let last=-1;
      for(const k of keys){if(!int(k.frame)||k.frame<=last||k.frame>=n||!Number.isFinite(k.value)||(prop==='scale'&&k.value<0)||(k.easing&&!easings.includes(k.easing))) fail(`${at}.keyframes.${prop}`,'frame must increase and fit; value must be finite');last=k.frame;}
    }
  };
  const groups=timeline.groups||[],members=Object.fromEntries(groups.map(g=>[g?.id,[]]));
  if(new Set(groups.map(g=>g?.id)).size!==groups.length) fail('groups','every group needs its own ID');
  (Array.isArray(timeline.tracks)?timeline.tracks:[]).forEach((track,ti)=>{
    const at=`tracks[${ti}]`;
    if(!track||typeof track.id!=='string'||!track.id||trackIds.has(track.id)) fail(`${at}.id`,'unique nonempty ID required');
    if(track?.id) trackIds.add(track.id);
    if(!kinds.has(track?.kind)) fail(`${at}.kind`,'unsupported track kind');
    if(!Array.isArray(track?.layers)) {fail(`${at}.layers`,'array required');return;}
    track.layers.forEach((l,li)=>{
      const la=`${at}.layers[${li}]`;
      if(!l||typeof l.id!=='string'||!l.id||layerIds.has(l.id)) fail(`${la}.id`,'unique nonempty ID required');
      if(l?.id) layerIds.add(l.id);
      const scene=scenes.find(s=>s.id===l?.sceneId);
      if(!scene) fail(`${la}.sceneId`,'unknown scene');
      if(!int(l?.startFrame)||!int(l?.durationFrames,1)) fail(la,'invalid timing');
      if(int(l?.startFrame)&&int(l?.durationFrames,1)&&int(p.durationFrames,1)&&l.startFrame+l.durationFrames>p.durationFrames) fail(la,'layer exceeds project');
      if(l?.group!==undefined){
        if(!members[l.group]) fail(`${la}.group`,'unknown group');
        else members[l.group].push(l);
        if(['visual','audio'].includes(track.kind)||l.behind) fail(`${la}.group`,'only pictures, second videos, drawings and words above the shot can move as a group');
      }
      if(l?.mask){
        if(track.kind==='audio') fail(`${la}.mask`,'sound has no mask');
        else seenThrough(l.mask,`${la}.mask`,l.durationFrames,'picture');
        if(track.kind==='visual'&&[scene,scenes[scenes.indexOf(scene)+1]].some(s=>s?.cutEffect?.type==='object')) fail(`${la}.mask`,'a masked shot cannot touch a hidden cut');
      }
      if(l?.focus&&!(track.kind==='image'&&moving.test(l.file||''))) fail(`${la}.focus`,'only a second video has a focus');
      if(track.kind==='image'&&moving.test(l?.file||'')&&(!(l.width>0&&l.height>0)||l.strokes||l.playbackRate!==undefined)) fail(la,'a second video needs a width and height, runs at normal speed and is not painted on');
      if(l?.acrossCuts&&['visual','audio'].includes(track.kind)) fail(la,'only text, images and graphics can cross a cut');
      if(l?.z!==undefined&&(!Number.isInteger(l.z)||track.kind==='audio')) fail(la,'z must be a whole number on a picture layer');
      if(scene && !l.acrossCuts && track.kind!=='audio' && (l.startFrame<scene.startFrame||l.startFrame+l.durationFrames>scene.startFrame+scene.durationFrames)) fail(la,'non-audio layer must fit its scene');
      if(['visual','image','audio'].includes(track.kind)) {
        if(typeof l.file!=='string'||!l.file||path.basename(l.file)!==l.file) fail(`${la}.file`,'use a file name in public/');
        else {
          if(!extensions[track.kind].includes(path.extname(l.file).toLowerCase())) fail(`${la}.file`,'unsupported file type');
          if(!fs.existsSync(path.join(publicDir,l.file))) fail(`${la}.file`,'asset does not exist');
        }
      }
      if(track.kind==='text' && (typeof l.text!=='string'||!l.text)) fail(`${la}.text`,'nonempty text required');
      if(track.kind==='graphics' && !['underline','check','arrow','card','circle','paint','pen','brush','part'].includes(l.shape)) fail(`${la}.shape`,'unsupported shape');
      if((l.shape==='part')!==(l.part!==undefined)) fail(`${la}.part`,'a part has shape part and a name');
      if(l.shape==='part'){
        if(!/^[a-z][a-z0-9-]*$/.test(l.part||'')) fail(`${la}.part`,'name a part of this film');
        if(!(l.width>0&&l.height>0)) fail(la,'a part needs a width and height');
        for(const f of l.files||[]) if(path.basename(f)!==f||!fs.existsSync(path.join(publicDir,f))) fail(`${la}.files`,`${f} does not exist`);
      }
      if(['paint','brush'].includes(l.shape)&&!/^#[0-9a-f]{6}$/i.test(l.color||'')) fail(`${la}.color`,'paint needs a six digit colour');
      if((['pen','brush'].includes(l.shape)||l.strokes)&&!lines(l.strokes)) fail(`${la}.strokes`,`${l.shape||'a painted picture'} needs lists of at least two points`);
      if(track.kind==='image'&&l.strokes&&!(l.width>0&&l.height>0&&l.thickness>0)) fail(la,'a painted picture needs a width, height and thickness');
      if((l.reveal||l.path)&&track.kind!=='text') fail(la,'only words can land or follow a line');
      if(l.reveal&&l.path) fail(la,'words land or follow a line, not both');
      if(l.keyframes?.along&&!l.path) fail(la,'along needs a path');
      if(l.reveal){
        const words=(l.text||'').split(/[ \n]/).filter(Boolean),count=l.reveal.by==='words'?words.length:words.reduce((n,w)=>n+[...w].length,0);
        if(l.reveal.starts?.length!==count) fail(`${la}.reveal`,`needs ${count} times, one for each piece`);
        else if(Math.max(...l.reveal.starts)+l.reveal.length>l.durationFrames) fail(`${la}.reveal`,'the last piece lands after the text has gone');
        if(l.entrance&&l.entrance.preset!=='none') fail(la,'use a reveal or an entrance, not both');
      }
      if(l.behind&&!['text','image','graphics'].includes(track.kind)) fail(la,'only text, images and graphics can go behind a person');
      if(l.cutout!==undefined&&(track.kind!=='visual'||typeof l.cutout!=='string'||path.basename(l.cutout)!==l.cutout||!fs.existsSync(path.join(publicDir,l.cutout)))) fail(`${la}.cutout`,'cut-out file does not exist');
      if(l.backdrop&&(track.kind!=='visual'||/[.](jpe?g|png|webp)$/i.test(l.file||''))) fail(la,'only a main video can have a backdrop');
      if((l.keyframes?.tiltX||l.keyframes?.tiltY)&&(track.kind!=='visual'||[scene,scenes[scenes.indexOf(scene)+1]].some(s=>['whip','zoom'].includes(s?.cutEffect?.type)))) fail(la,'only a main picture can lean, and not beside a whip or zoom');
      if(l.sourceStartFrame!==undefined&&!int(l.sourceStartFrame)) fail(`${la}.sourceStartFrame`,'must be nonnegative integer');
      if(l.playbackRate!==undefined&&!(typeof l.playbackRate==='number'&&l.playbackRate>0)) fail(`${la}.playbackRate`,'must be positive');
      if(l.volume!==undefined&&!(typeof l.volume==='number'&&l.volume>=0&&l.volume<=2)) fail(`${la}.volume`,'must be within 0..2');
      for(const side of ['entrance','exit']) if(l[side]){
        const a=l[side];
        if(!presets.has(a.preset)||!int(a.durationFrames)) fail(`${la}.${side}`,'invalid animation preset or duration');
        if(int(l.durationFrames,1)&&a.durationFrames>l.durationFrames) fail(`${la}.${side}`,'animation longer than layer');
      }
      if((l.entrance?.durationFrames||0)+(l.exit?.durationFrames||0)>l.durationFrames) fail(la,'entrance and exit durations overlap');
      if(l.keyframes!==undefined){
        if(!l.keyframes||typeof l.keyframes!=='object'||Array.isArray(l.keyframes)) fail(`${la}.keyframes`,'object required');
        else for(const [prop,keys] of Object.entries(l.keyframes)){
          if(!properties.has(prop)) fail(`${la}.keyframes.${prop}`,'unsupported property');
          if(!Array.isArray(keys)||!keys.length){fail(`${la}.keyframes.${prop}`,'nonempty array required');continue;}
          let previous=-1;
          keys.forEach((k,ki)=>{
            if(!int(k.frame)||k.frame>=l.durationFrames||k.frame<=previous||!Number.isFinite(k.value)) fail(`${la}.keyframes.${prop}[${ki}]`,'frame must increase and fit layer; value must be finite');
            if(limits[prop]&&(k.value<limits[prop][0]||k.value>limits[prop][1])) fail(`${la}.keyframes.${prop}[${ki}]`,'outside the allowed range');
            if(k.easing&&!easings.includes(k.easing)) fail(`${la}.keyframes.${prop}[${ki}].easing`,'unsupported easing');
            previous=k.frame;
          });
        }
      }
    });
  });
  groups.forEach((g,i)=>{
    const own=members[g.id]||[],at=`groups[${i}]`;
    if(!own.length) return fail(at,'nothing belongs to it');
    const n=Math.max(...own.map(l=>l.startFrame+l.durationFrames))-Math.min(...own.map(l=>l.startFrame));
    if(g.mask) seenThrough(g.mask,`${at}.mask`,n,'group');
    for(const [prop,keys] of Object.entries(g.keyframes||{})){let last=-1;for(const k of keys){if(!int(k.frame)||k.frame<=last||k.frame>=n||!Number.isFinite(k.value)||(k.easing&&!easings.includes(k.easing))) fail(`${at}.keyframes.${prop}`,'frame must increase and fit; value must be finite');last=k.frame;}}
  });
  const visuals=timeline.tracks?.filter(t=>t.kind==='visual').flatMap(t=>t.layers)||[];
  scenes.forEach((s,i)=>{
    if(!visuals.some(l=>l.sceneId===s.id && l.startFrame<=s.startFrame && l.startFrame+l.durationFrames>=s.startFrame+s.durationFrames)) fail(`scenes[${i}]`,'requires a full-scene primary visual layer');
  });
  return errors;
}

if(require.main===module){
  const file=process.argv[2];
  if(!file){console.error('Usage: node scripts/validate-timeline.cjs <timeline.json>');process.exit(2);}
  try { const errors=validate(JSON.parse(fs.readFileSync(file,'utf8'))); if(errors.length){console.error(errors.join('\n'));process.exit(1);} console.log(`Valid timeline: ${file}`); }
  catch(e){console.error(e.message);process.exit(1);}
}
module.exports={validate};
