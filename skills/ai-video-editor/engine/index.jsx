import React from 'react';
import {AbsoluteFill, Audio, Composition, Easing, Img, OffthreadVideo, Sequence, interpolate, registerRoot, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {getInputProps} from 'remotion';
import fallback from '../examples/diary.json';
import {Black,Light,Moving,flashAt} from './effects.jsx';
const timeline=getInputProps().timeline || fallback;

const clamp={extrapolateLeft:'clamp',extrapolateRight:'clamp'};
const ratio=(f,n)=>n<=0?1:Math.max(0,Math.min(1,f/n));
const ease={linear:Easing.linear,easeIn:Easing.in(Easing.cubic),easeOut:Easing.out(Easing.cubic),easeInOut:Easing.inOut(Easing.cubic),
  // Chosen per movement. overshoot passes its target and comes back, so use it only when the movement should feel springy.
  soft:Easing.inOut(Easing.sin),snapIn:Easing.in(Easing.exp),snapOut:Easing.out(Easing.exp),overshoot:Easing.out(Easing.back(1.4))};
// Measured on 53 professional films by Motionmaxxing (Apache 2.0): a gentle landing, a gentle start, and a slow lean past the mark and back.
const swing=t=>1-Math.exp(-2.67*t)*(Math.cos(4.36*t)+2.67/4.36*Math.sin(4.36*t));
Object.assign(ease,{glide:t=>1-Math.pow(1-t,1.7),gentleIn:t=>Math.pow(t,2.07),lean:t=>swing(t)/swing(1)});
const looks={blur:v=>`blur(${v}px)`,brightness:v=>`brightness(${v})`,contrast:v=>`contrast(${v})`,saturate:v=>`saturate(${v})`};
// The layer's fixed filter first, then its moving ones. Unchanged when nothing moves.
function look(layer,frame,extra=[]){
  const k=layer.keyframes||{};
  const moving=Object.keys(looks).filter(n=>k[n]).map(n=>looks[n](valueAt(k[n],frame,1)));
  return [layer.filter,...moving,...extra].filter(v=>v&&v!=='none').join(' ')||'none';
}
// The cut effect touching this shot at this frame, and the time to its cut.
function nearCut(scene,at){
  const i=timeline.scenes.indexOf(scene);
  for(const s of [scene,timeline.scenes[i+1]]){
    const e=s?.cutEffect,t=at-(s?.startFrame||0);
    if(e&&t>=-e.before&&t<e.after)return {e,t};
  }
  return null;
}

function valueAt(keys,frame,defaultValue){
  if(!keys?.length)return defaultValue;
  if(frame<=keys[0].frame)return keys[0].value;
  if(frame>=keys.at(-1).frame)return keys.at(-1).value;
  for(let i=1;i<keys.length;i++)if(frame<=keys[i].frame){
    const a=keys[i-1],b=keys[i];
    return interpolate(frame,[a.frame,b.frame],[a.value,b.value],{...clamp,easing:ease[b.easing||'linear']});
  }
  return defaultValue;
}

function anim(a,frame,duration,fps,isExit=false){
  if(!a||a.preset==='none')return {opacity:1,x:0,y:0,scale:1,draw:1};
  const t=isExit?duration-1-frame:frame;
  const progress=a.preset==='pop'&&!isExit?Math.max(0,spring({frame:t,fps,config:{damping:12,stiffness:190}})):ratio(t,a.durationFrames);
  const eased=a.preset==='pop'?progress:Easing.out(Easing.cubic)(progress);
  return {opacity:['fade','slideUp','slideLeft','pop','swish','flick'].includes(a.preset)?Math.min(1,progress):a.preset==='rise'?Math.min(1,3*progress):1,
    // A swish flies in from the left and out to the right, blurred while it is fast.
    // A flick is a short one for single words: in from the right, out to the left. A rise comes up from behind somebody and settles.
    blur:a.preset==='swish'?16*(1-eased):a.preset==='flick'?10*(1-eased):0,
    x:a.preset==='slideLeft'?80*(1-eased):a.preset==='swish'?(isExit?420:-420)*(1-eased):a.preset==='flick'?(isExit?-150:150)*(1-eased):0,
    y:a.preset==='slideUp'?95*(1-eased):a.preset==='rise'?190*(1-ease.overshoot(progress)):0,
    scale:a.preset==='pop'?.65+.35*progress:a.preset==='rise'?.8+.2*ease.overshoot(progress):1,draw:a.preset==='draw'?progress:1};
}

// Same numbers as chance(), paint and pen in scripts/storyboard.py, so the storyboard shows the same brush marks.
const chance=n=>{const v=Math.sin(n*12.9898)*43758.5453;return v-Math.floor(v);};
const mix=(hex,to,amount)=>'#'+[1,3,5].map(i=>Math.round(parseInt(hex.slice(i,i+2),16)*(1-amount)+to*amount).toString(16).padStart(2,'0')).join('');
// A block of colour laid down by a wide brush, one sweep after another.
function Paint({w,h,color,draw}){
  const rows=Math.max(2,Math.round(h/90)),hairs=12,gap=h/rows/hairs,out=[];
  for(let r=0;r<rows;r++)for(let b=0;b<hairs;b++){
    const n=r*hairs+b+1,reach=Math.max(0,Math.min(1,(draw*rows-r)*1.15-.15*chance(n+500)));
    if(reach<=0)continue;
    const a=w*.05*chance(n),z=w-w*.05*chance(n+100),y=(b+.5)*gap+r*h/rows,tone=chance(n+200);
    const from=r%2?z:a,to=from+(r%2?a-z:z-a)*reach;
    out.push(<line key={n} x1={from} x2={to} y1={y+(from-a)*.012} y2={y+(to-a)*.012} stroke={tone<.25?mix(color,0,.06):tone>.75?mix(color,255,.2):color} strokeWidth={gap*1.9} strokeLinecap="round"/>);
  }
  return <svg width={w} height={h} style={{overflow:'visible'}}>{out}</svg>;
}
// Lines written in order, as by a hand. strokes holds lists of points inside the layer's box.
function Pen({layer,w,h,color,draw}){
  const step=(a,b)=>Math.hypot(b[0]-a[0],b[1]-a[1]);
  let left=draw*layer.strokes.reduce((sum,s)=>sum+s.slice(1).reduce((n,p,i)=>n+step(s[i],p),0),0);
  const d=[];
  for(const s of layer.strokes){
    if(left<=0)break;
    d.push(`M ${s[0]}`);
    for(let i=1;i<s.length&&left>0;i++){
      const n=step(s[i-1],s[i]),part=n?Math.min(1,left/n):0;
      d.push(`L ${s[i-1][0]+(s[i][0]-s[i-1][0])*part} ${s[i-1][1]+(s[i][1]-s[i-1][1])*part}`);
      left-=n;
    }
  }
  return <svg width={w} height={h} style={{overflow:'visible'}}><path d={d.join(' ')} fill="none" stroke={color} strokeWidth={layer.thickness||14} strokeLinecap="round" strokeLinejoin="round"/></svg>;
}

function Graphic({layer,draw}){
  const w=layer.width||200,h=layer.height||100,color=layer.color||'#f4d286';
  if(layer.shape==='paint')return <Paint w={w} h={h} color={color} draw={draw}/>;
  if(layer.shape==='pen')return <Pen layer={layer} w={w} h={h} color={color} draw={draw}/>;
  if(layer.shape==='card')return <div style={{width:w,height:h,background:layer.background||'#27332e',border:`3px solid ${color}`,borderRadius:24,boxShadow:'0 20px 45px #0008'}}/>;
  if(layer.shape==='circle')return <div style={{width:w,height:h,border:`8px solid ${color}`,borderRadius:'50%'}}/>;
  const paths={underline:`M 5 ${h/2} L ${w-5} ${h/2}`,check:`M 10 ${h*.55} L ${w*.38} ${h-10} L ${w-10} 10`,arrow:`M 10 ${h-10} L ${w-15} 15 M ${w*.53} 15 L ${w-15} 15 L ${w-15} ${h*.5}`};
  return <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`}><path d={paths[layer.shape]} fill="none" stroke={color} strokeWidth={layer.shape==='underline'?8:12} strokeLinecap="round" strokeLinejoin="round" pathLength="1" strokeDasharray="1" strokeDashoffset={1-draw}/></svg>;
}

// Fonts beyond the usual two are loaded only when a film uses them.
const extra={script:['TimelineScript','SCRIPTBL.TTF'],heavy:['TimelineHeavy','impact.ttf'],italic:['TimelineItalic','georgiai.ttf']};
const used=Object.keys(extra).filter(n=>timeline.tracks.some(t=>t.kind==='text'&&t.layers.some(l=>l.font===n)));
function VisualLayer({layer,kind,scene}){
  const frame=useCurrentFrame();
  const {fps}=useVideoConfig();
  const en=anim(layer.entrance,frame,layer.durationFrames,fps);
  const ex=anim(layer.exit,frame,layer.durationFrames,fps,true);
  const k=layer.keyframes||{};
  const x=valueAt(k.x,frame,layer.x||0)+en.x+ex.x;
  const y=valueAt(k.y,frame,layer.y||0)+en.y+ex.y;
  const scale=valueAt(k.scale,frame,1)*en.scale*ex.scale;
  const rotate=valueAt(k.rotate,frame,0);
  let opacity=valueAt(k.opacity,frame,layer.opacity??1)*en.opacity*ex.opacity;
  if(kind==='visual'&&scene?.transitionIn){
    const progress=ratio(frame,scene.transitionIn.overlapFrames);
    if(scene.transitionIn.type==='dissolve')opacity*=progress;
  }
  const full=kind==='visual';
  const near=full&&scene?nearCut(scene,layer.startFrame+frame):null;
  const lift=near?.e.type==='flash'?[`brightness(${1+near.e.gain*flashAt(near.e,near.t)})`]:[];
  const filter=look(layer,frame,lift);
  if(near&&['whip','zoom'].includes(near.e.type))return <Moving layer={layer} effect={near.e} time={near.t} background={timeline.project.background||'#14140f'}
    view={{x,y,scale,rotate,opacity,filter,fit:layer.objectFit||'cover',src:staticFile(layer.file),still:/[.](jpe?g|png|webp)$/i.test(layer.file)}}/>;
  // A blurred picture fades at its own edge, so enlarge it just enough to push that edge out of view.
  const soft=full&&k.blur?valueAt(k.blur,frame,0):0;
  const cover=soft?{transform:`scale(${1+5*soft/Math.min(timeline.project.width,timeline.project.height)})`}:{};
  // Leaning the picture back or sideways in space. Seen from 1.5 widths away, around the middle of the frame.
  const leaning=full&&(k.tiltX||k.tiltY);
  const space=leaning?`perspective(${1.5*timeline.project.width}px) translate(${x}px,${y}px) rotateX(${valueAt(k.tiltX,frame,0)}deg) rotateY(${valueAt(k.tiltY,frame,0)}deg) scale(${scale}) rotate(${rotate}deg)`:null;
  const style={position:'absolute',left:full?0:x,top:full?0:y,width:full?'100%':layer.width||'auto',height:full?'100%':layer.height||'auto',opacity,
    transform:space||(full?`translate(${x}px,${y}px) scale(${scale}) rotate(${rotate}deg)`:`scale(${scale}) rotate(${rotate}deg)`),transformOrigin:'center center'};
  if(kind==='visual' && /[.](jpe?g|png|webp)$/i.test(layer.file))
    return <div style={{...style,overflow:'hidden'}}><Img src={staticFile(layer.file)}
      style={{width:'100%',height:'100%',objectFit:layer.objectFit||'cover',filter,...cover}}/></div>;
  if(kind==='visual'&&layer.cutoutOnly)return <div style={{...style,overflow:'hidden'}}><OffthreadVideo transparent src={staticFile(layer.cutout)} muted style={{width:'100%',height:'100%',objectFit:layer.objectFit||'cover',filter,...cover}}/></div>;
  if(kind==='visual'){
    const clip=(filter,extra)=><OffthreadVideo src={staticFile(layer.file)} trimBefore={layer.sourceStartFrame||0} playbackRate={layer.playbackRate||1} muted style={{width:'100%',height:'100%',objectFit:layer.objectFit||'cover',filter,...extra}}/>;
    const sheet=<div style={{...style,overflow:'hidden',...(layer.backdrop?{borderRadius:24,boxShadow:'0 40px 90px #000c'}:{})}}>{clip(filter,cover)}</div>;
    // The same clip, blurred and dark, behind a picture that floats in space.
    return layer.backdrop?<><div style={{position:'absolute',inset:0,overflow:'hidden',opacity}}>{clip(`${filter==='none'?'':filter} blur(40px) brightness(.5)`,{transform:'scale(1.2)'})}</div>{sheet}</>:sheet;
  }
  const rush=(en.blur||0)+(ex.blur||0);
  if(filter!=='none'||rush)style.filter=`${filter==='none'?'':filter} ${rush?`blur(${rush}px)`:''}`.trim();
  if(kind==='image')return <div style={style}><Img src={staticFile(layer.file)} style={{width:'100%',height:'100%',objectFit:layer.objectFit||'cover',borderRadius:layer.radius||0,boxShadow:layer.shadow?'0 16px 36px #0009':undefined}}/></div>;
  if(kind==='text')return <div style={{...style,fontFamily:layer.font==='serif'?'TimelineSerif':layer.font==='hindi'?'Nirmala UI':extra[layer.font]?.[0]||'TimelineSans',fontSize:layer.fontSize||60,fontWeight:(layer.font==='serif'||extra[layer.font])?400:700,lineHeight:1.1,letterSpacing:layer.letterSpacing||0,color:layer.color||'#fff',textShadow:layer.shadow===false?'none':'0 4px 18px #000b',whiteSpace:'pre-line',textAlign:layer.align||'left',...(layer.outline?{WebkitTextStroke:`${2*layer.outline}px #000`,paintOrder:'stroke fill',strokeLinejoin:'round'}:{})}}>{layer.text}</div>;
  return <div style={style}><Graphic layer={layer} draw={en.draw*ex.draw}/></div>;
}

// The edge of a wipe belongs to the film frame, so it stays upright and on time when the picture itself is turned or closer.
function Wipe({frames,children}){
  return <div style={{position:'absolute',inset:0,clipPath:`inset(0 ${100*(1-ratio(useCurrentFrame(),frames))}% 0 0)`}}>{children}</div>;
}

function AudioLayer({layer}){
  return <Audio src={staticFile(layer.file)} trimBefore={layer.sourceStartFrame||0} playbackRate={layer.playbackRate||1} volume={f=>{
    const base=valueAt(layer.keyframes?.volume,f,layer.volume??1);
    const intro=layer.entrance?.durationFrames?ratio(f,layer.entrance.durationFrames):1;
    const outro=layer.exit?.durationFrames?ratio(layer.durationFrames-1-f,layer.exit.durationFrames):1;
    return base*intro*outro;
  }}/>;
}

// Bottom to top. Tracks keep their listed order unless a layer asks for another height with z.
function stack(){
  const items=timeline.tracks.flatMap((track,i)=>track.layers.map(layer=>({track,layer,z:layer.z||0,i})));
  const top=Math.max(...timeline.tracks.map((t,i)=>t.kind==='visual'?i:-1));
  // The person of a shot is drawn a second time, above whatever goes behind them and below everything else.
  timeline.tracks.forEach((track,i)=>{
    if(track.kind==='visual')for(const layer of track.layers)if(layer.cutout)items.push({track,layer:{...layer,id:layer.id+'-person',cutoutOnly:true,backdrop:undefined},z:0,i:top+.3});
  });
  for(const item of items)if(item.layer?.behind){item.i=top+.2;item.z=0;}
  // Behind something passing by, the shot before carries on until it has been uncovered.
  timeline.scenes.forEach((s,n)=>{
    if(s.cutEffect?.type!=='object')return;
    const track=timeline.tracks.find(t=>t.kind==='visual'),last=track.layers.find(l=>l.sceneId===timeline.scenes[n-1].id);
    const held=Object.fromEntries(Object.entries(last.keyframes||{}).map(([k,v])=>[k,[{frame:0,value:v.at(-1).value}]]));
    items.push({hide:s.cutEffect,layer:{...last,id:last.id+'-on',cutout:undefined,startFrame:s.startFrame,durationFrames:s.cutEffect.after,sourceStartFrame:(last.sourceStartFrame||0)+last.durationFrames,entrance:undefined,exit:undefined,keyframes:held},z:0,i:top+.1});
  });
  for(const s of timeline.scenes)if(['flash','leak','fade'].includes(s.cutEffect?.type))items.push({effect:s.cutEffect,cut:s.startFrame,z:0,i:top+.5});
  if(timeline.project.fadeIn||timeline.project.fadeOut)items.push({black:true,z:0,i:top+.6});
  return items.sort((a,b)=>a.z-b.z||a.i-b.i);
}

// The next shot shows where the passing thing has been. The edge lies along its middle, so the thing itself hides it.
function Passing({effect,layer}){
  const at=effect.path[Math.min(effect.path.length-1,useCurrentFrame())]*100,[a,b]=effect.side==='right'?['transparent','#000']:['#000','transparent'];
  const mask=`linear-gradient(to right,${a} ${at-1.5}%,${b} ${at+1.5}%)`;
  return <div style={{position:'absolute',inset:0,maskImage:mask,WebkitMaskImage:mask}}><VisualLayer layer={layer} kind="visual" scene={null}/></div>;
}

function Timeline(){
  return <AbsoluteFill style={{background:timeline.project.background||'#14140f',overflow:'hidden'}}>
    <style>{`@font-face{font-family:TimelineSerif;src:url('${staticFile('fonts/georgia.ttf')}')}@font-face{font-family:TimelineSans;src:url('${staticFile('fonts/arialbd.ttf')}');font-weight:700}${used.map(n=>`@font-face{font-family:${extra[n][0]};src:url('${staticFile('fonts/'+extra[n][1])}')}`).join('')}`}</style>
    {stack().map(({track,layer,cut,effect,hide,black})=>{
      if(black)return <Black key="black" project={timeline.project}/>;
      if(hide)return <Sequence key={layer.id} from={layer.startFrame} durationInFrames={layer.durationFrames} layout="none"><Passing effect={hide} layer={layer}/></Sequence>;
      if(effect)return <Sequence key={'cut-'+cut} from={cut-effect.before} durationInFrames={effect.before+effect.after} layout="none"><Light effect={effect}/></Sequence>;
      const scene=timeline.scenes.find(s=>s.id===layer.sceneId);
      const shown=track.kind==='audio'?<AudioLayer layer={layer}/>:<VisualLayer layer={layer} kind={track.kind} scene={scene}/>;
      return <Sequence key={layer.id} from={layer.startFrame} durationInFrames={layer.durationFrames} layout="none">
        {track.kind==='visual'&&scene?.transitionIn?.type==='wipe'?<Wipe frames={scene.transitionIn.overlapFrames}>{shown}</Wipe>:shown}
      </Sequence>;
    })}
  </AbsoluteFill>;
}

registerRoot(()=><Composition id="TimelineVideo" component={Timeline} width={timeline.project.width} height={timeline.project.height} fps={timeline.project.fps} durationInFrames={timeline.project.durationFrames}/>);
