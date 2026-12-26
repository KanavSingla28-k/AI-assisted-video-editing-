// Effects that sit around a straight cut. The cut itself never moves, so removing one leaves a plain cut.
// scripts/effects.py repeats this arithmetic for the storyboard. Change both together.
import React, {useCallback, useEffect, useRef} from 'react';
import {AbsoluteFill, Img, OffthreadVideo, useCurrentFrame, useVideoConfig} from 'remotion';

const lerp = (a, b, t) => a + (b - a) * t;

// Where the picture is at time t, counted in frames from the cut. aim is the spot in the picture that lands on pos.
export function place(e, t) {
  const out = t < 0 || Object.is(t, -0);
  const p = out ? Math.min(1, Math.max(0, (t + e.before) / e.before)) : Math.min(1, Math.max(0, 1 - t / e.after));
  const k = Math.pow(p, e.snap);
  if (e.type === 'whip') {
    // The camera turns one way, so the picture leaves the other way.
    const [dx, dy] = {right: [-1, 0], left: [1, 0], down: [0, -1], up: [0, 1]}[e.direction];
    const d = (out ? 1 : -1) * e.distance * k;
    return {aim: [0.5, 0.5], pos: [0.5 + dx * d, 0.5 + dy * d], scale: 1};
  }
  // The first subject travels to where the second one waits, so the eye does not have to jump at the cut.
  // The second picture starts only slightly small: any smaller and its mirrored edges become recognisable.
  if (out) return {aim: e.aimOut, pos: [lerp(e.aimOut[0], e.aimIn[0], k), lerp(e.aimOut[1], e.aimIn[1], k)], scale: Math.pow(e.scale, k)};
  return {aim: e.aimIn, pos: e.aimIn, scale: Math.pow(e.scale, -0.2 * k)};
}

const VERT = `#version 300 es
in vec2 p; out vec2 uv; void main(){uv=vec2(p.x*.5+.5,.5-p.y*.5);gl_Position=vec4(p,0.,1.);}`;
// The shutter stays open while the picture moves: average many positions, in roughly linear light.
const FRAG = `#version 300 es
precision highp float; in vec2 uv; out vec4 c; uniform sampler2D s; uniform vec2 aim,a,b,size; uniform float za,zb;
const int N=64;
vec2 at(float k){return aim+(uv-mix(a,b,k))/mix(za,zb,k);}
void main(){
  float step_=length((at(1.)-at(0.))*size)/float(N);
  float lod=max(0.,log2(max(step_,1./min(za,zb))));
  vec3 sum=vec3(0.);
  for(int i=0;i<N;i++)sum+=pow(textureLod(s,at((float(i)+.5)/float(N)),lod).rgb,vec3(2.2));
  c=vec4(pow(sum/float(N),vec3(1./2.2)),1.);
}`;

function setup(canvas) {
  const gl = canvas.getContext('webgl2', {preserveDrawingBuffer: true, antialias: false, alpha: false});
  if (!gl) throw new Error('This browser cannot draw the whip pan or zoom-through');
  const prog = gl.createProgram();
  for (const [type, text] of [[gl.VERTEX_SHADER, VERT], [gl.FRAGMENT_SHADER, FRAG]]) {
    const s = gl.createShader(type);
    gl.shaderSource(s, text);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
    gl.attachShader(prog, s);
  }
  gl.linkProgram(prog);
  gl.useProgram(prog);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  const at = gl.getAttribLocation(prog, 'p');
  gl.enableVertexAttribArray(at);
  gl.vertexAttribPointer(at, 2, gl.FLOAT, false, 0, 0);
  gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
  // Mirrored edges: a moving picture never shows an empty border.
  for (const k of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, k, gl.MIRRORED_REPEAT);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
  return {gl, u: n => gl.getUniformLocation(prog, n)};
}

// view is what the ordinary layer would show at this frame: x, y, scale, rotate, fit and filter.
export function Moving({layer, effect, time, view, background}) {
  const {width, height} = useVideoConfig();
  const canvas = useRef(null), tools = useRef(null), flat = useRef(null);
  // Give graphics memory back at once. Browsers free it late, and a long render can run out.
  useEffect(() => () => {
    tools.current?.gl.getExtension('WEBGL_lose_context')?.loseContext();
    if (flat.current) flat.current.width = flat.current.height = 0;
    tools.current = flat.current = null;
  }, []);
  const key = JSON.stringify([effect, time, view]);
  const draw = useCallback(img => {
    const page = flat.current || (flat.current = document.createElement('canvas'));
    page.width = width;
    page.height = height;
    const ctx = page.getContext('2d');
    ctx.fillStyle = background;
    ctx.fillRect(0, 0, width, height);
    ctx.imageSmoothingQuality = 'high';
    ctx.globalAlpha = view.opacity;
    if (view.filter !== 'none') ctx.filter = view.filter;
    ctx.translate(width / 2 + view.x, height / 2 + view.y);
    ctx.scale(view.scale, view.scale);
    ctx.rotate(view.rotate * Math.PI / 180);
    const w = img.naturalWidth || img.videoWidth || img.width, h = img.naturalHeight || img.videoHeight || img.height;
    const fit = Math[view.fit === 'contain' ? 'min' : 'max'](width / w, height / h);
    ctx.beginPath();
    ctx.rect(-width / 2, -height / 2, width, height);
    ctx.clip();
    ctx.drawImage(img, -w * fit / 2, -h * fit / 2, w * fit, h * fit);
    const {gl, u} = tools.current || (tools.current = setup(canvas.current));
    gl.viewport(0, 0, width, height);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, page);
    gl.generateMipmap(gl.TEXTURE_2D);
    // Keep the open shutter on this side of the cut.
    const end = time < 0 ? Math.min(-0, time + effect.blur) : Math.min(effect.after, time + effect.blur);
    const p = place(effect, time), q = place(effect, end === 0 ? -0 : end);
    gl.uniform2f(u('aim'), ...p.aim);
    gl.uniform2f(u('a'), ...p.pos);
    gl.uniform2f(u('b'), ...q.pos);
    gl.uniform1f(u('za'), p.scale);
    gl.uniform1f(u('zb'), q.scale);
    gl.uniform2f(u('size'), width, height);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }, [key, width, height, background]);
  const hidden = {position: 'absolute', opacity: 0, width: '100%', height: '100%'};
  return <AbsoluteFill>
    <canvas ref={canvas} width={width} height={height} style={{position: 'absolute', width: '100%', height: '100%'}}/>
    {view.still ? <Img src={view.src} onImageFrame={draw} style={hidden}/>
      : <OffthreadVideo src={view.src} trimBefore={layer.sourceStartFrame || 0} playbackRate={layer.playbackRate || 1} muted onVideoFrame={draw} style={hidden}/>}
  </AbsoluteFill>;
}

// 0 at the edges of the effect, 1 at the cut.
export function flashAt(e, k) {
  return k < 0 ? Math.pow((k + e.before + 1) / (e.before + 1), 2) : Math.pow(Math.max(0, 1 - k / e.after), 2);
}

// How much of the picture is left k frames from the cut of a fade. The frames beside the cut are black.
const lit = (e, k) => Math.min(1, Math.max(0, k < 0 ? (-k - 1) / e.before : k / e.after));

// The fade that opens or ends the film. Words lie above it, so they can stand on black.
export function Black({project}) {
  const f = useCurrentFrame(), {fadeIn, fadeOut, durationFrames} = project;
  const left = Math.min(1, fadeIn ? f / fadeIn : 1, fadeOut ? (durationFrames - 1 - f) / fadeOut : 1);
  return left < 1 ? <AbsoluteFill style={{background: '#000', opacity: 1 - left}}/> : null;
}

const chance = n => { const v = Math.sin(n * 12.9898) * 43758.5453; return v - Math.floor(v); };

// Three soft pools of light that sweep in from the bright side, over an even wash that hides the cut itself.
export function pools(e, k) {
  const amount = Math.pow(Math.cos(Math.PI / 2 * Math.min(1, Math.abs(k < 0 ? k / (e.before + 1) : k / e.after))), 2);
  const run = (k + e.before) / (e.before + e.after);
  return {amount: amount * e.strength, spots: [0, 1, 2].map(i => {
    const along = lerp(-0.35, 1.15, run) + (chance(e.seed + i) - 0.5) * 0.35, across = lerp(0.15, 0.85, chance(e.seed + 10 + i));
    const [x, y] = {left: [along, across], right: [1 - along, across], top: [across, along], bottom: [across, 1 - along]}[e.side];
    return {x, y, size: lerp(0.95, 1.4, chance(e.seed + 20 + i)), colour: i === 1 ? e.color2 : e.color};
  })};
}

export function Light({effect}) {
  const {width, height} = useVideoConfig();
  const k = useCurrentFrame() - effect.before;
  if (effect.type === 'fade') return <AbsoluteFill style={{background: '#000', opacity: 1 - lit(effect, k)}}/>;
  if (effect.type === 'flash') return <AbsoluteFill style={{background: effect.color, opacity: effect.level * flashAt(effect, k)}}/>;
  const {amount, spots} = pools(effect, k);
  const big = Math.max(width, height);
  return <AbsoluteFill style={{mixBlendMode: 'screen', opacity: amount, isolation: 'isolate', overflow: 'hidden'}}>
    <AbsoluteFill style={{background: effect.color, opacity: 0.62}}/>
    {spots.map((s, i) => <div key={i} style={{position: 'absolute', mixBlendMode: 'screen', left: s.x * width - s.size * big / 2, top: s.y * height - s.size * big / 2, width: s.size * big, height: s.size * big,
      background: `radial-gradient(closest-side, ${s.colour} 0%, ${s.colour}d8 22%, ${s.colour}80 45%, ${s.colour}30 70%, ${s.colour}00 100%)`}}/>)}
  </AbsoluteFill>;
}
