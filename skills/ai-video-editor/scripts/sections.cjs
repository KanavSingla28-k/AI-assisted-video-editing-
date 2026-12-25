// Renders the pieces listed in a work file with one bundle. Called by sections.py.
const path = require('path'), fs = require('fs'), os = require('os');
const {bundle} = require('@remotion/bundler');
const {openBrowser, renderMedia, selectComposition} = require('@remotion/renderer');

// Remotion counts processors with a tool that obeys this setting, which is meant for other programs.
delete process.env.OMP_NUM_THREADS;

(async () => {
  const work = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  const outDir = path.join(path.dirname(process.argv[2]), 'bundle');
  // The installed parts may live outside this folder, so tell the bundler where they are.
  const webpackOverride = c => ({...c, resolve: {...c.resolve, modules: [process.env.NODE_PATH, 'node_modules'].filter(Boolean)}});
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
        const composition = await selectComposition({...shared, id: 'TimelineVideo'});
        const kind = w.sound ? {codec: 'wav', enforceAudioTrack: true} : {codec: 'h264', scale: work.scale, muted: true};
        await renderMedia({...shared, ...kind, composition, concurrency: pages, outputLocation: w.out});
        if (w.keep) fs.renameSync(w.out, w.keep);
        console.log(`${w.name}: ${composition.durationInFrames} frames, ${((Date.now() - began) / 1000).toFixed(1)} s`);
      }
    };
    await Promise.all(Array.from({length: lanes}, run));
  } finally {
    await Promise.all(browsers.map(b => b.close({silent: true})));
  }
})().catch(e => { console.error(e); process.exit(1); });
