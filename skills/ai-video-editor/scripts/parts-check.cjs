// Reads a part and says where it leaves its limits: only React, Remotion and the engine's helpers, no network, no other
// files, nothing that can differ between two renders. It catches mistakes. It is not a wall against somebody's bad intent,
// so parts are only written here and never downloaded.   node scripts/parts-check.cjs part.jsx [allowed file names as JSON]
const fs = require('fs'), path = require('path');
const from = m => require(require.resolve(m, {paths: [process.env.NODE_PATH, path.resolve(__dirname, '..')].filter(Boolean)}));

const MAY = {
  react: ['default', 'Fragment', 'useMemo'],
  remotion: ['AbsoluteFill', 'Easing', 'Sequence', 'interpolate', 'interpolateColors', 'random', 'spring', 'useCurrentFrame', 'useVideoConfig'],
  'film-helpers': ['Picture', 'Clip', 'curve', 'between', 'chance', 'mix', 'font'],
};
const GLOBALS = new Set(['undefined', 'NaN', 'Infinity', 'Math', 'Array', 'Object', 'Number', 'String', 'Boolean', 'JSON', 'Map', 'Set', 'Error', 'parseInt', 'parseFloat', 'isNaN', 'isFinite']);
const TAGS = new Set(['iframe', 'script', 'img', 'image', 'video', 'audio', 'source', 'object', 'embed', 'link', 'style', 'canvas', 'animate', 'animateTransform', 'animateMotion', 'set', 'use', 'feImage']);
const MOVES = /^(animation|transition)/;
const OUT = /(https?:|wss?:|file:|data:|blob:|^\/\/|@import|url\(\s*['"]?(?!#))/i;

function check(source, files = []) {
  const bad = [], say = m => { if (!bad.includes(m)) bad.push(m); };
  let tree;
  try {
    const {code} = from('esbuild').transformSync(source, {loader: 'jsx', jsx: 'transform', jsxFactory: 'React.createElement', jsxFragment: 'React.Fragment'});
    tree = from('acorn').parse(code, {ecmaVersion: 'latest', sourceType: 'module'});
  } catch (e) { return ['It cannot be read: ' + String(e.message).split('\n').slice(0, 3).join(' ')]; }
  const declared = new Set(['React']), used = [], kids = n => Object.entries(n).filter(([k]) => k !== 'type').flatMap(([, v]) => Array.isArray(v) ? v : [v]).filter(v => v && typeof v.type === 'string');
  const names = p => !p ? [] : p.type === 'Identifier' ? [p.name] : p.type === 'ObjectPattern' ? p.properties.flatMap(q => names(q.value || q.argument)) : p.type === 'ArrayPattern' ? p.elements.flatMap(names) : p.type === 'AssignmentPattern' ? names(p.left) : p.type === 'RestElement' ? names(p.argument) : [];
  const textOf = n => n?.type === 'Literal' ? n.value : n?.type === 'TemplateLiteral' && !n.expressions.length ? n.quasis[0].value.cooked : null;
  let shown = false;
  (function walk(n) {
    if (n.type === 'ImportDeclaration') {
      const may = MAY[n.source.value];
      if (!may) say(`imports ${n.source.value}. Only react, remotion and film-helpers may be used`);
      for (const s of n.specifiers) {
        const name = s.type === 'ImportDefaultSpecifier' ? 'default' : s.type === 'ImportNamespaceSpecifier' ? '*' : s.imported.name;
        if (may && !may.includes(name)) say(`takes ${name} from ${n.source.value}. Allowed: ${may.join(', ')}`);
        declared.add(s.local.name);
      }
      return;
    }
    if (n.type === 'ImportExpression') say('loads code while it runs');
    if (n.type === 'MetaProperty') say('uses import.meta');
    if (n.type === 'ExportDefaultDeclaration') shown = true;
    if (['ExportAllDeclaration', 'ExportNamedDeclaration'].includes(n.type) && n.source) say(`exports from ${n.source.value}`);
    if (n.type === 'VariableDeclarator') names(n.id).forEach(x => declared.add(x));
    if (/Function/.test(n.type)) { if (n.id) declared.add(n.id.name); n.params.flatMap(names).forEach(x => declared.add(x)); if (n.async || n.generator) say('waits for something (async or a generator)'); }
    if (n.type === 'ClassDeclaration' || n.type === 'ClassExpression') say('uses a class, which can keep a state');
    if (n.type === 'CatchClause') names(n.param).forEach(x => declared.add(x));
    if (n.type === 'ThisExpression') say('uses this');
    if (n.type === 'MemberExpression') {
      const p = n.computed ? textOf(n.property) : n.property.name;
      if (n.object.type === 'Identifier' && n.object.name === 'Math' && (p === null || p === 'random')) say('uses Math.random. Use chance(n) or random(seed), which give the same number each time');
      if (['constructor', '__proto__', 'prototype'].includes(p)) say(`reaches for ${p}`);
      if (n.object.type === 'Identifier' && n.object.name === 'React' && !['createElement', 'Fragment', 'useMemo'].includes(p)) say(`uses React.${p}`);
      walk(n.object); if (n.computed) walk(n.property);
      return;
    }
    if (n.type === 'VariableDeclarator' && n.init?.type === 'Identifier' && n.init.name === 'Math') say('takes Math apart. Write Math.sin and so on');
    if (n.type === 'Property') {
      const k = n.computed ? textOf(n.key) : n.key.name || n.key.value;
      if (MOVES.test(k)) say(`uses the CSS ${k}, which runs by the clock and not by the frame`);
      if (['dangerouslySetInnerHTML', 'ref'].includes(k)) say(`uses ${k}`);
      if (k === 'file' && typeof textOf(n.value) === 'string' && !files.includes(textOf(n.value))) say(`shows ${textOf(n.value)}, which is not in its files`);
      if (n.computed) walk(n.key);
      walk(n.value);
      return;
    }
    if (n.type === 'CallExpression' && n.callee.type === 'MemberExpression' && n.callee.property.name === 'createElement') {
      const tag = textOf(n.arguments[0]);
      if (TAGS.has(tag)) say(`draws <${tag}>. Use Picture and Clip for files`);
    }
    // xmlns is a name and not an address.
    const s = n.type === 'Literal' ? n.value : n.type === 'TemplateElement' ? n.value.cooked : null;
    if (typeof s === 'string' && s !== 'http://www.w3.org/2000/svg' && OUT.test(s)) say(`holds an address: ${s.slice(0, 60)}`);
    if (n.type === 'AssignmentExpression' && n.left.type === 'Identifier') used.push(n.left.name);
    if (n.type === 'Identifier') { used.push(n.name); return; }
    if (['LabeledStatement', 'BreakStatement', 'ContinueStatement'].includes(n.type)) { if (n.body) walk(n.body); return; }
    kids(n).forEach(walk);
  })(tree);
  if (!shown) say('has no export default, so there is nothing to draw');
  for (const x of used) if (!declared.has(x) && !GLOBALS.has(x)) say(`uses ${x}, which is outside the limits`);
  // Something changed outside a function would remember the frames drawn before it.
  for (const n of tree.body) if (n.type === 'VariableDeclaration' && n.kind !== 'const') say('keeps a value that can change between frames. Use const outside the functions');
  return bad;
}

if (require.main === module) console.log(JSON.stringify(check(fs.readFileSync(process.argv[2], 'utf8'), JSON.parse(process.argv[3] || '[]'))));
module.exports = {check};
