; ============================================================================
; GOING - the farewell screen (*GOING)
; ============================================================================
; Machine code, loaded and run at &3000.  CAVE runs it for QUIT (and the
; name QUIT at its login).  Disassembled from original/cave-plus/original/Going
; and checked in jsbeeb (see docs/LOADING-SEQUENCE.md).  An earlier version of
; this file misread several of the calls.
; ============================================================================

&3000   JSR &3010           ; reset the function keys, then MODE 7
        JSR &302E           ; *BYE
        JSR &3036           ; blank the page at PAGE
        JSR &3046           ; the farewell screen
        JSR &3069           ; *BASIC
        RTS

&3010   LDY #&00            ; 256 times over...
loop    TYA
        PHA
        LDA #&12            ; ...OSBYTE &12 (*FX 18: reset the function keys),
        JSR &FFF4           ;    twice.  It takes 0.69 s: the old screen stays
        LDA #&12            ;    up meanwhile
        JSR &FFF4
        PLA
        TAY
        INY
        BNE loop
&3023   LDA #&16            ; VDU 22,7: MODE 7
        JSR &FFEE
        LDA #&07
        JSR &FFEE
        RTS

&302E   LDX #&71            ; OSCLI "BYE" (at &3071): log off the Econet
        LDY #&30
        JSR &FFF7
        RTS

&3036   LDA &18             ; PAGE's high byte
        STA &71
        LDA #&00
        STA &70
        LDY #&00
loop2   STA (&70),Y         ; zero the 256 bytes at PAGE: the start of CAVE,
        INY                 ; so it can't be listed or run again
        BNE loop2
        RTS

&3046   LDA #&12            ; OSBYTE &12 once more
        JSR &FFF4
        LDY #&00
loop3   LDA &307B,Y         ; copy the 1K at &307B to the screen at &7C00
        STA &7C00,Y
        LDA &317B,Y
        STA &7D00,Y
        LDA &327B,Y
        STA &7E00,Y
        LDA &337B,Y
        STA &7F00,Y
        INY
        BNE loop3
        RTS

&3069   LDX #&75            ; OSCLI "BASIC" (at &3075): enter BASIC.  The OS
        LDY #&30            ; prints the ROM's title, "BASIC", at the top left,
        JSR &FFF7           ; and BASIC its prompt, ">", two lines down
        RTS

&3071   EQUS "BYE",13
&3075   EQUS "BASIC",13

&307B   ; The screen (1K, the last 24 bytes off the bottom):
        ;   row 7,  col 9:  {cyan} You have just left..
        ;   row 9,  col 14: {double}{red}  CAVE
        ;   row 10, col 14: {double}{red}  CAVE      (the lower half)
        ;   row 12, col 8:  {cyan} (C) 1985 XOB Partners.
        ; The text is stored with bit 7 set, which teletext ignores.
