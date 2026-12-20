// Runs the original loading sequence in jsbeeb and logs what it does.
//
//   JSBEEB=/path/to/jsbeeb node capture_jsbeeb.mjs DISC.ssd OUT KEY
//
// KEY is the answer to "Have you played CAVE-PLUS before?": N (the rhyme
// and the animation), Y (straight to MC) or T (the rubble). SPACE is
// pressed two seconds after the rhyme and eight seconds into the credits.
// Writes OUT.json (VDU bytes, SOUND calls and sound chip writes, each with
// its time in seconds from *EXEC !BOOT) and OUT.frames (screen memory,
// &3000-&7FFF, each time it changed; their times are in OUT.json).
// Needs jsbeeb's runtime dependencies: npm install --omit=dev in it.
import fs from "node:fs";
import crypto from "node:crypto";

const jsbeeb = process.env.JSBEEB;
if (!jsbeeb) throw new Error("Set JSBEEB to a jsbeeb checkout");
const { TestMachine } = await import(`${jsbeeb}/src/test-machine.js`);
const { InstrumentedSoundChip } = await import(`${jsbeeb}/src/soundchip.js`);

const [, , discPath, out, answer = "N"] = process.argv;
const CPS = 2000000;
const SLICE = CPS / 100;
const LIMIT = { N: 150, Y: 30, T: 40 }[answer] * 100;

const chip = new InstrumentedSoundChip();
const m = new TestMachine("B-DFS1.2", { soundChip: chip });
await m.initialise();
await m.runUntilInput();
m.loadDiscData(fs.readFileSync(discPath), "cave.ssd");
const ram = m.processor.ramRomOs;
chip.startCapture();
await m.typeKeys("*EXEC !BOOT\n");
chip.catchUp();
const c0 = m.elapsedCycles;
const s0 = chip._totalCycles;
const seconds = () => (m.elapsedCycles - c0) / CPS;

const vdu = [];
m.onVduChar((a) => vdu.push([seconds(), a]));
const sounds = [];
m.processor.debugInstruction.add((pc) => {
    if (pc === 0xfff1 && m.processor.a === 7) {
        const x = m.processor.x | (m.processor.y << 8);
        const word = (o) => ram[x + o] | (ram[x + o + 1] << 8);
        sounds.push([seconds(), word(0), (word(2) << 16) >> 16, word(4), word(6)]);
    }
    return false;
});

const text7 = () => Array.from(ram.subarray(0x7c00, 0x7fe8), (c) => String.fromCharCode(c & 0x7f)).join("");
const frames = [];
const events = [];
const done = new Set();
let pending = null;
let last = "";
for (let cs = 0; cs < LIMIT; cs++) {
    await m.runFor(SLICE);
    chip.catchUp();
    const t = seconds();
    const mode = ram[0x355];
    const screen = ram.subarray(0x3000, 0x8000);
    const hash = crypto.createHash("md5").update(screen).update(Buffer.from([mode])).digest("hex");
    if (hash !== last) { last = hash; frames.push({ t, mode, data: Buffer.from(screen) }); }
    if (ram[0x70] === 99 && mode === 7 && t > 3) { events.push({ t, e: "MC" }); break; }
    const text = mode === 7 ? text7() : "";
    const after = (name, seen, key, delay) => {
        if (!done.has(name) && seen) { done.add(name); pending = { code: key, at: t + delay }; events.push({ t, e: name }); }
    };
    after("question", text.includes("Have you played"), `Key${answer}`, 1);
    after("rhyme", text.includes("<<SPACE>>"), "Space", 2);
    after("credits", done.has("question") && mode === 7 && ram[0x7c00] === 0x96 && ram[0x7c01] === 0x9d, "Space", 8);
    if (pending && t >= pending.at) {
        if (!pending.down) { m.keyDown(pending.code); pending.down = t; events.push({ t, e: `press ${pending.code}` }); }
        else if (t - pending.down > 0.1) { m.keyUp(pending.code); pending = null; }
    }
}
chip.catchUp();
const writes = chip.stopCapture().map((w) => ({ t: (w.cycle - s0) / CPS, v: w.value }));
fs.writeFileSync(`${out}.json`, JSON.stringify({ events, vdu, sounds, writes, frames: frames.map(({ t, mode }) => ({ t, mode })) }));
fs.writeFileSync(`${out}.frames`, Buffer.concat(frames.map((f) => f.data)));
console.log(events);
