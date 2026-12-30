// Renders the pieces listed in a work file with one bundle. Called by sections.py.
const path = require('path'), fs = require('fs'), os = require('os');
const {bundle} = require('@remotion/bundler');
const {openBrowser, renderFrames, renderMedia, selectComposition} = require('@remotion/renderer');

// Remotion counts processors with a tool that obeys this setting, which is meant for other programs.
delete process.env.OMP_NUM_THREADS;

(async () => {
  const work = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  const outDir = path.join(path.dirname(process.argv[2]), 'bundle');
  // The installed parts may live outside this folder, so tell the bundler where they are.
  // Animation written for one film is found under one name. Without any, the engine's empty list stands there.
  const mine = Object.entries(work.parts || {}), list = path.join(path.dirname(process.argv[2]), 'film-parts.jsx');
  if (mine.length) fs.writeFileSync(list, mine.map(([, f], i) => `import p${i} from ${JSON.stringify(f)};`).join('\n') + `\nexport default {${mine.map(([n], i) => `${JSON.stringify(n)}: p${i}`).join(', ')}};\n`);
  const alias = {'film-parts': mine.length ? list : path.resolve('engine/parts.jsx'), 'film-helpers': path.resolve('engine/helpers.jsx')};
  const webpackOverride = c => ({...c, resolve: {...c.resolve, alias: {...c.resolve?.alias, ...alias}, modules: [process.env.NODE_PATH, 'node_modules'].filter(Boolean)}});
  const serveUrl = await bundle({entryPoint: path.resolve('engine/index.jsx'), publicDir: work.assets, outDir, webpackOverride});
  const browsers = [];
  try {
    // A few at once, because starting a piece costs more than a short piece itself. The browser pages are shared out,
    // so the computer works no harder than in one ordinary render.
    const queue = [...work.pieces].sort((a, b) => b.timeline.project.durationFrames - a.timeline.project.durationFrames);
    const lanes = Math.min(2, queue.length), pages = Math.max(2, Math.floor(os.cpus().length / 2 / lanes));
    const run = async () => {
      // Its own browser: Remotion switches between the tabs of a browser, which disturbs a neighbour's.
      const browser = await openBrowser('chrome', {browserExecutable: work.chrome});
      browsers.push(browser);
      for (let w = queue.shift(); w; w = queue.shift()) {
        const began = Date.now(), inputProps = {timeline: w.timeline};
        const shared = {serveUrl, inputProps, puppeteerInstance: browser, browserExecutable: work.chrome, logLevel: 'error'};
        // What a page drew before can change the next picture by a shade, so animation written for one film is drawn in order on one page.
        const alone = w.timeline.tracks.some(k => k.layers.some(l => l.shape === 'part')), concurrency = alone ? 1 : pages;
        const composition = await selectComposition({...shared, id: 'TimelineVideo'});
        if (w.stills) {       // single pictures of a film for its storyboard
          // All in one run: starting the video reader again for every picture takes ten times as long.
          await renderFrames({serveUrl, inputProps: {timeline: {...w.timeline, pick: w.stills}}, puppeteerInstance: browser, browserExecutable: work.chrome, logLevel: 'error', composition, frameRange: [0, w.stills.length - 1], imageFormat: 'png', scale: work.scale, muted: true, concurrency: Math.min(concurrency, w.stills.length), outputDir: w.out, onStart: () => {}, onFrameUpdate: () => {}});
          const made = fs.readdirSync(w.out).filter(f => f.endsWith('.png')).sort((a, b) => parseInt(a.match(/\d+/)) - parseInt(b.match(/\d+/)));
          if (made.length !== w.stills.length) throw new Error(`${w.name}: ${made.length} of ${w.stills.length} pictures were drawn`);
          made.forEach((f, i) => fs.renameSync(path.join(w.out, f), path.join(w.out, 'at-' + w.stills[i] + '.png')));
          continue;
        }
        if (w.frames) {
          await renderFrames({serveUrl, inputProps, puppeteerInstance: browser, browserExecutable: work.chrome, logLevel: 'error', composition, imageFormat: 'png', scale: work.scale, muted: true, concurrency, outputDir: w.out, onStart: () => {}, onFrameUpdate: () => {}});
          continue;
        }
        const kind = w.sound ? {codec: 'wav', enforceAudioTrack: true} : {codec: 'h264', scale: work.scale, muted: true, disallowParallelEncoding: alone};
        await renderMedia({...shared, ...kind, ...(w.range ? {frameRange: w.range} : {}), composition, concurrency, outputLocation: w.out});
        if (w.keep) fs.renameSync(w.out, w.keep);
        console.log(`${w.name}: ${composition.durationInFrames} frames, ${((Date.now() - began) / 1000).toFixed(1)} s`);
      }
    };
    await Promise.all(Array.from({length: lanes}, run));
  } finally {
    await Promise.all(browsers.map(b => b.close({silent: true})));
  }
})().catch(e => { console.error(e); process.exit(1); });
