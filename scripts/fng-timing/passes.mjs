// How fast CAVE's key-wait loop (FNG, lines 1420-1570) runs, and how often
// creatures strike, with CAVE's own PROCEA and PROCQ in a BBC B. PROCO and
// PROCI are counted, not run, so the creatures stay put.
//
//   JSBEEB=/path/to/jsbeeb node passes.mjs
//
// Needs jsbeeb's runtime dependencies: npm install --omit=dev in it.
// Results (activity 2, emulated seconds):
//   no creature here             11.4 passes a second
//   one snake here      60 s:  447 passes,  4 blows
//   Troll here         200 s: 1489 passes,  7 blows, 2 moves
//   Troll, annoyed     120 s:  888 passes, 41 blows
//   four snakes here   120 s:  445 passes, 11 blows
// So a pass is 88 ms, plus 46 ms for each live creature in the room
// (server/main.py PASS_SECONDS), and the blows match RND(n)<=activity.
const jsbeeb = process.env.JSBEEB;
if (!jsbeeb) throw new Error("Set JSBEEB to a jsbeeb checkout");
const { TestMachine } = await import(`${jsbeeb}/src/test-machine.js`);
const props = { 17: "B30005030060002004H080", 25: "B20004060050010006H035", 26: "B20004060050010006H035", 27: "B20004060050010006H035", 28: "B20004060050010006H035" };
async function bench(label, inRoom, secs, aggressive = false) {
  const m = new TestMachine("B-DFS1.2");
  await m.initialise(); await m.runUntilInput();
  const setB = Object.entries(props).map(([t, p]) => `B$(${t})="${aggressive ? "A" + p.slice(1) : p}":A$(${t})="X${t}"`).join(":");
  const place = inRoom.map((t) => `!(&A00+${t}*4)=50*&100+1`).join(":");
  // CAVE's FNG lines 1420-1570 and PROCEA 2860-2940 as written; PROCQ as 3250; PROCO/PROCI counted, not moving
  await m.loadBasic(`10 Z=15:F=42:c=&A04+F*4:B=1:V=1:D=40:M=0:A=&70:?A=1:?&A01=0:?&7700=0:N%=0:Q%=0:W%=0:b=70
15 DIM A$(42),B$(42):FOR T=1 TO 42:B$(T)="B00000000000002004H080":A$(T)="Y":NEXT
20 FOR T=&A04 TO &AFC STEP 4:!T=50*&100+50:NEXT:?&A00=2
25 ${setB}
26 ${place || "REM"}
30 S=TIME
40 A$=INKEY$0:IF?&A01<>0 GOSUB 200
50 IF V>1 AND RND(25)-1<V A$=CHR$(64+RND(26))
60 IF V>1 AND RND(25)-1<V A$=""
70 IFV>1 V=V-.001
80 IF?A=0 PRINT"X"
90 OH=D:IFM D=D-0.05
100 IF M AND INT D<INT OH PRINT"P"
110 IF D<5 AND RND(20)=1 PRINT"Q"
120 IFD<=0 PRINT"R"
130 PROCEA:IF ?&7700<1 OR ?&7700>13 THEN 150
140 Q%=Q%+1
150 ?&7700=0:IFA$<>""THEN 180
160 N%=N%+1:IF TIME-S<${secs * 100} GOTO 40
170 PRINT"PASSES ";N%;" ATTACKS ";Q%;" MOVES ";W%:?&71=1:END
180 GOTO 160
200 RETURN
2860 DEFPROCEA:FOR T=&A04+4*Z TO c STEP 4:IF ?T<>B NEXT:ENDPROC
2880 IF !T<256 AND !T>=0 NEXT:ENDPROC
2890 K$=B$((T-&A00)/4):N$=A$((T-&A00)/4):Q=RND(VAL MID$(K$,2,3)):IF Q<=?&A00 AND Q>=1 PROCQ
2910 Q=RND(VAL MID$(K$,5,3)):IF LEFT$(K$,1)="A" AND Q<=?&A00 AND Q>=1 PROCQ
2920 Q=RND(100*VAL MID$(K$,8,3)):IF Q<=?&A00 AND Q>=1 PROCO(T,B,RND(b))
2930 Q=RND(10*VAL MID$(K$,8,3)):IF Q<=?&A00 AND Q>=1 PROCI(T,B,"")
2940 NEXT:ENDPROC
3250 DEFPROCQ:?&7700=VAL MID$(K$,14,2):?&7701=0:?&7702=VAL MID$(K$,16,3)+RND(VAL MID$(K$,16,3))/2:$&7703="The "+A$((T-&A00)/4):ENDPROC
3350 DEFPROCO(T,u,d):W%=W%+1:ENDPROC
3460 DEFPROCI(T,u,Q$):W%=W%+1:ENDPROC
`);
  m.startCapture(); await m.type("RUN");
  let i; for (i = 0; i < secs * 8 && m.readbyte(0x71) !== 1; i++) await m.runFor(400000);
  const all = m.drainText({ raw: true }); const out = all.trim().split("\n").filter((l) => l.includes("PASSES")).pop() || JSON.stringify(all.slice(-200));
  console.log(label.padEnd(28), out);
}
await bench("no creature here", [], 30);
await bench("one snake here", [25], 60);
await bench("Troll here", [17], 200);
await bench("Troll here, annoyed", [17], 120, true);
await bench("four snakes here", [25, 26, 27, 28], 120);
