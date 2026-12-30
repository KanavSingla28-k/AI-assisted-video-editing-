// What a layer is seen through: a shape, words, brush strokes or a person. Places are in film pixels, not in the layer's own box.
import React, {useCallback, useEffect, useRef} from 'react';
import {OffthreadVideo, staticFile, useCurrentFrame, useDelayRender} from 'remotion';

// How the mask itself moves: x and y are added to its place, scale and rotate turn around its middle.
export function motionOf(mask, frame, valueAt) {
  const k = mask.keyframes || {};
  return {x: valueAt(k.x, frame, 0), y: valueAt(k.y, frame, 0), scale: valueAt(k.scale, frame, 1), rotate: valueAt(k.rotate, frame, 0), draw: valueAt(k.draw, frame, 1)};
}
const middle = m => m.pivot ? m.pivot : m.points ? [0, 1].map(i => m.points.reduce((n, p) => n + p[i], 0) / m.points.length) : [m.x, m.y];

function Shape({mask, paint, face, Hairs, draw}) {
  const {kind, x, y} = mask;
  if (kind === 'circle') return <circle cx={x} cy={y} r={mask.r} fill={paint}/>;
  if (kind === 'box') return <rect x={x - mask.width / 2} y={y - mask.height / 2} width={mask.width} height={mask.height} rx={mask.radius || 0} fill={paint}/>;
  if (kind === 'points') return <path d={'M ' + mask.points.map(p => p.join(' ')).join(' L ') + ' Z'} fill={paint}/>;
  if (kind === 'brush') return <g style={paint === '#000' ? {filter: 'invert(1)'} : undefined}><Hairs strokes={mask.strokes} thickness={mask.thickness} seed={mask.seed} draw={draw / .85}/>{draw > .8 && mask.whole ? <rect x="-5000" y="-5000" width="12000" height="12000" fill="#fff" opacity={Math.min(1, (draw - .8) / .2)}/> : null}</g>;
  const rows = mask.text.split('\n'), size = mask.fontSize;
  return <text fill={paint} textAnchor="middle" style={{...face(mask.font), fontSize: size, letterSpacing: mask.letterSpacing || 0}}>{rows.map((r, i) => <tspan key={i} x={x} y={y + size * (.35 + 1.0 * (i - (rows.length - 1) / 2))}>{r}</tspan>)}</text>;
}

// The person of a shot, frame by frame, as the place where the layer is seen. view is how the shot below lies in the frame.
function Person({mask, id, view, width, height, move, children}) {
  const box = useRef(null), {delayRender, continueRender} = useDelayRender(), open = useRef(new Set());
  useEffect(() => () => { for (const h of open.current) continueRender(h); open.current.clear(); }, [continueRender]);
  // The same function for every frame: a new one would make the video fetch its picture again.
  const now = useRef(null);
  now.current = {view, move, mask};
  const take = useCallback(img => {
    const {view, move, mask} = now.current;
    const wait = delayRender(`The person of ${id}`);
    open.current.add(wait);
    const done = () => { if (open.current.delete(wait)) continueRender(wait); };
    const page = document.createElement('canvas');
    page.width = width; page.height = height;
    const c = page.getContext('2d'), [px, py] = middle(mask);
    if (mask.invert) { c.fillStyle = '#000'; c.fillRect(0, 0, width, height); c.globalCompositeOperation = 'destination-out'; }
    if (mask.feather) c.filter = `blur(${mask.feather}px)`;
    c.imageSmoothingQuality = 'high';
    c.translate(px + move.x, py + move.y); c.rotate(move.rotate * Math.PI / 180); c.scale(move.scale, move.scale); c.translate(-px, -py);
    c.translate(width / 2 + view.x, height / 2 + view.y); c.scale(view.scale, view.scale); c.rotate(view.rotate * Math.PI / 180);
    const w = img.naturalWidth || img.width, h = img.naturalHeight || img.height, fit = Math[view.fit === 'contain' ? 'min' : 'max'](width / w, height / h);
    c.drawImage(img, -w * fit / 2, -h * fit / 2, w * fit, h * fit);
    const url = page.toDataURL('image/png'), ready = new Image();
    ready.src = url;
    ready.decode().then(() => {
      if (box.current) box.current.style.webkitMaskImage = box.current.style.maskImage = `url(${url})`;
      requestAnimationFrame(() => requestAnimationFrame(done));
    }, done);
  }, [width, height, id, delayRender, continueRender]);
  return <><div ref={box} style={{position: 'absolute', inset: 0, maskSize: '100% 100%', WebkitMaskSize: '100% 100%', maskMode: 'alpha'}}>{children}</div>
    <OffthreadVideo transparent src={staticFile(mask.file)} trimBefore={mask.offset || 0} muted onVideoFrame={take} style={{position: 'absolute', width: 1, height: 1, opacity: 0}}/></>;
}

export function Masked({mask, id, project, valueAt, face, Hairs, view, children}) {
  const frame = useCurrentFrame(), {width, height} = project, move = motionOf(mask, frame, valueAt);
  if (mask.kind === 'person') return <Person mask={mask} id={id} view={view(frame)} width={width} height={height} move={move}>{children}</Person>;
  const [px, py] = middle(mask), name = 'mask-' + id, soft = 'soft-' + id;
  return <><svg width={width} height={height} style={{position: 'absolute', left: 0, top: 0, pointerEvents: 'none'}}><defs>
    {mask.feather ? <filter id={soft} filterUnits="userSpaceOnUse" x={-width} y={-height} width={3 * width} height={3 * height}><feGaussianBlur stdDeviation={mask.feather}/></filter> : null}
    <mask id={name} maskUnits="userSpaceOnUse" x="0" y="0" width={width} height={height} style={{maskType: 'luminance'}}>
      <rect width={width} height={height} fill={mask.invert ? '#fff' : '#000'}/>
      <g filter={mask.feather ? `url(#${soft})` : undefined}><g transform={`translate(${px + move.x} ${py + move.y}) rotate(${move.rotate}) scale(${move.scale}) translate(${-px} ${-py})`}><Shape mask={mask} paint={mask.invert ? '#000' : '#fff'} face={face} Hairs={Hairs} draw={move.draw}/></g></g>
    </mask></defs></svg>
    <div style={{position: 'absolute', inset: 0, mask: `url(#${name})`, WebkitMask: `url(#${name})`}}>{children}</div></>;
}

// Layers that move as one. A mask on a group stays where it is while the group moves behind it.
export function Grouped({group, start, project, valueAt, tools, children}) {
  const frame = useCurrentFrame() - start, k = group.keyframes || {}, [ox, oy] = group.origin || [project.width / 2, project.height / 2];
  const inside = <div style={{position: 'absolute', inset: 0, opacity: valueAt(k.opacity, frame, 1), transformOrigin: `${ox}px ${oy}px`,
    transform: `translate(${valueAt(k.x, frame, 0)}px,${valueAt(k.y, frame, 0)}px) scale(${valueAt(k.scale, frame, 1)}) rotate(${valueAt(k.rotate, frame, 0)}deg)`}}>{children}</div>;
  return group.mask ? <Masked mask={group.mask} id={'group-' + group.id} project={project} valueAt={(keys, f, d) => valueAt(keys, f - start, d)} {...tools}>{inside}</Masked> : inside;
}
