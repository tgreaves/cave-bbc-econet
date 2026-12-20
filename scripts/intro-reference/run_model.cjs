// Runs the web version's model of the loading sequence (static/js/intro.js)
// on a simulated clock, pressing the same keys at the same moments as
// capture_jsbeeb.mjs, and writes the same logs.
//
//   node run_model.cjs OUT KEY
const fs = require('fs');
const path = require('path');
const I = require('../../static/js/intro.js');

const [, , out, answer = 'N'] = process.argv;
const dir = path.join(__dirname, '..', '..', 'static', 'intro');
const raw = {};
for (const name of ['BANNER', 'CHEADER', 'CaveSt', 'CavM7', 'SCENE', 'MC', 'Check', 'Cave', 'data', 'os-font.bin']) {
    raw[name] = new Uint8Array(fs.readFileSync(path.join(dir, name)));
}
const P = I.parseFiles(raw);
const clock = new I.Clock({ simulated: true, keys: [{ at: 1e9, code: 0 }] });
const sound = new I.SoundQueue(clock, null);
sound.log = [];
const b = new I.Beeb(clock, sound, P.font);
b.log = [];

const text7 = () => Array.from(b.memory.subarray(0x4c00, 0x4fe8), (c) => String.fromCharCode(c & 0x7f)).join('');
const frames = [];
const events = [];
const done = new Set();
let pending = [];
clock.onTick = (cs) => {
    const t = cs / 100;
    if (b.dirty) { frames.push({ t, mode: b.mode, data: Buffer.from(b.memory) }); b.dirty = false; }
    const text = b.mode === 7 ? text7() : '';
    const after = (name, seen, code, delay) => {
        if (!done.has(name) && seen) { done.add(name); pending.push({ code, at: t + delay }); events.push({ t, e: name }); }
    };
    after('question', text.includes('Have you played'), answer.charCodeAt(0), 1);
    after('rhyme', text.includes('<<SPACE>>'), 32, 2);
    after('credits', done.has('question') && b.mode === 7 && b.memory[0x4c00] === 0x96 && b.memory[0x4c01] === 0x9d, 32, 8);
    pending = pending.filter((k) => {
        if (t < k.at) return true;
        clock.press(k.code);
        events.push({ t, e: `press ${k.code}` });
        return false;
    });
};

(async () => {
    const outcome = await I.runSequence(b, sound, P, {});
    events.push({ t: clock.vt / 100, e: outcome });
    const sounds = sound.log.map((n) => [n.t / 100, n.channel, n.amplitude, n.pitch, n.duration, n.start / 100, n.end / 100]);
    fs.writeFileSync(`${out}.json`, JSON.stringify({
        events, vdu: b.log.map(([t, a]) => [t / 100, a]), sounds, frames: frames.map(({ t, mode }) => ({ t, mode })),
    }));
    fs.writeFileSync(`${out}.frames`, Buffer.concat(frames.map((f) => f.data)));
    console.log(events);
})();
