// What a part written for one film may use, besides React and Remotion. scripts/parts-check.cjs refuses anything else.
import React, {createContext, useContext} from 'react';
import {Easing, Freeze, Img, OffthreadVideo, interpolate, staticFile, useVideoConfig} from 'remotion';
import typefaces from '../typefaces.json';

export const Files = createContext([]);
function own(file) {
  if (!useContext(Files).includes(file)) throw new Error(`${file} is not in the files of this part`);
  return staticFile(file);
}
const fill = {position: 'absolute', left: 0, top: 0, width: '100%', height: '100%', objectFit: 'cover'};
// A photo of the job.
export function Picture({file, style}) { return <Img src={own(file)} style={{...fill, ...style}}/>; }
// A clip of the job, silent, running from second `from`. still holds the picture there.
export function Clip({file, from = 0, still = false, style}) {
  const {fps} = useVideoConfig(), at = Math.round(from * fps);
  const video = <OffthreadVideo src={own(file)} trimBefore={still ? undefined : at} muted style={{...fill, ...style}}/>;
  return still ? <Freeze frame={at}>{video}</Freeze> : video;
}
export const curve = {linear: t => t, soft: Easing.inOut(Easing.sin), out: Easing.out(Easing.cubic), in: Easing.in(Easing.cubic), inOut: Easing.inOut(Easing.cubic), over: Easing.out(Easing.back(1.4))};
// How far something is between two frames, from 0 to 1.
export const between = (frame, a, b, easing = 'inOut') => interpolate(frame, [a, b], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: curve[easing]});
// The same number for the same n in every render, from 0 to 1.
export const chance = n => { const v = Math.sin(n * 12.9898) * 43758.5453; return v - Math.floor(v); };
export const mix = (a, b, t) => a + (b - a) * t;
// The name of a typeface for fontFamily. The part lists it in fonts.
export const font = n => n === 'serif' ? 'TimelineSerif' : n === 'hindi' ? 'Nirmala UI' : typefaces[n] ? 'Timeline-' + n : {script: 'TimelineScript', heavy: 'TimelineHeavy', italic: 'TimelineItalic'}[n] || 'TimelineSans';
