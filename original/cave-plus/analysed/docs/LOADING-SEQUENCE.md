# The loading sequence

What a player saw on the Econet between `!BOOT` and CAVE asking for their name, and how the web version recreates it (`static/js/intro.js`, from 1.2.0).

## The programs

| Step | Program | What it does |
|---|---|---|
| 1 | `!BOOT` | `*LOAD BANNER 1400`, `PAGE=&1400`, `OLD`, `RUN` |
| 2 | `BANNER` | MODE 7 licence screen: blue frame, "XOB" tab, the licensee's name, "is pleased to be licensed to present", CAVE-PLUS in yellow mosaics, the warning about prosecution. Five seconds or a key, then `EXEC PRINT`, which holds `CH."CHEADER"` |
| 3 | `CHEADER` | "Have you played CAVE-PLUS before?" in double height. **Y** goes straight to `MC`. **T** chains `TOWER`, which isn't on the disc (see below). Anything else shows "Advice from an aged caver ...", a ten-line rhyme, and waits for SPACE |
| 4 | `CHEADER` | MODE 2. Nine characters are defined from `DATA` (240-248: the caver's helmet, two pairs of body and legs, two pairs of bat wings), then `SCENE` is loaded straight into screen memory: mountains, moon, stars, the doorway on its pyramid of bricks, "ENTRANCE TO CAVE" |
| 5 | `CHEADER` | A bat flaps across (EOR plotting, a chirp each beat) and drops into the doorway. "You are entering the noisome darknesses of CAVE!" in red on white. The opening of Bach's Toccata in D minor, three times, an octave lower each time, in two voices an octave apart. The caver walks to the steps, climbs them with a footstep each stride, and sinks out of sight through the door |
| 6 | `CaveSt` | `*LOAD CAVM7 7C00`: the teletext title screen (dripping rock, a goblin, "Cave", a crocodile). The credits scroll along row 16 until SPACE |
| 7 | `MC` | "Check your gear before descending.", "Standby. . . ." while it assembles its Econet code, then chains `CHECK` |
| 8 | `Check` | "Checking your caving gear.", loads CAVE, "Don't try to BREAK out of CAVE" and "Always use the QUIT command" (flashing), two seconds, checksums CAVE, runs it |
| 9 | `Cave` | "CAVE-PLUS!" in green double height, "Never press BREAK while running CAVE.", "Please wait.", two seconds, loads `DATA`, two notes |
| 10 | `Cave` | The login screen, lines 320-630 (below) |

The web version runs all of this, then hands over to its game screen at CAVE's line 630.

### The login screen

Line 320 clears the screen and prints two lines: "CAVE-PLUS" in red, "(C)" in white, "XOB 1988" in green, "Version 1.00" in red; then "From CAVE", "(C)", "GJL WOTWECP 1985" in the same colours. Line 340 asks "Please enter your name : " with the OS's line editor, echoed in capitals (CAPS LOCK is on). Then:

- `FNB` keeps the letters only, in capitals. So "Tom Smith" is TOMSMITH, and line 390's check for a space (with "I'll call you ...") can never fire.
- A blank name, or ALL, asks again. QUIT runs `*GOING`.
- The name of any of the 42 objects and creatures in `DATA` gets "Try Again".
- More than 7 letters: "Please call yourself something smaller!".
- "Enter your password NAME : ", with VDU 21 on so nothing shows. Fewer than 4 characters: "That is too short !" and a beep (VDU 7: channel 3, pitch 101, 0.3 seconds), and it asks again.
- A new caver gets "Remember your password" (red, yellow, green) at row 15, wherever that falls among the lines above, for two seconds.
- A wrong password: "Sorry; I know someone called", the name, "and that is not the", "password.", "Try again", then "Press SPACE BAR to continue" on row 23, and back to the top.
- Line 630 clears the screen for the game.

Every re-prompt prints below the last, so the screen fills as it goes.

### Keys

- **Y** at the question skips steps 4 to 6. Anything else gets the rhyme.
- **Q** during the animation turns its sound off (`*FX 210 1`). The keys are read by `INKEY`, so another key pressed then is swallowed, and pressing any key during the caver's walk hurries him along (`A=INKEY(15)`).
- **T** at the question: `CHAIN"TOWER"` fails with "Not found", and CHEADER's `ON ERROR ee=-1:GOTO 140` carries on into MODE 2 with `ee` set. Once `SCENE` is in, line 250 calls `PROCerr`: "Rubble is falling", blue rubble fills the doorway from the bottom up, "and the ENTRANCE is now blocked...", `*BYE`. TOWER was presumably another game on the same network. The web version shows this too, and starts again from the banner when a key is pressed.
- **Escape** was disabled (`*FX 200 3`). In the web version it skips to the login screen.

### Leaving: GOING

QUIT (or QUIT as a name at the login) runs `*GOING`, machine code in `Going` (`Going.asm` has the disassembly). It resets the function keys 512 times over, which keeps the old screen up for 0.69 s, then MODE 7, `*BYE` to log off, blanks the start of CAVE in memory so it can't be listed, and copies its own screen in whole: "You have just left.." in cyan, CAVE in red double height, "(C) 1985 XOB Partners." in cyan. Last, `*BASIC`: the OS prints "BASIC" at the top left and BASIC its prompt, ">", two lines down, where the cursor flashes. The station is logged off; the next player logged on and `!BOOT` started it all again. In the web version a key does that.

## How it was recreated

The programs are translated statement by statement in `static/js/intro.js`, with the BASIC line numbers in its comments. The data all comes from the original files, copied to `static/intro/`: the screens (`SCENE`, `CavM7`), and the strings and `DATA` read out of the tokenised programs. Under the translation is a small model of the BBC: MODE 2 and MODE 7 screen memory, the VDU drivers these programs call (text and graphics cursors, windows, `GCOL` actions, `PLOT`, user-defined characters, the cursor register), the OS sound queue, and the centisecond clock.

It was checked against the original programs running in [jsbeeb](https://github.com/mattgodbolt/jsbeeb), a BBC Micro emulator, from a disc image of the original files (`scripts/intro-reference/`). The emulator logged every character sent to the VDU, every `SOUND` and every write to the sound chip, with its time, and the screen memory every hundredth of a second. The same run of the web version's model, on a simulated clock, gives the same logs to compare:

- The VDU output is the same, byte for byte, apart from the file system's own messages.
- Every MODE 2 frame the web version settles on is identical, byte for byte, to a frame of the original. Each MODE 7 screen is identical (banner, question, rhyme, credits, the gear check).
- The animation keeps time with the original to within 0.05 s over its 22 seconds. The rubble takes 7.2 s against the original's 7.1.
- The notes of the tune start at the same hundredth of a second on both channels.

### What was found on the way

- **Pitch.** The OS turns `SOUND` pitch 0-255 into a tone period through a table, read off the sound chip (`PITCH_PERIOD` in `intro.js`). It also adds the channel number less one to the period, so that two channels playing the same note don't cancel each other out.
- **The sound queue.** A channel holds five notes waiting. A sixth `SOUND` waits until one starts. A note that finds its channel idle starts at the next centisecond and lasts a centisecond less than asked, because the OS counts its duration in twentieths from the tick after.
- **Plotting speed.** A character plotted at the graphics cursor (VDU 5) in MODE 2 takes 2.4 ms plus 0.18 ms for each pixel set, so the bat's thin wings draw in half the time of its body. Plotting is most of what sets the animation's pace, along with `PROCT`'s waits.
- **Double height.** On the BBC the row after one with double height shows the lower halves of *its own* double-height characters and hides the rest. Programs print a double-height line twice for that reason.
- **Leftovers.** CaveSt's `$(&7C00+641)=LEFT$(S$,38)` puts a carriage return after the credits, which teletext reads as a double-height code at the end of row 16 (nothing shows). MC's `FOR I%=&7800 TO &7BFF:!I%=0` writes three bytes past its end, into the top-left of the screen (nothing shows either). `CavM7` still has "User:010" in its top row, from whoever saved the screen; it barely shows among the drips.
- **The licensee.** This copy of BANNER names "StarDot Forum : stardot.org.uk", which put its own name there when it shared the disc. MC has a comment "for William Harding Technology Centre". The web version shows `intro_licensee` from `config.json`, `cave.extricate.org` by default.

### What is estimated

- **Econet loading speed.** No Econet capture: files load at about 8K a second after a tenth of a second to find them (`NET` in `intro.js`). The emulator used a disc drive.
- **CAVE's start.** CAVE can't run in the emulator without a file server, so the time it takes to read its messages out of `DATA` (step 9) is an estimate. The rest of steps 7 and 8 was timed in the emulator.

## Departures from the original

- Escape skips to the login screen.
- The licensee is configurable.
- The bezel's sound button silences it.
- The MODE 2 text uses the BBC's own character set (`static/intro/os-font.bin`, from the MOS 1.20 ROM). The MODE 7 text uses the Bedstead font, like the rest of the web version.
- After the GOING screen, a key starts the sequence again, as logging on again did. The GOING screen used to say "Press any key to start again..."; the original has only BASIC's prompt.
- On the login screen: two extra lines under the header, in its colours, credit the web version and give its version.
- The 7-letter limit is for new names only, so cavers saved with longer names can still log in.
- CAVE compared only the first four letters of a password, and ignored case and anything that wasn't a letter. The server compares the whole password.
- The server's own refusals, such as a caver who is in CAVE already, are printed in CAVE's style, followed by "Press SPACE BAR to continue".
- Logging in alone doesn't start the cave again: CAVE's line 700 reloaded OBJINIT then, but this version keeps the cave's state while nobody is in it.
