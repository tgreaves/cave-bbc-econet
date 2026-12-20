/*
 * Cave Plus loading sequence.
 *
 * What a player saw between logging on to the Econet and CAVE asking for
 * their name: the XOB licence banner (BANNER), "Have you played CAVE-PLUS
 * before?" and the animated cave entrance (CHEADER), the scrolling credits
 * (CaveSt), the gear check (MC and Check) and CAVE's own "Please wait".
 *
 * The programs are translated statement by statement; the BASIC line
 * numbers are in the comments. Everything they print, draw or play comes
 * from the original files in /static/intro/: the screens, the sprites,
 * the rhyme, the tune and every message are read out of the tokenised
 * BASIC and the screen dumps, not copied here.
 *
 * Underneath is a small model of the BBC Micro: its MODE 2 and MODE 7
 * screen memory, the VDU drivers the programs call, the OS sound queue and
 * the centisecond clock, with what each operation cost on a 2 MHz BBC.
 * The costs were measured by running the original programs in jsbeeb.
 * The Econet's loading speed is an estimate (see NET below).
 */
(function (global) {
    'use strict';

    // ------------------------------------------------------------------
    // Timings, in centiseconds (the unit of the BBC's TIME)
    // ------------------------------------------------------------------

    const COST = {
        stmt: 0.12,          // a typical BASIC statement
        mode7Char: 0.025,    // a character printed in MODE 7
        mode2Char: 0.11,     // a character printed at the text cursor in MODE 2
        vdu5Char: 0.24,      // a character plotted at the graphics cursor (VDU 5)...
        vdu5Pixel: 0.0183,   // ...plus this for each pixel it sets
        control: 0.04,       // a control code
        mode7: 0.6,          // MODE 7 (clears 1K)
        mode2: 6.4,          // MODE 2 (clears 20K)
        point: 0.1,          // PLOT 69, one point
        linePixel: 0.03,     // DRAW, per pixel
    };

    // Econet. Not measured: a guess at a Level 3 file server on a busy
    // 1980s network, about 8K a second after a tenth of a second to find
    // the file.
    const NET = { latency: 10, bytesPerCs: 80 };

    // The OS 1.20 pitch table: SOUND pitch 0-255 to SN76489 tone period,
    // read off the sound chip in jsbeeb. The OS adds the channel number
    // less one, so that channels playing the same note don't cancel out.
    const PITCH_PERIOD = [1008,994,980,966,951,938,925,912,898,886,874,862,847,835,823,811,800,789,778,767,755,745,735,725,712,702,692,682,672,663,654,645,635,626,617,608,599,591,583,575,565,557,549,541,534,527,520,513,504,497,490,483,475,469,462,456,449,443,437,431,423,417,411,405,400,394,389,383,377,372,367,362,356,351,346,341,336,331,327,322,317,313,308,304,299,295,291,287,282,278,274,270,267,263,260,256,252,248,245,241,237,234,231,228,224,221,218,215,211,208,205,202,200,197,194,191,188,186,183,181,178,175,173,170,168,165,163,161,158,156,154,152,149,147,145,143,141,139,137,135,133,131,130,128,126,124,122,120,118,117,115,114,112,110,109,107,105,104,102,101,100,98,97,95,94,93,91,90,89,87,86,85,84,82,81,80,79,78,77,76,74,73,72,71,70,69,68,67,66,65,65,64,63,62,61,60,59,58,57,57,56,55,54,53,52,52,51,50,50,49,48,47,47,46,45,45,44,43,43,42,42,41,40,40,39,39,38,38,37,36,36,35,35,34,34,33,33,32,32,32,31,31,30,30,29,29,28,28,28,27,27,26,26,26,25,25];

    const SOUND_QUEUE = 5;   // notes a channel holds before SOUND waits

    const FILES = ['BANNER', 'CHEADER', 'CaveSt', 'CavM7', 'SCENE', 'MC', 'Check', 'Cave', 'data', 'Going', 'os-font.bin'];

    // ------------------------------------------------------------------
    // Tokenised BBC BASIC
    // ------------------------------------------------------------------

    const TOKEN_DATA = 0xdc;

    function basicProgram(bytes) {
        const lines = new Map();
        const order = [];
        let i = 0;
        while (i + 3 < bytes.length && bytes[i] === 0x0d && bytes[i + 1] !== 0xff) {
            const number = bytes[i + 1] * 256 + bytes[i + 2];
            const length = bytes[i + 3];
            lines.set(number, bytes.subarray(i + 4, i + length));
            order.push(number);
            i += length;
        }
        return { lines, order, bytes };
    }

    // The string literals on a line, in order
    function literals(program, number) {
        const body = program.lines.get(number);
        if (!body) throw new Error(`No line ${number}`);
        const out = [];
        for (let i = 0; i < body.length; i++) {
            if (body[i] !== 0x22) continue;
            let j = i + 1;
            while (j < body.length && body[j] !== 0x22) j++;
            out.push(body.subarray(i + 1, j));
            i = j;
        }
        return out;
    }

    // Every DATA item in program order, as READ sees them
    function dataItems(program) {
        const items = [];
        for (const number of program.order) {
            const body = program.lines.get(number);
            let k = 0;
            while (k < body.length && body[k] === 0x20) k++;
            if (body[k] !== TOKEN_DATA) continue;
            let current = [];
            let quoted = false;
            const flush = () => {
                let a = 0;
                while (a < current.length && current[a] === 0x20) a++;   // READ skips leading spaces
                items.push({ line: number, bytes: Uint8Array.from(current.slice(a)) });
                current = [];
            };
            for (let p = k + 1; p < body.length; p++) {
                const c = body[p];
                if (c === 0x22) { quoted = !quoted; continue; }
                if (c === 0x2c && !quoted) { flush(); continue; }
                current.push(c);
            }
            flush();
        }
        return items;
    }

    class DataPointer {
        constructor(items) { this.items = items; this.next = 0; }
        restore(line) { this.next = line === undefined ? 0 : this.items.findIndex((item) => item.line >= line); }
        readString() { return this.items[this.next++].bytes; }
        readNumber() { return parseFloat(latin1(this.readString())); }
    }

    function latin1(bytes) { return String.fromCharCode(...bytes); }
    function bytesOf(text) { return Uint8Array.from(text, (c) => c.charCodeAt(0) & 0xff); }

    // ------------------------------------------------------------------
    // The clock
    // ------------------------------------------------------------------

    class Aborted extends Error {}

    const now = () => (typeof performance !== 'undefined' ? performance.now() : Date.now());
    const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

    /**
     * BBC time in centiseconds. The programs run against `vt`, which every
     * operation moves on by what it cost; a real clock then holds them back
     * to the wall clock, while a simulated one (for tests) never waits.
     */
    class Clock {
        constructor({ simulated = false, keys = [] } = {}) {
            this.simulated = simulated;
            this.vt = 0;
            this.origin = now();
            this.aborted = false;
            this.keyBuffer = [];
            this.scheduledKeys = keys.slice().sort((a, b) => a.at - b.at);   // simulated only
            this.onTick = null;
        }
        get TIME() { return Math.floor(this.vt); }
        wall() { return this.simulated ? this.vt : (now() - this.origin) / 10; }
        spend(cs) { this.vt += cs; }
        async sync() {
            if (this.aborted) throw new Aborted();
            if (this.simulated) {
                while (this.scheduledKeys.length && this.scheduledKeys[0].at <= this.vt) {
                    const { code, raw = code } = this.scheduledKeys.shift();
                    this.keyBuffer.push({ code, raw });
                }
            } else {
                const ahead = this.vt - this.wall();
                if (ahead > 1) await sleep(ahead * 10);
                else if (ahead < -10) this.vt = this.wall() - 10;   // throttled tab: don't race to catch up
                if (this.aborted) throw new Aborted();
            }
            if (this.onTick) this.onTick(this.vt);
        }
        async until(cs) {
            if (cs > this.vt) this.vt = cs;
            await this.sync();
        }
        // A key as the BBC saw it (CAPS LOCK on), and as it was typed
        press(code, raw = code) { this.keyBuffer.push({ code, raw }); }
        flushKeys() { this.keyBuffer.length = 0; }
        // INKEY(n): a key from the buffer, or -1 after n centiseconds
        async inkey(n) {
            const end = this.vt + n;
            for (;;) {
                await this.sync();
                if (this.keyBuffer.length) return this.keyBuffer.shift().code;
                if (this.vt >= end) return -1;
                await this.until(Math.min(end, this.vt + 1));
            }
        }
        async get() { return (await this.getKey()).code; }
        async getKey() {
            for (;;) {
                await this.sync();
                if (this.keyBuffer.length) return this.keyBuffer.shift();
                if (this.simulated && !this.scheduledKeys.length) throw new Error('GET with no key to come');
                await this.until(this.vt + 2);
            }
        }
        // *FX 19: until the next vertical sync, every 2 centiseconds
        async vsync() { await this.until(Math.floor(this.vt / 2) * 2 + 2); }
    }

    // ------------------------------------------------------------------
    // The sound queue
    // ------------------------------------------------------------------

    /**
     * The OS's four channels. A SOUND joins its channel's queue and
     * waits while the queue is full. A note that finds its channel idle
     * starts at the next centisecond and is a centisecond short, because
     * the OS counts durations in twentieths from the tick after; one that
     * follows another starts as it ends.
     */
    class SoundQueue {
        constructor(clock, output) {
            this.clock = clock;
            this.output = output;
            this.channels = [[], [], [], []];
            this.log = null;
        }
        async sound(channel, amplitude, pitch, duration) {
            channel &= 3;
            amplitude = (amplitude << 16) >> 16;
            pitch &= 0xff;
            duration = Math.trunc(duration) & 0xff;
            const notes = this.channels[channel];
            const clock = this.clock;
            for (;;) {
                const waiting = notes.filter((note) => note.start > clock.vt);
                if (waiting.length < SOUND_QUEUE) break;
                await clock.until(waiting[0].start + 0.3);
            }
            const t = clock.vt;
            while (notes.length && notes[0].end <= t) notes.shift();
            const last = notes[notes.length - 1];
            let start;
            let end;
            if (last) {
                start = last.end;
                end = start + 5 * duration;
            } else {
                start = Math.floor(t) + 1;
                end = start + Math.max(0, 5 * duration - 1);
            }
            const note = { channel, amplitude, pitch, duration, start, end };
            notes.push(note);
            if (this.log) this.log.push({ t, ...note });
            if (this.output && amplitude < 0 && end > start) {
                if (channel === 0) {
                    this.output.noise(pitch & 7, 15 + amplitude, start, end);
                } else {
                    this.output.tone(PITCH_PERIOD[pitch] + channel - 1, 15 + amplitude, start, end);
                }
            }
        }
        // *FX 210: 1 silences the sound, 0 lets it be heard
        suppress(on) { if (this.output) this.output.suppress(on, this.clock.vt); }
    }

    /** SN76489 voices played through Web Audio, against the BBC clock */
    class AudioOutput {
        constructor(clock, isEnabled) {
            this.clock = clock;
            this.isEnabled = isEnabled;
            this.context = null;
            this.noiseBuffers = new Map();
        }
        // Browsers start audio only from a key press or click
        wake() {
            try {
                if (!this.context) {
                    const Context = global.AudioContext || global.webkitAudioContext;
                    if (!Context) return;
                    this.context = new Context();
                    this.suppressGain = this.context.createGain();
                    this.master = this.context.createGain();
                    this.master.gain.value = 0.12;
                    this.suppressGain.connect(this.master);
                    this.master.connect(this.context.destination);
                    this.offset = this.context.currentTime - this.clock.vt / 100 + 0.05;
                }
                if (this.context.state === 'suspended') this.context.resume().catch(() => {});
            } catch (e) {
                this.context = null;
            }
        }
        when(cs) { return Math.max(this.context.currentTime, this.offset + cs / 100); }
        voice(source, attenuation, start, end) {
            if (!this.context || !this.isEnabled()) return;
            const gain = this.context.createGain();
            gain.gain.value = Math.pow(10, -0.1 * attenuation);   // 2 dB a step
            source.connect(gain);
            gain.connect(this.suppressGain);
            const from = this.when(start);
            const to = this.when(end);
            if (to <= from) return;
            source.start(from);
            source.stop(to);
        }
        tone(period, attenuation, start, end) {
            if (!this.context) return;
            const oscillator = this.context.createOscillator();
            oscillator.type = 'square';
            oscillator.frequency.value = 125000 / period;   // 4 MHz / 32 / period
            this.voice(oscillator, attenuation, start, end);
        }
        noise(control, attenuation, start, end) {
            if (!this.context) return;
            const source = this.context.createBufferSource();
            source.buffer = this.noiseBuffer(control);
            source.loop = true;
            this.voice(source, attenuation, start, end);
        }
        // The chip's 15-bit shift register, shifted at 250 kHz / 32, 64 or 128
        noiseBuffer(control) {
            if (this.noiseBuffers.has(control)) return this.noiseBuffers.get(control);
            const rate = this.context.sampleRate;
            const seconds = 2;
            const buffer = this.context.createBuffer(1, rate * seconds, rate);
            const data = buffer.getChannelData(0);
            const shiftsPerSecond = 250000 / (2 * [0x10, 0x20, 0x40, 0x40][control & 3]);
            const white = (control & 4) !== 0;
            let lfsr = 1 << 14;
            let phase = 0;
            for (let i = 0; i < data.length; i++) {
                phase += shiftsPerSecond / rate;
                while (phase >= 1) {
                    phase -= 1;
                    if (white) lfsr = (lfsr >>> 1) | (((lfsr & 1) ^ ((lfsr >>> 1) & 1)) << 14);
                    else lfsr = (lfsr >>> 1) || (1 << 14);
                }
                data[i] = (lfsr & 1) ? 1 : -1;
            }
            this.noiseBuffers.set(control, buffer);
            return buffer;
        }
        suppress(on, cs) {
            if (!this.context) return;
            this.suppressGain.gain.setValueAtTime(on ? 0 : 1, this.when(cs));
        }
        // Let what is queued finish (or not), then let the context go
        close(afterMs) {
            const context = this.context;
            if (!context) return;
            this.context = null;
            setTimeout(() => context.close().catch(() => {}), afterMs);
        }
    }

    // ------------------------------------------------------------------
    // The BBC: screen memory and VDU drivers
    // ------------------------------------------------------------------

    const SCREEN = 0x3000;          // MODE 2's screen starts here; memory below isn't modelled
    const MODE7_SCREEN = 0x7c00;
    const PARAMS = [0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 2, 5, 0, 0, 1, 9, 8, 5, 0, 0, 4, 4, 0, 2];

    function popcount(byte) { let n = 0; while (byte) { n += byte & 1; byte >>= 1; } return n; }

    class Beeb {
        constructor(clock, sound, font) {
            this.clock = clock;
            this.sound = sound;
            this.font = font;          // the OS's characters 32-127
            this.memory = new Uint8Array(0x8000 - SCREEN);
            this.udg = new Map();
            this.log = null;           // [time, byte] for each VDU byte, when tests want it
            this.dirty = true;
            this.vduDisabled = false;
            this.command = null;
            this.setMode(7);
        }

        // --- state ---

        setMode(mode) {
            this.mode = mode;
            if (mode === 7) {
                this.memory.fill(0x20, MODE7_SCREEN - SCREEN);
                this.cols = 40; this.rows = 25;
            } else {
                this.memory.fill(0);
                this.cols = 20; this.rows = 32;
            }
            this.window = { left: 0, bottom: this.rows - 1, right: this.cols - 1, top: 0 };
            this.x = 0; this.y = 0;
            this.textFg = 7; this.textBg = 0;
            this.gcolAction = 0; this.gcolColour = 7;
            this.gx = 0; this.gy = 0;
            this.vdu5 = false;
            this.cursorRegister = mode === 7 ? 0x72 : 0x67;
            this.dirty = true;
        }
        get cursorVisible() {
            const blink = (this.cursorRegister >> 5) & 3;
            const startLine = this.cursorRegister & 31;
            return blink !== 1 && startLine <= (this.mode === 7 ? 18 : 7) && !this.vdu5;
        }
        vpos() { return this.y; }

        // --- VDU ---

        vdu(...codes) { for (const c of codes) this.vduByte(c & 0xff); }
        // A string: BASIC hands it to the VDU a character at a time, so the
        // screen fills as it goes
        async print(bytes) {
            let n = 0;
            for (const c of bytes) {
                this.vduByte(c);
                if (++n % 8 === 0) await this.clock.sync();
            }
        }
        printText(text) { return this.print(bytesOf(text)); }
        newline() { this.vdu(10, 13); }
        spc(n) { for (let i = 0; i < n; i++) this.vduByte(32); }

        vduByte(c) {
            if (this.log) this.log.push([this.clock.vt, c]);
            if (this.command) {
                this.command.params.push(c);
                this.clock.spend(COST.control / 4);
                if (this.command.params.length === this.command.needed) {
                    const { code, params } = this.command;
                    this.command = null;
                    if (!this.vduDisabled) this.control(code, params);
                }
                return;
            }
            if (c < 32 || c === 127) {
                if (c < 32 && PARAMS[c]) {
                    this.command = { code: c, needed: PARAMS[c], params: [] };
                    this.clock.spend(COST.control / 4);
                    return;
                }
                if (c === 6) { this.vduDisabled = false; return; }
                if (this.vduDisabled) return;
                this.control(c, []);
                return;
            }
            if (this.vduDisabled) return;
            this.character(c);
        }

        control(code, p) {
            this.clock.spend(COST.control);
            switch (code) {
                case 4: this.vdu5 = false; break;
                case 7:   // the bell: SOUND 3,-13,101,6, as jsbeeb's sound chip shows it
                    if (this.sound) this.sound.sound(3, -13, 101, 6);
                    break;
                case 127:   // DELETE: back one, and blank it
                    if (this.vdu5) break;
                    this.cursorLeft();
                    this.character(32);
                    this.cursorLeft();
                    break;
                case 5: if (this.mode !== 7) this.vdu5 = true; break;
                case 8: if (this.vdu5) this.gx -= 64; else this.cursorLeft(); break;
                case 9: if (this.vdu5) this.gx += 64; else this.cursorRight(); break;
                case 10: if (this.vdu5) this.gy -= 32; else this.lineFeed(); break;
                case 11: if (this.vdu5) this.gy += 32; else if (this.y > this.window.top) this.y--; break;
                case 12: this.cls(); break;
                case 13: if (this.vdu5) this.gx = 0; else this.x = this.window.left; break;
                case 17: if (p[0] & 0x80) this.textBg = p[0] & 15; else this.textFg = p[0] & 15; break;
                case 18: if (p[1] & 0x80) break; this.gcolAction = p[0]; this.gcolColour = p[1] & 15; break;
                case 21: this.vduDisabled = true; break;
                case 22: this.setMode(p[0] === 7 ? 7 : 2); this.clock.spend(p[0] === 7 ? COST.mode7 : COST.mode2); break;
                case 23:
                    if (p[0] === 0) { if (p[1] === 10) this.cursorRegister = p[2]; this.dirty = true; }
                    else this.udg.set(p[0], Uint8Array.from(p.slice(1)));
                    break;
                case 25: this.plot(p[0], ((p[2] << 8) | p[1]) << 16 >> 16, ((p[4] << 8) | p[3]) << 16 >> 16); break;
                case 26:
                    this.window = { left: 0, bottom: this.rows - 1, right: this.cols - 1, top: 0 };
                    break;
                case 28:
                    this.window = { left: p[0], bottom: p[1], right: p[2], top: p[3] };
                    this.x = p[0]; this.y = p[3];
                    break;
                case 30: this.x = this.window.left; this.y = this.window.top; break;
                case 31: {
                    const x = this.window.left + p[0];
                    const y = this.window.top + p[1];
                    if (x <= this.window.right && y <= this.window.bottom) { this.x = x; this.y = y; }
                    break;
                }
                default: break;
            }
        }

        cursorLeft() { if (this.x > this.window.left) this.x--; else if (this.y > this.window.top) { this.x = this.window.right; this.y--; } }
        cursorRight() { if (this.x < this.window.right) this.x++; else { this.x = this.window.left; this.lineFeed(); } }
        lineFeed() { if (this.y < this.window.bottom) this.y++; else this.scroll(); }

        scroll() {
            const { left, right, top, bottom } = this.window;
            if (this.mode === 7) {
                const m = this.memory;
                const base = MODE7_SCREEN - SCREEN;
                for (let row = top; row < bottom; row++) {
                    m.copyWithin(base + row * 40 + left, base + (row + 1) * 40 + left, base + (row + 1) * 40 + right + 1);
                }
                m.fill(0x20, base + bottom * 40 + left, base + bottom * 40 + right + 1);
            } else {
                for (let row = top; row < bottom; row++) {
                    for (let col = left; col <= right; col++) {
                        const to = row * 640 + col * 32;
                        this.memory.copyWithin(to, to + 640, to + 672);
                    }
                }
                for (let col = left; col <= right; col++) this.fillCell(col, bottom, this.textBg);
            }
            this.dirty = true;
        }

        cls() {
            const { left, right, top, bottom } = this.window;
            for (let row = top; row <= bottom; row++) {
                for (let col = left; col <= right; col++) {
                    if (this.mode === 7) this.memory[MODE7_SCREEN - SCREEN + row * 40 + col] = 0x20;
                    else this.fillCell(col, row, this.textBg);
                }
            }
            this.x = left; this.y = top;
            this.gx = 0; this.gy = 1023;
            this.dirty = true;
        }

        // A printable character, at the text cursor or (VDU 5) the graphics cursor
        character(c) {
            if (this.mode === 7) {
                // The OS swaps these three to match the teletext character set
                const stored = c === 0x23 ? 0x5f : c === 0x5f ? 0x60 : c === 0x60 ? 0x23 : c;
                this.memory[MODE7_SCREEN - SCREEN + this.y * 40 + this.x] = stored;
                this.clock.spend(COST.mode7Char);
                this.dirty = true;
                this.cursorRight();
                return;
            }
            const glyph = this.glyph(c);
            if (this.vdu5) {
                let pixels = 0;
                const px = this.gx >> 3;
                const py = 255 - (this.gy >> 2);
                for (let row = 0; row < 8; row++) {
                    for (let bit = 0; bit < 8; bit++) {
                        if (glyph[row] & (0x80 >> bit)) { this.plotPixel(px + bit, py + row, this.gcolAction, this.gcolColour); pixels++; }
                    }
                }
                this.gx += 64;
                this.clock.spend(COST.vdu5Char + COST.vdu5Pixel * pixels);
                return;
            }
            const base = this.y * 640 + this.x * 32;
            for (let row = 0; row < 8; row++) {
                for (let bit = 0; bit < 8; bit++) {
                    this.setPixelAt(base, this.x * 8 + bit, row, (glyph[row] & (0x80 >> bit)) ? this.textFg : this.textBg);
                }
            }
            this.clock.spend(COST.mode2Char);
            this.dirty = true;
            this.cursorRight();
        }

        glyph(c) {
            if (this.udg.has(c)) return this.udg.get(c);
            if (c >= 32 && c < 128) return this.font.subarray((c - 32) * 8, (c - 31) * 8);
            return new Uint8Array(8);
        }

        // --- MODE 2 pixels: 160 x 256, two to a byte, colour bits interleaved ---

        static pixelBits(colour, right) {
            const bits = ((colour & 8) << 4) | ((colour & 4) << 3) | ((colour & 2) << 2) | ((colour & 1) << 1);
            return right ? bits >> 1 : bits;
        }
        pixelAddress(px, py) { return (py >> 3) * 640 + (px >> 1) * 8 + (py & 7); }
        getPixel(px, py) {
            const b = this.memory[this.pixelAddress(px, py)] >> (px & 1 ? 0 : 1);
            return ((b >> 3) & 8) | ((b >> 2) & 4) | ((b >> 1) & 2) | (b & 1);
        }
        setPixel(px, py, colour) {
            const a = this.pixelAddress(px, py);
            const right = px & 1;
            const mask = right ? 0x55 : 0xaa;
            this.memory[a] = (this.memory[a] & ~mask) | Beeb.pixelBits(colour, right);
            this.dirty = true;
        }
        setPixelAt(cellBase, px, row, colour) { this.setPixel(px, (cellBase / 640 | 0) * 8 + row, colour); }
        fillCell(col, row, colour) {
            for (let line = 0; line < 8; line++) for (let bit = 0; bit < 8; bit++) this.setPixel(col * 8 + bit, row * 8 + line, colour);
        }
        plotPixel(px, py, action, colour) {
            if (px < 0 || px > 159 || py < 0 || py > 255) return;
            const old = this.getPixel(px, py);
            let value;
            switch (action) {
                case 1: value = old | colour; break;
                case 2: value = old & colour; break;
                case 3: value = old ^ colour; break;
                case 4: value = old ^ 15; break;
                default: value = colour;
            }
            this.setPixel(px, py, value & 15);
        }
        // POINT(x,y)
        point(x, y) {
            if (x < 0 || x > 1279 || y < 0 || y > 1023) return -1;
            return this.getPixel(x >> 3, 255 - (y >> 2));
        }
        // PLOT k,x,y: moves, lines and points, which is all these programs use
        plot(k, x, y) {
            if (!(k & 4)) { x += this.gx; y += this.gy; }
            const kind = k & 0xf8;
            const how = k & 3;
            const fromX = this.gx;
            const fromY = this.gy;
            this.gx = x; this.gy = y;
            if (how === 0 || this.mode === 7) return;
            const action = how === 2 ? 4 : this.gcolAction;
            const colour = how === 3 ? 0 : this.gcolColour;
            if (kind === 64) {
                this.plotPixel(x >> 3, 255 - (y >> 2), action, colour);
                this.clock.spend(COST.point);
            } else if (kind === 0) {
                this.line(fromX >> 3, 255 - (fromY >> 2), x >> 3, 255 - (y >> 2), action, colour);
            }
        }
        line(x0, y0, x1, y1, action, colour) {
            const dx = Math.abs(x1 - x0);
            const dy = -Math.abs(y1 - y0);
            const sx = x0 < x1 ? 1 : -1;
            const sy = y0 < y1 ? 1 : -1;
            let err = dx + dy;
            for (;;) {
                this.plotPixel(x0, y0, action, colour);
                this.clock.spend(COST.linePixel);
                if (x0 === x1 && y0 === y1) break;
                const e2 = 2 * err;
                if (e2 >= dy) { err += dy; x0 += sx; }
                if (e2 <= dx) { err += dx; y0 += sy; }
            }
        }

        // INPUT: the OS's line editor, echoing as it goes (unless VDU 21
        // is on, as for the password). Resolves what was typed, case kept.
        async input() {
            let line = '';
            for (;;) {
                const { code, raw } = await this.clock.getKey();
                if (code === 13) { this.newline(); return line; }
                if (code === 127) {
                    if (line.length) { line = line.slice(0, -1); this.vdu(127); }
                    continue;
                }
                if (code === 21) {                      // CTRL-U: start the line again
                    while (line.length) { line = line.slice(0, -1); this.vdu(127); }
                    continue;
                }
                if (code < 32 || code > 126) continue;
                if (line.length >= 238) { this.vdu(7); continue; }
                line += String.fromCharCode(raw);
                this.vdu(code);
                await this.clock.sync();
            }
        }

        // --- BASIC's cost of doing anything ---

        async stmt(cs = COST.stmt) { this.clock.spend(cs); await this.clock.sync(); }

        // A file off the network: into screen memory as it arrives, or just the wait
        async load(bytes, address) {
            const clock = this.clock;
            clock.spend(NET.latency);
            await clock.sync();
            let done = 0;
            while (done < bytes.length) {
                const chunk = Math.min(NET.bytesPerCs, bytes.length - done);
                if (address !== undefined) {
                    this.memory.set(bytes.subarray(done, done + chunk), address - SCREEN + done);
                    this.dirty = true;
                }
                done += chunk;
                await clock.until(clock.vt + chunk / NET.bytesPerCs);
            }
        }
    }

    // ------------------------------------------------------------------
    // The programs
    // ------------------------------------------------------------------

    /** BANNER: the licence screen (run by !BOOT: *LOAD BANNER 1400, PAGE=&1400, OLD, RUN) */
    async function banner(b, P, licensee) {
        const p = P.BANNER;
        await b.load(p.bytes);
        await b.stmt();                                   // 10 REM *FX 200 3
        await b.stmt();                                   // 12 ON ERROR GOTO 15
        await b.stmt(0.5);                                // 13 *SHADOW 1: "Bad command" on a Model B, caught by 12
        await b.stmt();                                   // 20 ON ERROR OSCLI("BYE"):...
        b.vdu(22, 7); await b.stmt();                     // 30 MODE 7:nextprog$="cheader"
        let title = literals(p, 40)[0];                   // 40 title$="StarDot Forum : stardot.org.uk"
        if (licensee) {                                   //    the licensee, in the same colour
            let k = 0;
            while (k < title.length && title[k] >= 0x80) k++;
            title = Uint8Array.from([...title.subarray(0, k), ...bytesOf(licensee)]);
        }
        await b.print(literals(p, 50)[0]); await b.stmt();      // 50 PRINT"...";:t$="print"
        const sp = 18 - Math.trunc(title.length / 2 + 0.5);   // 60 sp=18-INT((LEN(title$)/2)+.5)
        const [left, right] = literals(p, 70);            // 70 PRINT"..";SPC(sp);title$;TAB(38,VPOS);"..";
        await b.print(left); b.spc(sp); await b.print(title); b.vdu(31, 38, b.vpos()); await b.print(right);
        await b.stmt();
        for (const line of [110, 120, 130]) {             // 80 GOTO 110 / 110-130 PRINT"...";
            await b.print(literals(p, line)[0]); await b.stmt();
        }
        await b.print(literals(p, 140)[0]); b.newline();        // 140 PRINT"..."
        await b.stmt();
        await b.clock.inkey(500);                         // 150 A%=INKEY(500):GOTO 90
        b.vdu(21);                                        // 90 VDU21:OSCLI("EXEC "+t$), and PRINT holds CH."CHEADER"
        await b.stmt(1);
    }

    /** CHEADER: "Have you played CAVE-PLUS before?", and the cave entrance */
    async function cheader(b, P, s) {
        const p = P.CHEADER;
        const data = new DataPointer(dataItems(p));
        const clock = b.clock;
        let Q = -1;
        const T = async (a) => {                           // 1280 DEFPROCT(A)
            const t = clock.TIME;                          // 1290 T=TIME
            await clock.until(t + a + 0.05);               // 1300 REPEAT UNTIL TIME=T+A
            await procQ();                                 // 1305 PROCq
        };
        const procQ = async () => {                        // 2000 DEFPROCq
            await b.stmt(0.1);
            if (Q !== 81) Q = await clock.inkey(1);        // 2010 IF Q%<>81 Q%=INKEY(1)
            s.suppress(Q === 81);                          // 2020-2030 *FX 210 1 if Q was pressed, else *FX 210 0
            await b.stmt(0.6);
        };
        const move = (x, y) => b.vdu(25, 4, x & 0xff, (x >> 8) & 0xff, y & 0xff, (y >> 8) & 0xff);
        const draw = (x, y) => b.vdu(25, 5, x & 0xff, (x >> 8) & 0xff, y & 0xff, (y >> 8) & 0xff);
        const plot69 = (x, y) => b.vdu(25, 69, x & 0xff, (x >> 8) & 0xff, y & 0xff, (y >> 8) & 0xff);
        const gcol = (a, c) => b.vdu(18, a, c);
        const printChars = (...cs) => { b.vdu(...cs); b.newline(); };   // PRINTCHR$a;CHR$b
        const sprite = async (x, y, ...cs) => { move(x, y); printChars(...cs); await b.stmt(0.25); };
        const spriteSum = async (x, y, ...cs) => { await b.stmt(0.15); await sprite(x, y, ...cs); };   // with BASIC working out x and y in floating point

        await b.load(p.bytes);                             // CH."CHEADER"
        await b.stmt();                                    // 10 GOTO 70
        await b.stmt(0.3);                                 // 70 *FX 200 3
        await b.stmt(0.5);                                 // 80 *KEY 10 *BYE|M
        await b.stmt(0.5);                                 // 85 OSWORD &13: the station's Econet protection
        b.vdu(6); await b.stmt();                          // 90 ee=0:Q%=-1:VDU6
        await b.stmt();                                    // 100 ON ERROR ee=-1:GOTO 140
        b.vdu(22, 7); await b.stmt();                      // 110 MODE7
        b.vdu(23, 0, 10, 32, 0, 0, 0, 0, 0, 0); await b.stmt();   // 120 VDU 23;8202;0;0;0;  (cursor off)

        // 130 PROCint
        data.restore(1960);                                // 1790 RESTORE 1960
        b.vdu(10, 13, 10, 13, 10, 13, 10, 13, 10, 13, 10, 13, 10, 13); await b.stmt();   // 1800 PRINT''''''
        for (const line of [1810, 1820]) {                 // 1810-1820 FOR I=1 TO 2:VDU 131,141:PRINT"...":NEXT
            for (let i = 0; i < 2; i++) { b.vdu(131, 141); await b.print(literals(p, line)[0]); b.newline(); await b.stmt(0.4); }
        }
        const r = await clock.get();                       // 1830 r=GET
        const title = literals(p, 1840)[0];                // 1840 ti$="Advice from an aged caver ..."
        await b.stmt();
        if (r === 89 || r === 121) return 'MC';            // 1850 IF r= 89 OR r= 121 THEN CHAIN"MC"
        let ee = false;
        if (r === 84) {                                    // 1855 IF r= 84 THEN CHAIN"TOWER"
            await b.stmt(NET.latency);                     //      not on the file server: "Not found",
            ee = true;                                     //      so 100 ON ERROR ee=-1:GOTO 140
        } else {
            b.vdu(12); await b.stmt();                     // 1860 CLS
            b.spc(Math.max(0, Math.trunc(19 - title.length / 2))); await b.print(title); b.newline();   // 1870
            await b.stmt(0.5);
            for (let i = 0; i < 10; i++) {                 // 1890-1920 FOR I=1 TO 10:READ A$:PRINT'STRING$(20-LENA$/2," ")A$
                const line = data.readString();
                b.newline(); b.spc(Math.max(0, Math.trunc(20 - line.length / 2))); await b.print(line); b.newline();
                await b.stmt(0.6);
            }
            b.newline(); b.newline(); await b.print(literals(p, 1930)[0]); b.newline();   // 1930 PRINT''"<<SPACE>>"
            await b.stmt();
            while (await clock.get() !== 32) await b.stmt(0.2);   // 1940 IF GET<> 32 THEN GOTO 1940
        }

        b.vdu(22, 2); await b.stmt();                      // 140 MODE2
        data.restore(); await b.stmt();                    // 150 RESTORE
        b.vdu(23, 0, 10, 32, 0, 0, 0, 0, 0, 0); await b.stmt();   // 160 cursor off
        await b.stmt();                                    // 170 ON ERROR PROCerr
        for (let i = 0; i < 9; i++) {                      // 180-210 FOR I= 0 TO 8:READ A,B,...:VDU 23,A,B,...:NEXT
            const v = [];
            for (let k = 0; k < 9; k++) v.push(data.readNumber());
            await b.stmt(1.4);
            b.vdu(23, ...v);
        }
        b.vdu(23, 0, 10, 32, 0, 0, 0, 0, 0, 0); await b.stmt();   // 220
        await b.load(P.SCENE, 0x3000);                     // 230 *LO. SCENE
        b.vdu(28, 0, 31, 19, 25); await b.stmt();          // 240 VDU 28,0,31,19,25
        if (ee) return procErr();                          // 250 IF ee=-1 THEN PROCerr

        // The bat flies across the mountains...
        b.vdu(5); gcol(3, 4); await b.stmt();              // 260 VDU5:GCOL3,4
        let X;
        for (X = 0; X <= 450; X += 60) {                   // 270 FOR X=0 TO 450 STEP 60
            await sprite(X, 530, 245, 246);                // 280
            await T(5);                                    // 290
            await sprite(X, 530, 245, 246);                // 300
            await sprite(X + 30, 550, 247, 248);           // 310
            await T(5); await s.sound(1, -10, 240, 1);     // 320 PROCT(5):SOUND1,-10,240,1
            await sprite(X + 30, 550, 247, 248);           // 330
            await b.stmt(0.3);                             // 340 NEXT X
        }
        gcol(3, 4); await b.stmt();                        // 350 GCOL 3,4
        for (let I = 1; I <= 10; I++) {                    // 360 FOR I=1 TO 10   ...and down into the cave
            await spriteSum(X + 99, 530 - I * 6, 245, 246);   // 370
            await T(7);                                    // 380
            await spriteSum(X + 99, 530 - I * 6, 245, 246);   // 390
            await spriteSum(X + 99, 550 - I * 6, 247, 248);   // 400
            await T(7); await s.sound(1, -10, 240, 1);     // 410
            await spriteSum(X + 99, 550 - I * 6, 247, 248);   // 420
            await b.stmt(0.3);                             // 430 NEXT I
        }
        b.vdu(4); await b.stmt();                          // 440 VDU 4
        b.vdu(17, 135, 17, 1); await b.stmt();             // 450 COLOUR 135:COLOUR 1
        b.vdu(31, 0, 3); await b.print(literals(p, 460)[0]); b.newline();   // 460 PRINTTAB(0,3)"You are entering..."
        await b.stmt();
        await procTune();                                  // 470 PROCtune
        await T(250);                                      // 480 PROCT(250)

        // ...then the caver walks up the steps and goes in
        let I = await procMan(7, 0, 260, 260, 0, 'A');     // 490 PROCMAN(7,0,260,260,0,"A")
        I = await procMan(7, I, 400, 260, 33, 'F');        // 500 PROCMAN(7,I,400,260,33,"F")
        await T(5);                                        // 510
        b.vdu(5); await b.stmt();                          // 520 VDU5
        gcol(3, 1); await sprite(I, 524, 240);             // 530-540
        gcol(3, 7); await sprite(I, 491, 241);             // 550-560
        await sprite(I, 458, 242);                         // 570
        gcol(3, 1); await sprite(I + 33, 524, 240);        // 580-590
        gcol(3, 7); await sprite(I + 33, 491, 243);        // 600-610
        await sprite(I + 33, 458, 244);                    // 620
        await T(15); await s.sound(0, -15, 70, 1);         // 630
        gcol(3, 1); await sprite(I + 33, 524, 240);        // 640-650
        gcol(3, 7); await sprite(I + 33, 491, 243);        // 660-670
        await sprite(I + 33, 458, 244);                    // 680
        gcol(3, 5); await sprite(I + 132, 530, 240);       // 690-700
        gcol(3, 3); await sprite(I + 132, 495, 241);       // 710-720
        await sprite(I + 132, 461, 242);                   // 730
        await T(15); await s.sound(1, -10, 240, 1);        // 740
        gcol(3, 5); await sprite(I + 132, 530, 240);       // 750-760
        gcol(3, 3); await sprite(I + 132, 495, 241);       // 770-780
        await sprite(I + 132, 461, 242);                   // 790
        gcol(3, 5); await sprite(I + 132, 495, 240);       // 800-810
        gcol(3, 3); await sprite(I + 132, 461, 241);       // 820-830
        await T(15); await s.sound(1, -10, 240, 1);        // 840
        gcol(3, 5); await sprite(I + 132, 495, 240);       // 850-860
        gcol(3, 3); await sprite(I + 132, 461, 241);       // 870-880
        gcol(3, 5); await sprite(I + 132, 461, 240);       // 890-900
        await T(15); await s.sound(1, -10, 240, 1);        // 910
        await sprite(I + 132, 461, 240);                   // 920
        b.vdu(4); await b.stmt();                          // 930 VDU4
        b.vdu(22, 7); await b.stmt();                      // 940 MODE7
        return 'CAVEST';                                   // 950 CHAIN"CAVEST"

        // 990 DEFPROCMAN(COL,X,Y,Z,inc,f$): the caver, two frames to a stride
        async function procMan(COL, X0, Y, Z, inc, f) {
            b.vdu(5); gcol(3, COL); await b.stmt();        // 1000
            let I;
            for (I = X0; I <= Y; I += 66) {                // 1010 FOR I= X TO Y STEP 66
                for (let J = 1; J <= 2; J++) {             // 1020
                    await sprite(I, Z, 242);               // 1030
                    await sprite(I, Z + 33, 241);          // 1040
                    gcol(3, COL - 6); await sprite(I, Z + 66, 240);   // 1050-1060
                    gcol(3, COL); await b.stmt();          // 1070
                    if (J === 1) {                         // 1080 IF J=1 PROCT(5):SOUND0,-10,70,1:A=INKEY(15)
                        await T(5); await s.sound(0, -10, 70, 1); await clock.inkey(15);
                    }
                }
                Z += inc; await b.stmt();                  // 1100 Z=Z+inc
                for (let J = 1; J <= 2; J++) {             // 1110
                    await sprite(I + 33, Z, 244);          // 1120
                    await sprite(I + 33, Z + 33, 243);     // 1130
                    gcol(3, COL - 6); await sprite(I + 33, Z + 66, 240);   // 1140-1150
                    gcol(3, COL); await b.stmt();          // 1160
                    if (J === 1) {                         // 1170
                        await T(5); await s.sound(0, -10, 70, 1); await clock.inkey(15);
                    }
                }
                Z += inc; await b.stmt();                  // 1190 Z=Z+inc
            }
            if (f !== 'F') { b.vdu(4); await b.stmt(); return I; }   // 1210 IF f$<>"F" THEN VDU4:ENDPROC
            await sprite(I, Z, 242);                       // 1220
            await sprite(I, Z + 33, 241);                  // 1230
            gcol(3, COL - 6); await sprite(I, Z + 66, 240);   // 1240-1250
            b.vdu(4); await b.stmt();                      // 1260
            return I;
        }

        // 1320 DEFPROCtune: three times, an octave lower each time
        async function procTune() {
            for (let I = 0; I <= 2; I++) {                 // 1330
                let D;
                do {                                       // 1340 REPEAT
                    await procQ();                         // 1345
                    const V = data.readNumber();           // 1350 READ V,N,D
                    let N = data.readNumber();
                    D = data.readNumber();
                    N = N + 28;                            // 1360
                    N = N - I * 48;                        // 1370
                    await b.stmt(0.6);
                    await s.sound(1, -5 * V, N, 3 * D);    // 1380 SOUND 1,-5*V,N,3*D
                    await b.stmt(0.3);
                    await s.sound(2, -5 * V, N - 48, 3 * D);   // 1390 SOUND 2,-5*V,N-48,3*D
                    await b.stmt(0.3);
                } while (D !== 0.1);                       // 1400 UNTIL D=.1
            }
        }

        // 1490 DEFPROCerr: the entrance falls in
        async function procErr() {
            b.vdu(4); await b.stmt();                      // 1500 VDU 4
            b.vdu(12); b.newline(); await b.print(literals(p, 1510)[0]); b.newline();   // 1510 CLS:PRINT'" Rubble is falling"
            await b.stmt();
            if (b.point(648, 500) === 2) { b.vdu(4); return 'END'; }   // 1520
            gcol(0, 4); await b.stmt();                    // 1530 GCOL 0,4
            for (let Y = 433; Y <= 543; Y += 4) {          // 1540 FOR Y=433 TO 543 STEP 4
                for (let YY = 543; YY >= Y; YY -= 5) {     // 1550 FOR YY=543 TO Y STEP -5
                    const q = 1 + Math.floor(Math.random() * 60);   // 1570 Q=RND(60)
                    await b.stmt(0.24);
                    plot69(648 + q, YY); await b.stmt(0.2);   // 1580-1610
                    plot69(648 - q, YY); await b.stmt(0.2);
                    plot69(648 + q, YY); await b.stmt(0.2);
                    plot69(648 - q, YY); await b.stmt(0.2);
                    await b.stmt(0.25);                    // 1620 NEXT YY
                }
                move(588, Y); draw(708, Y); await b.stmt(0.4);   // 1630 MOVE 588,Y:DRAW 708,Y
            }
            b.vdu(4); await b.stmt();                      // 1650 VDU4
            await b.print(literals(p, 1660)[0]); b.newline();    // 1660 PRINT"and the ENTRANCE is now blocked..."
            await b.stmt();
            await b.stmt(NET.latency);                     // 1670 *BYE:END
            await b.printText('>');                              // back at BASIC's prompt, logged off
            return 'BYE';
        }
    }

    /** CaveSt: the credits scrolling across the CAVM7 screen */
    async function caveSt(b, P) {
        const p = P.CaveSt;
        const clock = b.clock;
        await b.load(p.bytes);                             // CHAIN"CAVEST"
        await b.stmt();                                    // 10 REM 16
        await b.stmt();                                    // 20 space%=FALSE
        b.vdu(22, 7); await b.stmt();                      // 30 MODE 7
        b.vdu(23, 0, 10, 255, 0, 0, 0, 0, 0, 0, 0, 0, 0); await b.stmt();   // 40 VDU 23,0,10,255,0;0;0;0;0
        await b.load(P.CavM7, 0x7c00);                     // 50 *LOAD CAVM7 7C00
        let S = literals(p, 60)[0];                        // 60 S$="   CAVE-PLUS (C) ..."
        await b.stmt();
        const row = 0x7c00 + 16 * 40 - SCREEN;
        let space = false;
        do {                                               // 70 REPEAT
            for (let A = 1; A <= S.length; A++) {          // 80 FOR A%=1 TO LEN(S$)
                const T = clock.TIME;                      // 90 T=TIME:REPEAT UNTIL TIME-T>20
                await clock.until(T + 21 + 0.05);
                await clock.vsync();                       // 100 *FX 19
                b.memory[row] = literals(p, 110)[0][0];    // 110 ?(&7C00+16*40)=ASC"(yellow)"
                const text = S.subarray(0, 38);            // 120 $(&7C00+16*40+1)=LEFT$(S$,38)
                b.memory.set(text, row + 1);
                b.memory[row + 1 + text.length] = 13;      //     $ puts a CR after the string
                b.dirty = true;
                await b.stmt(0.8);
                S = Uint8Array.from([...S.subarray(1), S[0]]);   // 130 S$=RIGHT$(S$,LEN(S$)-1)+LEFT$(S$,1)
                await b.stmt(0.8);
                if (await clock.inkey(0) === 32) { space = true; A = S.length; }   // 140 IF INKEY(0)=32 ...
                await b.stmt(0.3);                         // 150 NEXT
            }
        } while (!space);                                  // 160 UNTIL space%
        b.vdu(12); await b.stmt();                         // 170 CLS
    }

    /** MC and Check: the gear check, while CAVE comes over the network */
    async function mcCheck(b, P) {
        const mc = P.MC;
        const check = P.Check;
        const clock = b.clock;
        await b.load(mc.bytes);                            // CHAIN"MC"
        b.vdu(22, 7); await b.stmt();                      // 5 MODE7
        clock.flushKeys(); await b.stmt(0.3);              // 25 *FX15
        await b.stmt(0.3);                                 // 30 *FX 5 0
        await b.stmt(0.5);                                 // 90 *KEY 0 OLD|MRUN|M
        b.vdu(10, 13, 10, 13, 10, 13);                     // 91 PRINT'''"Check your gear before descending."'''
        await b.print(literals(mc, 91)[0]);
        b.vdu(10, 13, 10, 13, 10, 13, 10, 13);
        await b.stmt();
        await b.stmt(70);                                  // 92 FOR I%=&7800 TO &7BFF:!I%=0:NEXT
        b.memory.fill(0, MODE7_SCREEN - SCREEN, MODE7_SCREEN - SCREEN + 3);   //    the last !I% runs three bytes into the screen
        b.dirty = true;
        await b.print(literals(mc, 100)[0]);                     // 100 PRINT "Standby";:VDU 21:PROCCODE:VDU 6
        b.vdu(21);
        await b.stmt(87);                                  //     assembling the Econet code, twice
        b.vdu(6);
        await b.print(literals(mc, 110)[0]); b.newline();        // 110 PRINT". . . ."
        await b.stmt();
        await b.load(check.bytes);                         // 140 PAGE=&7000:CHAIN"CHECK"
        await b.stmt();                                    // 12 HIMEM=&78FF
        await b.print(literals(check, 14)[0]); b.newline();      // 14 PRINT"Checking your caving gear."
        await b.stmt();
        await b.stmt(64 * 0.15);                           // 85 FOR I%=&A00 TO &AFF STEP 4:!I%=0:NEXT
        await b.stmt(15);                                  // 100 PROCcompile
        await b.load(P.Cave.bytes);                        // 130 OSCLI"LOAD CAVE 1200"
        await b.print(literals(check, 132)[0]); b.newline();     // 132 PRINT"Don't try to BREAK out of CAVE"
        await b.print(literals(check, 133)[0]); b.newline();     // 133 PRINT"Always use the QUIT command"
        await b.stmt();
        await clock.inkey(200);                            // 134 a=INKEY(200)
        await b.stmt(25);                                  // 140 CALL check, and RUN
        await b.stmt(1);                                   // 170-190 *KEY0 RUN|M, *FX 15 255, *FX 138 0 128, VDU21:PAGE=&1200:END
        clock.flushKeys();
        b.vdu(21);
    }

    /** The start of CAVE, up to "Please enter your name" */
    async function caveStart(b, P, s) {
        const p = P.Cave;
        const clock = b.clock;
        await b.stmt(3);                                   // RUN, 10-92
        b.vdu(6); await b.stmt();                          // 30 VDU6:*NET
        b.vdu(22, 7);                                      // 140 MODE7:PRINTTAB(14,10);CHR$141;"CAVE-PLUS!";TAB(14,11);...
        const [big] = literals(p, 140);
        b.vdu(31, 14, 10, 141); await b.print(big);
        b.vdu(31, 14, 11, 141); await b.print(big);
        b.vdu(10, 13, 10, 13);
        clock.flushKeys(); await b.stmt();                 //     '':*FX15
        const notice = literals(p, 145);                   // 145 PRINT"Never press BREAK..."'"Use the QUIT command"''"Please wait.";
        await b.print(notice[0]); b.newline();
        await b.print(notice[1]); b.newline(); b.newline();
        await b.print(notice[2]);
        await b.stmt();
        await clock.inkey(200);                            //     Y=INKEY(200)
        await b.load(P.data);                              // 180-195 OPENIN"DATA", *L.DATA 7200
        await b.stmt(45);                                  // 200-270 reading the messages out of DATA
        await s.sound(1, -15, 200, 8);                     // 270 SOUND1,-15,200,8:SOUND1,-15,100,8
        await s.sound(1, -15, 100, 8);
        await b.stmt();                                    // 320 CLS: the login screen takes over
    }

    /**
     * *GOING: the farewell screen. Going is machine code, loaded at &3000,
     * whose first bytes call five routines in turn (&3010, &302E, &3036,
     * &3046, &3069). Its screen is the 1K at &307B. Timings from jsbeeb.
     */
    async function going(b, P) {
        const code = P.Going;
        await b.load(code);                                // *GOING runs it off the network
        await b.stmt(69);                                  // &3010: OSBYTE &12 (function keys reset), 512 times
        b.vdu(22, 7); await b.stmt();                      // &3023: VDU 22,7
        await b.stmt(NET.latency);                         // &302E: OSCLI "BYE", off the network
        await b.stmt(0.3);                                 // &3036: blanks the page at PAGE: no listing CAVE afterwards
        b.memory.set(code.subarray(0x7b, 0x7b + 1024), MODE7_SCREEN - SCREEN);   // &3046: OSBYTE &12, its screen to &7C00
        b.dirty = true;
        await b.stmt(1);
        await b.printText('BASIC');                        // &3069: OSCLI "BASIC": the OS prints the ROM's title,
        b.vdu(0); b.newline(); b.newline();                //   and BASIC its prompt
        await b.printText('>');
        await b.stmt();
    }

    // FNB (6110): the letters only, in capitals
    function fnb(text) {
        let out = '';
        for (const ch of text) {
            let l = ch.charCodeAt(0);
            if (l > 96 && l < 123) l -= 32;
            if (l > 64 && l < 91) out += String.fromCharCode(l);
        }
        return out;
    }

    // A$(1..F): the names of the objects and creatures, out of DATA.
    // CAVE reads (200-270) G$, H$, C$, F$ and E$ three times each, D$ six
    // times, then A$ and B$ for each of F=42 things.
    function thingNames(data) {
        const strings = latin1(data).split('\r');
        const names = [];
        for (let T = 0; T < 42; T++) names.push(strings[21 + 2 * T]);
        return names;
    }

    /**
     * CAVE, lines 320-630: the login screen. `session` connects it to the
     * server: exists(name) says whether a caver of that name is saved,
     * logIn(name, password) resolves { ok, newPlayer } or { code, message },
     * and credit holds the extra lines under the header (not in the
     * original). Resolves 'game' at line 630, where the game screen takes
     * over, or 'quit' for the name QUIT.
     */
    async function caveLogin(b, s, P, session) {
        const p = P.Cave;
        const clock = b.clock;
        const names = thingNames(P.data).map(fnb);
        const [title, from] = literals(p, 320);
        const pressSpace = async () => {                   // 6230 DEFPROCi
            b.vdu(31, 0, 23); await b.print(literals(p, 6230)[0]);
            while (await clock.get() !== 32) await b.stmt(0.2);
        };
        for (;;) {
            b.vdu(12);                                     // 320 CLS:PRINT"CAVE-PLUS (C) XOB 1988 Version 1.00"'"From CAVE (C) GJL WOTWECP 1985"
            await b.print(title); b.newline();
            await b.print(from); b.newline();
            for (const line of session.credit || []) { await b.print(bytesOf(line)); b.newline(); }
            await b.stmt();
            let name;
            for (;;) {
                b.newline();                               // 340 INPUT'"Please enter your name : "E$
                await b.print(literals(p, 340)[0]);
                name = fnb(await b.input());               //     E$=FNB(E$), so a space can't survive to 390
                await b.stmt(0.5);
                if (name === '' || name === 'ALL') continue;   // IFE$=""ORE$="ALL"THEN340
                if (name === 'QUIT') return 'quit';        // 370 IFE$="QUIT"THEN*GOING
                await b.stmt(names.length * 0.8);          // 380 FORT=1TOF:IFFNB(A$(T))=E$ PRINT"Try Again":GOTO340
                if (names.includes(name)) { await b.print(literals(p, 380)[0]); b.newline(); continue; }
                // 400 IFLENE$>7 PRINT"Please call yourself something smaller!":GOTO340
                // (for new names: cavers saved with longer ones can still come in)
                if (name.length > 7 && !(await session.exists(name))) {
                    await b.print(literals(p, 400)[0]); b.newline();
                    continue;
                }
                break;
            }
            let password;
            for (;;) {
                const [enter, colon] = literals(p, 420);   // 420 PRINT"Enter your password ";E$;" : ";:VDU21:INPUTG$:VDU6:PRINT:*FX 15
                await b.print(enter); await b.printText(name); await b.print(colon);
                b.vdu(21);
                password = await b.input();
                b.vdu(6); b.newline();
                clock.flushKeys();
                if (password.length < 4) {                 // 440 IFLENG$<4PRINT'"That is too short !":VDU7:GOTO420
                    b.newline(); await b.print(literals(p, 440)[0]); b.newline();
                    b.vdu(7);
                    continue;
                }
                break;
            }
            // 460-610: the caver's file on the server. CAVE compared only the
            // first four letters of the password; the server compares it all.
            const result = await session.logIn(name, password);
            if (result.ok) {
                if (result.newPlayer) {                    // 510 PRINTTAB(0,15);"Remember your password":A$=INKEY$200:GOTO630
                    b.vdu(31, 0, 15); await b.print(literals(p, 510)[0]);
                    await clock.inkey(200);
                }
                b.vdu(12);                                 // 630 CLS: the game screen takes over
                return 'game';
            }
            if (result.code === 'already_in' || result.code === 'cave_full') {
                // 630-800: the welcome, then the slot search finds you already
                // in (730: five seconds, nothing skips it) or no slot free (800)
                const [rule, , welcome, wizard] = literals(p, 630);
                b.vdu(12);
                b.vdu(31, 0, 6); await b.print(new Uint8Array(39).fill(rule[0]));
                b.vdu(31, 0, 23); await b.print(welcome);
                const [again, fresh] = literals(p, 660);
                await b.print(result.welcome === 'wizard' ? wizard : result.welcome === 'new' ? fresh : again); b.newline();
                if (result.code === 'already_in') {
                    const [, error, sorry] = literals(p, 730);
                    await b.print(error); b.newline();
                    await b.print(sorry); b.newline();
                    b.vdu(7);
                    await clock.until(clock.vt + 500);
                } else {
                    await b.print(literals(p, 800)[0]); b.newline();
                    await clock.inkey(100);
                }
                return 'quit';                             // *GOING
            }
            if (result.code === 'wrong_password') {        // 600 PRINT"Sorry; I know someone called"'L$;...:PROCi:GOTO320
                const [sorry, andThat, pw, tryAgain] = literals(p, 600);
                await b.print(sorry); b.newline();
                await b.printText(name); await b.print(andThat); b.newline();
                await b.print(pw); b.newline();
                await b.print(tryAgain); b.newline();
            } else if (result.code === 'try_again') {      // the server agreed with 380
                await b.print(literals(p, 380)[0]); b.newline();
            } else {                                       // not in the original: the server's own refusals
                await b.printText(result.message || 'Fail'); b.newline();
            }
            await pressSpace();
        }
    }

    // ------------------------------------------------------------------
    // Running it
    // ------------------------------------------------------------------

    function parseFiles(raw) {
        const P = {};
        for (const name of ['BANNER', 'CHEADER', 'CaveSt', 'MC', 'Check', 'Cave']) P[name] = basicProgram(raw[name]);
        P.CavM7 = raw.CavM7;
        P.SCENE = raw.SCENE;
        P.data = raw.data;
        P.Going = raw.Going;
        P.font = raw['os-font.bin'];
        return P;
    }

    /**
     * The whole sequence, from logging on to the login prompt.
     * Resolves 'login' when CAVE asks for a name, or 'bye' after the
     * entrance falls in (the original then left you logged off).
     */
    async function runSequence(b, s, P, { licensee } = {}) {
        await banner(b, P, licensee);
        const next = await cheader(b, P, s);
        if (next === 'BYE' || next === 'END') return 'bye';
        if (next === 'CAVEST') await caveSt(b, P);
        await mcCheck(b, P);
        await caveStart(b, P, s);
        return 'login';
    }

    // ------------------------------------------------------------------
    // The screen
    // ------------------------------------------------------------------

    const PALETTE = [[0, 0, 0], [255, 0, 0], [0, 255, 0], [255, 255, 0], [0, 0, 255], [255, 0, 255], [0, 255, 255], [255, 255, 255]];
    const CSS = PALETTE.map(([r, g, bl]) => `rgb(${r},${g},${bl})`);
    const TELETEXT_CHARS = { 0x23: '£', 0x5b: '←', 0x5c: '½', 0x5d: '→', 0x5e: '↑', 0x5f: '#', 0x60: '—', 0x7b: '¼', 0x7c: '‖', 0x7d: '¾', 0x7e: '÷', 0x7f: '■' };

    class Display {
        constructor(canvas, beeb, clock) {
            this.canvas = canvas;
            this.context = canvas.getContext('2d');
            this.beeb = beeb;
            this.clock = clock;
            this.phase = '';
            this.tile = document.createElement('canvas');
            this.tile.width = 12; this.tile.height = 20;
            this.tileContext = this.tile.getContext('2d');
            this.mode2 = document.createElement('canvas');
            this.mode2.width = 160; this.mode2.height = 256;
            this.mode2Context = this.mode2.getContext('2d');
            this.mode2Image = this.mode2Context.createImageData(160, 256);
            this.running = true;
            const frame = () => { if (!this.running) return; this.draw(); requestAnimationFrame(frame); };
            requestAnimationFrame(frame);
        }
        stop() { this.running = false; }

        draw() {
            const b = this.beeb;
            const fields = Math.floor(this.clock.wall() / 2);
            const flashHidden = fields % 64 < 16;              // the SAA5050's flash: off a quarter of the time
            const cursorOn = b.cursorVisible && ((fields >> 4) & 1) === 1;
            const phase = `${b.mode}/${flashHidden}/${cursorOn}/${b.x},${b.y}`;
            if (!b.dirty && phase === this.phase) return;
            b.dirty = false;
            this.phase = phase;
            if (b.mode === 7) this.drawMode7(flashHidden, cursorOn);
            else this.drawMode2();
        }

        size(width, height) {
            if (this.canvas.width !== width || this.canvas.height !== height) {
                this.canvas.width = width;
                this.canvas.height = height;
            }
            this.context.imageSmoothingEnabled = false;
        }

        drawMode2() {
            this.size(640, 512);
            const b = this.beeb;
            const pixels = this.mode2Image.data;
            for (let py = 0; py < 256; py++) {
                for (let px = 0; px < 160; px++) {
                    const colour = PALETTE[b.getPixel(px, py) & 7];
                    const o = (py * 160 + px) * 4;
                    pixels[o] = colour[0]; pixels[o + 1] = colour[1]; pixels[o + 2] = colour[2]; pixels[o + 3] = 255;
                }
            }
            this.mode2Context.putImageData(this.mode2Image, 0, 0);
            this.context.drawImage(this.mode2, 0, 0, 640, 512);
        }

        // The SAA5050 as the BBC drives it: a row after one with double
        // height shows the lower halves of its own double-height characters
        // and hides its normal ones
        drawMode7(flashHidden, cursorOn) {
            this.size(480, 500);
            const ctx = this.context;
            const memory = this.beeb.memory;
            const base = MODE7_SCREEN - SCREEN;
            let lowerHalf = false;
            for (let row = 0; row < 25; row++) {
                let fg = 7, bg = 0, graphics = false, separated = false, double = false, flash = false;
                let hold = false, held = 0x20, heldSeparated = false, rowDouble = false;
                for (let col = 0; col < 40; col++) {
                    const c = memory[base + row * 40 + col] & 0x7f;
                    // set-at
                    if (c === 0x1c) bg = 0;
                    else if (c === 0x1d) bg = fg;
                    else if (c === 0x1e) hold = true;
                    else if (c === 0x0c) { if (double) held = 0x20; double = false; }
                    else if (c === 0x19) separated = false;
                    else if (c === 0x1a) separated = true;
                    else if (c === 0x09) flash = false;
                    let shown = c;
                    let mosaic = graphics && (c & 0x20) !== 0;
                    let sep = separated;
                    if (c < 0x20) {
                        shown = hold && graphics ? held : 0x20;
                        mosaic = shown !== 0x20;
                        sep = heldSeparated;
                    } else if (mosaic) {
                        held = c; heldSeparated = separated;
                    }
                    const tileDouble = double;
                    const cellFlash = flash;
                    const cellFg = fg;
                    // set-after
                    if (c >= 0x01 && c <= 0x07) { fg = c; graphics = false; held = 0x20; }
                    else if (c >= 0x11 && c <= 0x17) { fg = c - 0x10; graphics = true; }
                    else if (c === 0x0d) { if (!double) held = 0x20; double = true; rowDouble = true; }
                    else if (c === 0x08) flash = true;
                    else if (c === 0x1f) hold = false;

                    this.drawCell(col, row, shown, mosaic, sep, cellFg, bg, tileDouble, lowerHalf,
                        (cellFlash && flashHidden) || (lowerHalf && !tileDouble));
                }
                lowerHalf = lowerHalf ? false : rowDouble;
            }
            const b = this.beeb;
            if (cursorOn && b.y < 25) {
                ctx.fillStyle = CSS[7];
                ctx.fillRect(b.x * 12, b.y * 20 + 18, 12, 2);
            }
        }

        drawCell(col, row, c, mosaic, separated, fg, bg, double, lowerHalf, hidden) {
            const t = this.tileContext;
            t.fillStyle = CSS[bg];
            t.fillRect(0, 0, 12, 20);
            if (!hidden && c !== 0x20) {
                t.fillStyle = CSS[fg];
                if (mosaic) {
                    const bits = (c & 0x1f) | ((c & 0x40) >> 1);
                    const xs = [[0, 6], [6, 12]];
                    const ys = [[0, 6], [6, 14], [14, 20]];
                    for (let i = 0; i < 6; i++) {
                        if (!(bits & (1 << i))) continue;
                        let [x0, x1] = xs[i % 2];
                        let [y0, y1] = ys[i >> 1];
                        if (separated) { x0 += 2; y1 -= 2; }
                        t.fillRect(x0, y0, x1 - x0, y1 - y0);
                    }
                } else {
                    t.font = '20px Bedstead';
                    t.textBaseline = 'top';
                    t.fillText(TELETEXT_CHARS[c] || String.fromCharCode(c), 0, 0);
                }
            }
            if (double && !hidden) {
                this.context.drawImage(this.tile, 0, lowerHalf ? 10 : 0, 12, 10, col * 12, row * 20, 12, 20);
            } else {
                if (double) { t.fillStyle = CSS[bg]; t.fillRect(0, 0, 12, 20); }
                this.context.drawImage(this.tile, col * 12, row * 20);
            }
        }
    }

    // ------------------------------------------------------------------
    // In the page
    // ------------------------------------------------------------------

    let filesPromise = null;
    function fetchFiles(base) {
        if (!filesPromise) {
            filesPromise = Promise.all(FILES.map(async (name) => {
                const response = await fetch(`${base}${name}`);
                if (!response.ok) throw new Error(`${name}: ${response.status}`);
                return [name, new Uint8Array(await response.arrayBuffer())];
            })).then((entries) => parseFiles(Object.fromEntries(entries)));
        }
        return filesPromise;
    }

    // Keys as the BBC sees them, CAPS LOCK on
    function bbcKey(event) {
        if (event.ctrlKey || event.metaKey || event.altKey) return event.ctrlKey && event.key.toLowerCase() === 'u' ? 21 : null;
        if (event.key === 'Enter') return 13;
        if (event.key === ' ') return 32;
        if (event.key === 'Backspace' || event.key === 'Delete') return 127;
        if (event.key.length !== 1) return null;
        const c = event.key.charCodeAt(0);
        if (c > 126) return null;
        return c >= 97 && c <= 122 ? c - 32 : c;
    }

    /**
     * Plays the sequence on `canvas`, then CAVE's login screen (see
     * caveLogin for `session`). Escape skips to the login (the original
     * disabled Escape). Resolves 'game', 'quit' or 'bye' (logged off with
     * the entrance blocked, after a key).
     */
    async function play(canvas, { base = '/static/intro/', licensee, soundEnabled = () => true, session, skipHint } = {}) {
        const P = await fetchFiles(base);
        const clock = new Clock();
        let audio = new AudioOutput(clock, soundEnabled);
        const sound = new SoundQueue(clock, audio);
        const beeb = new Beeb(clock, sound, P.font);
        const display = new Display(canvas, beeb, clock);
        await (document.fonts ? document.fonts.load('20px Bedstead') : Promise.resolve());
        let loggingIn = false;
        const onKey = (event) => {
            audio.wake();
            if (event.key === 'Escape') {
                event.preventDefault();
                if (!loggingIn) clock.aborted = true;
                return;
            }
            const code = bbcKey(event);
            if (code !== null) {
                event.preventDefault();
                clock.press(code, event.key.length === 1 ? event.key.charCodeAt(0) : code);
            }
        };
        const onClick = () => audio.wake();
        document.addEventListener('keydown', onKey, true);
        canvas.addEventListener('click', onClick);
        // Not in the original: a reminder that Escape skips, which a tap does too
        const skip = () => { audio.wake(); if (!loggingIn) clock.aborted = true; };
        if (skipHint) {
            skipHint.addEventListener('click', skip);
            skipHint.classList.add('visible');
        }
        try {
            try {
                if (await runSequence(beeb, sound, P, { licensee }) === 'bye') {
                    loggingIn = true;                      // logged off: nothing left to skip
                    if (skipHint) skipHint.classList.remove('visible');
                    clock.flushKeys();                     // a key starts again
                    await clock.get();
                    return 'bye';
                }
            } catch (e) {
                if (!(e instanceof Aborted)) throw e;
                // Skipped: silence what was queued, and CAVE starts on a clean screen
                audio.close(0);
                audio = new AudioOutput(clock, soundEnabled);
                audio.wake();
                sound.output = audio;
                sound.channels = [[], [], [], []];
                clock.aborted = false;
                clock.flushKeys();
                beeb.vduDisabled = false;
                beeb.command = null;
                beeb.setMode(7);
            }
            loggingIn = true;
            if (skipHint) skipHint.classList.remove('visible');
            return await caveLogin(beeb, sound, P, session);
        } finally {
            audio.close(2000);   // let CAVE's notes finish
            document.removeEventListener('keydown', onKey, true);
            canvas.removeEventListener('click', onClick);
            if (skipHint) {
                skipHint.removeEventListener('click', skip);
                skipHint.classList.remove('visible');
            }
            display.stop();
        }
    }

    /** The GOING screen on `canvas`, until a key is pressed */
    async function goodbye(canvas, { base = '/static/intro/', soundEnabled = () => true, restartHint } = {}) {
        const P = await fetchFiles(base);
        const clock = new Clock();
        const audio = new AudioOutput(clock, soundEnabled);
        const beeb = new Beeb(clock, new SoundQueue(clock, audio), P.font);
        const display = new Display(canvas, beeb, clock);
        await (document.fonts ? document.fonts.load('20px Bedstead') : Promise.resolve());
        const onKey = (event) => {
            const code = bbcKey(event);
            if (code !== null || event.key === 'Escape') { event.preventDefault(); clock.press(code ?? 27); }
        };
        document.addEventListener('keydown', onKey, true);
        // Not in the original: a reminder, which a tap answers too
        const tap = () => clock.press(32);
        try {
            await going(beeb, P);
            clock.flushKeys();
            if (restartHint) {
                restartHint.addEventListener('click', tap);
                restartHint.classList.add('visible');
            }
            await clock.get();                             // logged off at BASIC's prompt: a key logs on again
        } finally {
            if (restartHint) {
                restartHint.removeEventListener('click', tap);
                restartHint.classList.remove('visible');
            }
            audio.close(0);
            document.removeEventListener('keydown', onKey, true);
            display.stop();
        }
    }

    const CaveIntro = {
        play,
        goodbye,
        // For the tests: the machine without a page
        Clock, Beeb, SoundQueue, parseFiles, runSequence, basicProgram, literals, dataItems, fnb, thingNames, COST, NET, PITCH_PERIOD,
        stages: { banner, cheader, caveSt, mcCheck, caveStart, caveLogin, going },
    };
    if (typeof module !== 'undefined' && module.exports) module.exports = CaveIntro;
    else global.CaveIntro = CaveIntro;
})(typeof window !== 'undefined' ? window : globalThis);
