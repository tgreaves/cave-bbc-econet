// The browser side: CAVE's typing rules, teletext codes in messages, and
// the loading sequence's model running from start to login.
//   node --test tests/js/*.test.cjs
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.join(__dirname, '..', '..');

function loadGame() {
    const source = fs.readFileSync(path.join(root, 'static', 'js', 'game.js'), 'utf8') + '\n;globalThis.CaveGame = CaveGame;';
    const context = { document: { addEventListener() {} }, window: {}, localStorage: { getItem() { return null; } }, console };
    vm.runInNewContext(source, context);
    return context.CaveGame;
}

test('the line editor: letters, one space, a name after it, 30 at most', () => {
    const { caveCase } = loadGame();
    assert.strictEqual(caveCase('get dagger'), 'GET Dagger');
    assert.strictEqual(caveCase('get  dagger 2x'), 'GET Daggerx');
    assert.strictEqual(caveCase(' look'), 'LOOK');
    assert.strictEqual(caveCase('a'.repeat(40)).length, 30);
});

test('FNK: any printable character, up to the limit', () => {
    const { fnkCase } = loadGame();
    assert.strictEqual(fnkCase('Hi, Bob! 123', 30), 'Hi, Bob! 123');
    assert.strictEqual(fnkCase('x'.repeat(50), 39).length, 39);
    assert.strictEqual(fnkCase('a\u0007b', 30), 'ab');
});

test('teletext codes: a cell each, colours and flashing to the end of the line', () => {
    const { teletextHtml } = loadGame();
    const html = teletextHtml('\x83BITES\x88DE\x85BOTTOM : \x83OW!!');
    assert.strictEqual(html, ' <span class="teletext-yellow">BITES </span><span class="teletext-yellow teletext-flash">DE </span>'
        + '<span class="teletext-magenta teletext-flash">BOTTOM :  </span><span class="teletext-yellow teletext-flash">OW!!</span>');
    assert.match(teletextHtml('\x8dYou are\x88ZAPped\x89by BOB'), /^<span class="double-height">/);
    assert.strictEqual(teletextHtml('<b>&'), '&lt;b&gt;&amp;');
});

test('the loading sequence runs from the banner to CAVE asking for a name', async () => {
    const I = require(path.join(root, 'static', 'js', 'intro.js'));
    const dir = path.join(root, 'static', 'intro');
    const raw = {};
    for (const name of ['BANNER', 'CHEADER', 'CaveSt', 'CavM7', 'SCENE', 'MC', 'Check', 'Cave', 'data', 'Going', 'os-font.bin']) {
        raw[name] = new Uint8Array(fs.readFileSync(path.join(dir, name)));
    }
    const P = I.parseFiles(raw);
    // N at the question, SPACE at the rhyme and the credits; then a name and password
    const keys = [{ at: 900, code: 78 }, { at: 1100, code: 32 }, { at: 4000, code: 32 }];
    let at = 6000;
    for (const ch of 'BOB\rsecret\r') keys.push({ at: at += 10, code: ch.charCodeAt(0) });
    const clock = new I.Clock({ simulated: true, keys });
    const sound = new I.SoundQueue(clock, null);
    const beeb = new I.Beeb(clock, sound, P.font);
    const screens = [];
    clock.onTick = () => {
        const text = Array.from(beeb.memory.subarray(0x4c00, 0x4fe8), (c) => String.fromCharCode(c & 0x7f)).join('');
        if (beeb.mode === 7 && !screens.some((s) => s === text)) screens.push(text);
    };
    const outcome = await I.runSequence(beeb, sound, P, { licensee: 'cave.extricate.org' });
    assert.strictEqual(outcome, 'login');
    assert.ok(screens.some((s) => s.includes('cave.extricate.org')), 'the banner names the licensee');
    assert.ok(screens.some((s) => s.includes('Have you played CAVE-PLUS before?')));
    assert.ok(screens.some((s) => s.includes('Advice from an aged caver')));
    assert.ok(screens.some((s) => s.includes('Checking your caving gear.')));
    let loggedIn = null;
    const session = { credit: [], exists: async () => false, logIn: async (name, password) => { loggedIn = [name, password]; return { ok: true, newPlayer: false }; } };
    assert.strictEqual(await I.stages.caveLogin(beeb, sound, P, session), 'game');
    assert.deepStrictEqual(loggedIn, ['BOB', 'secret']);
});

test('40 columns: rows of 40 cells, and a full last row leaves a blank one', () => {
    const wrap40 = (line) => Array.from(loadGame().wrap40(line));   // out of the sandbox's realm
    assert.deepStrictEqual(wrap40('short'), ['short']);
    assert.deepStrictEqual(wrap40('A'.repeat(40)), ['A'.repeat(40), '']);
    assert.deepStrictEqual(wrap40('C'.repeat(45)), ['C'.repeat(40), 'CCCCC']);
    const deposit = 'You deposit the treasure, which vanishesand you get credited with 30 points.';
    assert.deepStrictEqual(wrap40(deposit), ['You deposit the treasure, which vanishes', 'and you get credited with 30 points.']);
    assert.strictEqual(wrap40('\x86MERLIN\x87' + 'x'.repeat(32)).length, 2);   // codes take a cell
});
