@ live.s: the terrain orbit rendered on the ARM, frame by frame (render.s),
@ and streamed to the host (host/hframe.asm) through R1, raw: per frame a
@ line count (at most 254), then x0 y0 x1 y1 per line, then the cells to
@ clear (dirty.s: those the frame two back touched); &FF to stop.
@
@ The build (phgame.live) defines the layout: GEOM (where the geometry blob
@ must sit, its pointers being absolute), CTX, STACK_TOP, WORK and WORK_END
@ (the per-frame caches, cleared once), SQUARES, NPOSES, LOOPS (0: for
@ ever), CTX_BYTES and CTX_LINES (phgame.armgeom.CTX). With FLY, the frames
@ follow the ship (flight.s) instead of the recorded orbit's poses, flown by
@ the keys the host sends through R2, or with DEMO by demo_keys.
@
@ With SESSION (the play discs' game, LOOPS 0), games without end, between the
@ host's MODE 7 screens (host/session.asm): at the start the program keeps a copy
@ of itself as loaded (start to _end) at SNAPSHOT, and sends MAGIC_GAME rather
@ than MODE 2 and MAGIC; then it waits for GO (&FF) through R2, any other byte
@ there (a key left over) ignored, and plays. GAME OVER up for OVER_FRAMES, it
@ sends a line count of &FF and the score (three bytes, low first, at most
@ 999999), puts its copy back over itself (every table, block and variable as
@ loaded: a new game, as new_game and Ship.start make it), starts afresh and
@ waits for GO again. Escape (QUIT through R2, as keys) ends a game at once, its
@ score nothing, as Planetoid's quit.

        .equ    TUBE, 0x1000000
        .equ    R1STATUS, 0x00
        .equ    R1DATA, 0x04
        .equ    R2STATUS, 0x08
        .equ    R2DATA, 0x0C
        .equ    MAGIC, 0xFE
        .equ    MAGIC_GAME, 0xFD        @ (SESSION) the host's session.asm
        .equ    GO, 0xFF                @ (SESSION) the host's word to play, through R2
        .equ    QUIT, 0x0F              @ (SESSION) the host's keys byte for Escape (Z X K M alone: never sent
                                        @ for keys; nor GO)
        .equ    BOMB, 0x07              @ the host's for Shift pressed (Z X K alone: never sent for keys):
                                        @ a smart bomb, KEY_BOMB with the keys held, a frame
        .equ    OVER_FRAMES, 25         @ (SESSION) GAME OVER up 2 s (Planetoid's 100 frames at 50 Hz)
        .equ    POSE_BYTES, 48          @ eye (3 words), then the basis (9): CTX + 4 onwards

        .text
        .global start, geom_blob, pump, frame, rendered, dirtied, drained
start:
        ldr     r13, =STACK_TOP
        .ifdef  SESSION
        ldr     r0, =start              @ a copy of the program as loaded, for each new game
        ldr     r1, =SNAPSHOT
        bl      copy_program
        .endif
        ldr     r11, =SQUARES
        bl      init_squares
        bl      fresh
        mov     r12, #TUBE
        .ifdef  SESSION
        mov     r0, #MAGIC_GAME         @ the host's session: its screens, then GO
        bl      put
        b       session_go
        .else
        ldr     r4, =vdu_setup          @ MODE 2, cursor off, then take R1
        mov     r5, #vdu_setup_end - vdu_setup
3:      ldrb    r0, [r4], #1
        bl      put
        subs    r5, r5, #1
        bne     3b
        mov     r0, #MAGIC
        bl      put
        mov     r8, #LOOPS
        b       orbit
        .endif

@ The program's state as it starts: the caches' stamps clear, the context, and (FLY) the
@ blocks' pointers to one another. Corrupts R0-R9, R12.
fresh:
        ldr     r0, =WORK               @ the caches' stamps start clear
        ldr     r1, =WORK_END
        mov     r2, #0
        mov     r3, #0
        mov     r4, #0
        mov     r5, #0
        mov     r6, #0
        mov     r7, #0
        mov     r8, #0
        mov     r9, #0
1:      stmia   r0!, {r2-r9}
        cmp     r0, r1
        blo     1b
        ldr     r0, =ctx_template       @ the context: pointers and constants
        ldr     r1, =CTX
        mov     r12, #CTX_BYTES / 32
2:      ldmia   r0!, {r2-r9}
        stmia   r1!, {r2-r9}
        subs    r12, r12, #1
        bne     2b
        .ifdef  FLY
        ldr     r0, =radial_blob        @ the ship looks up the ground beneath it
        ldr     r1, =flight_block
        str     r0, [r1, #FL_RADIAL]
        ldr     r0, =game_block + G_HUMANS @ the humans drawn on the ground: those the game says
        ldr     r1, =human_states
        str     r0, [r1]
        ldr     r0, =game_block + G_PRESENT @ the motherships drawn: those the game has present,
        ldr     r1, =ms_present         @ where it has them
        str     r0, [r1]
        ldr     r0, =game_block + G_MSGEOM
        ldr     r1, =ms_geom
        str     r0, [r1]
        ldr     r0, =game_block + G_WHITE @ white: those the game flashes
        ldr     r1, =ms_white
        str     r0, [r1]
        .endif
        mov     pc, r14

        .ifdef  SESSION
session_go:                             @ GO from the host (R12 = TUBE): a game
        ldrb    r0, [r12, #R2STATUS]
        tst     r0, #0x80
        beq     session_go
        ldrb    r0, [r12, #R2DATA]
        cmp     r0, #GO
        bne     session_go
        mov     r8, #LOOPS
        b       orbit

quit:                                   @ Escape (QUIT from the host, at a frame's start, the
        ldr     r0, =game_block         @ last frame all sent): as Planetoid's, the game ends at
        mov     r1, #0                  @ once, its score nothing
        str     r1, [r0, #G_SCORE]
game_over:                              @ GAME OVER shown OVER_FRAMES: the end, and the score
        mov     r12, #TUBE
        mov     r0, #0xFF
        bl      put
        ldr     r2, =game_block
        ldr     r2, [r2, #G_SCORE]
        ldr     r3, =999999
        cmp     r2, r3
        movhi   r2, r3
        and     r0, r2, #0xFF
        bl      put
        mov     r0, r2, lsr #8
        and     r0, r0, #0xFF
        bl      put
        mov     r0, r2, lsr #16
        bl      put
        ldr     r0, =SNAPSHOT           @ the program as it was loaded, back (this code
        ldr     r1, =start              @ the same), and afresh
        bl      copy_program
        ldr     r13, =STACK_TOP
        bl      fresh
        mov     r12, #TUBE
        b       session_go

@ The program, start to _end (in 32-byte blocks), from R0 to R1. Corrupts R0-R10.
copy_program:
        ldr     r2, =_end
        ldr     r3, =start
        sub     r2, r2, r3
1:      ldmia   r0!, {r3-r10}
        stmia   r1!, {r3-r10}
        subs    r2, r2, #32
        bgt     1b
        mov     pc, r14
over_frames:
        .word   0                       @ frames GAME OVER has been up
        .endif
orbit:
        mov     r7, #0                  @ the pose
frame:
        ldr     r10, =CTX
        ldr     r0, [r10]               @ a new frame stamp
        add     r0, r0, #1
        str     r0, [r10]
        .ifdef  FLY
        stmfd   r13!, {r7, r8}          @ the ship flies two ticks, and the camera follows it
        ldr     r12, =flight_block
        .ifndef DEMO
        mov     r0, #TUBE               @ the host's keys, if it has sent new ones
        ldrb    r1, [r0, #R2STATUS]
        tst     r1, #0x80
        beq     2f
        ldrb    r1, [r0, #R2DATA]
        .ifdef  SESSION
        cmp     r1, #QUIT               @ Escape: the game abandoned
        beq     quit
        .endif
        cmp     r1, #BOMB               @ Shift: a smart bomb, the keys as they were
        ldreq   r1, [r12, #FL_KEYS]
        orreq   r1, r1, #KEY_BOMB
        str     r1, [r12, #FL_KEYS]
2:
        .endif
        ldr     r0, =game_block         @ only while the ship flies (not dead, lives left),
        ldr     r1, [r0, #G_DEAD]       @ and not in the tally (the world frozen)
        ldr     r2, [r0, #G_LIVES]
        cmp     r1, #0
        bne     1f
        cmp     r2, #0
        beq     1f
        ldr     r1, [r0, #G_PHASE]
        cmp     r1, #PHASE_TALLY
        beq     1f
        .ifdef  DEMO
        bl      demo_keys
        bl      flight_tick
        bl      demo_keys
        bl      flight_tick
        .else
        bl      flight_tick
        bl      flight_tick
        .endif
1:      bl      camera_pose
        ldr     r12, =game_block        @ the game's frame: the ship, the raiders, the humans
        ldr     r1, =radial_blob
        ldr     r2, =flight_block
        bl      game_frame
        ldr     r0, =flight_block       @ (a smart bomb: this frame only)
        ldr     r1, [r0, #FL_KEYS]
        bic     r1, r1, #KEY_BOMB
        str     r1, [r0, #FL_KEYS]
        ldmfd   r13!, {r7, r8}
        .else
        ldr     r0, =poses              @ the recorded orbit's next pose
        add     r0, r0, r7, lsl #5
        add     r0, r0, r7, lsl #4
        add     r9, r10, #4
        ldmia   r0!, {r1-r6}
        stmia   r9!, {r1-r6}
        ldmia   r0, {r1-r6}
        stmia   r9, {r1-r6}
        .endif
        .ifdef  FLY
        ldr     r0, =game_block         @ the screen's top: below the HUD while it shows
        ldr     r0, [r0, #G_HUD]
        cmp     r0, #0
        movne   r0, #HUD_TOP
        str     r0, [r10, #CTX_TOP]
        ldr     r0, =game_block         @ the far cull: while the planetoid is gone
        ldr     r0, [r0, #G_GONE]
        cmp     r0, #0
        ldrne   r0, =MS_FAR
        str     r0, [r10, #CTX_FAR]
        .endif
        stmfd   r13!, {r7, r8}
        .ifdef  FLY
        ldr     r0, =game_block         @ the tally: none of the world
        ldr     r0, [r0, #G_PHASE]
        cmp     r0, #PHASE_TALLY
        beq     tally_frame_lines
        ldr     r0, =game_block         @ the planetoid gone: no terrain
        ldr     r0, [r0, #G_GONE]
        cmp     r0, #0
        beq     0f
        bl      space_render
        b       rendered
0:
        .endif
        bl      render_frame
rendered:
        .ifdef  FLY
        bl      mothership_lines        @ the motherships' lines, after the terrain's,
        ldr     r8, =game_block         @ their wrecks, and their great beams
        bl      wreck_lines
        ldr     r8, =game_block
        bl      beam_lines
        ldr     r8, =game_block         @ and their sweeping beams (issue #5)
        bl      sweep_lines
        ldr     r9, =sprites            @ the sprites: the humans in sight, far to near,
        mov     r0, #0                  @ then the ship
        str     r0, [r9]
        ldr     r12, =radial_blob
        bl      human_sprites
        ldr     r9, =sprites            @ the raiders and their captives, then all far to near
        ldr     r12, =radial_blob
        ldr     r8, =game_block
        ldr     r7, =flight_block
        bl      object_sprites
        ldr     r8, =game_block         @ the ground cross and the explosions' particles
        ldr     r7, =flight_block
        bl      effect_lines
        ldr     r8, =game_block         @ the range brackets about the raiders in the middle
        ldr     r7, =flight_block
        bl      bracket_lines
        ldr     r8, =game_block         @ the scanner and HUD, while they show
        ldr     r0, [r8, #G_HUD]
        cmp     r0, #0
        ldrne   r7, =flight_block
        blne    hud_lines
        ldr     r0, =game_block         @ the ship, if shown (it blinks while invulnerable)
        ldr     r0, [r0, #G_SHOWN]
        cmp     r0, #0
        beq     2f
        ldr     r9, =sprites
        ldr     r12, =flight_block
        bl      ship_sprite
2:      ldr     r0, =game_block         @ the aiming reticle, while the ship flies
        ldr     r1, [r0, #G_DEAD]
        cmp     r1, #0
        bne     no_reticle
        ldr     r1, [r0, #G_LIVES]
        cmp     r1, #0
        beq     no_reticle
        ldr     r9, =sprites
        ldr     r12, =flight_block
        bl      reticle_sprite
no_reticle:
        ldr     r9, =sprites            @ the ship's shrapnel, as it dies
        ldr     r8, =game_block
        bl      shrapnel_sprites
        ldr     r9, =sprites            @ Planetoid's floating scores, on top
        ldr     r8, =game_block
        bl      popup_sprites
        ldr     r9, =sprites            @ the battle in space's words
        ldr     r8, =game_block
        ldr     r7, =flight_block
        bl      space_text_sprites
        ldr     r8, =game_block         @ the debris, in the room the lines have left
        bl      debris_lines
        ldr     r8, =game_block         @ last of the lines: the palette's settings
        bl      palette_lines
        b       sprited
tally_frame_lines:                      @ the tally: no terrain, motherships or objects;
        ldr     r0, [r10, #CTX_LINES]   @ its words, numbers and humans (sprites); the HUD
        mov     r1, #0                  @ while it shows; the palette's settings
        str     r1, [r0], #4
        str     r0, [r10, #CTX_LPTR]
        ldr     r9, =sprites
        str     r1, [r9]
        ldr     r8, =game_block
        bl      tally_sprites
        ldr     r8, =game_block
        ldr     r0, [r8, #G_HUD]
        cmp     r0, #0
        ldrne   r7, =flight_block
        blne    hud_lines
        ldr     r8, =game_block
        bl      palette_lines
        .endif
sprited:
        ldmfd   r13!, {r7, r8}
        ldr     r6, =sendbuf + 3        @ the frame to send: its line count,
        ldr     r4, [r10, #CTX_LINES]
        ldr     r5, [r4], #4
        cmp     r5, #254
        movhi   r5, #254
        strb    r5, [r6], #1
        add     r5, r6, r5, lsl #2      @ its lines (word aligned from here)
2:      cmp     r6, r5
        ldmloia r4!, {r0-r3}
        stmloia r6!, {r0-r3}
        blo     2b
        mov     r6, r5
        ldr     r4, =sprites            @ then its sprites: a count, then left top number each
        ldr     r5, [r4], #4
        strb    r5, [r6], #1
5:      subs    r5, r5, #1
        blt     6f
        ldmia   r4!, {r0, r1, r2, r3, r12}
        strb    r0, [r6], #1
        strb    r1, [r6], #1
        strb    r2, [r6], #1
        b       5b
6:      ldr     r0, [r10]               @ then the clear: the runs this buffer's last frame
        and     r0, r0, #1              @ touched (two frames back; at first, all of it)
        ldr     r4, =clears
        add     r4, r4, r0, lsl #10
        ldrb    r5, [r4]
        cmp     r5, #255
        moveq   r5, #0
        add     r5, r5, r5, lsl #1
        add     r5, r5, #1
        add     r5, r6, r5              @ the end
        mov     r0, r4
3:      ldrb    r1, [r0], #1
        strb    r1, [r6], #1
        cmp     r6, r5
        blo     3b
        ldr     r0, =send_ptr
        ldr     r1, =sendbuf + 3
        stmia   r0, {r1, r5}
        mov     r0, r4                  @ this frame's runs, for two frames on, sending
        ldr     r1, =sprites            @ the frame meanwhile (dirty_runs calls pump)
        stmfd   r13!, {r7, r8}
        bl      dirty_runs
dirtied:
        ldmfd   r13!, {r7, r8}
4:      bl      pump_now                @ and the rest of it
        ldr     r0, =send_ptr
        ldmia   r0, {r1, r2}
        cmp     r1, r2
        blo     4b
drained:
        .ifdef  SESSION
        ldr     r0, =game_block         @ GAME OVER up (no lives, the last death over)
        ldr     r1, [r0, #G_LIVES]      @ OVER_FRAMES: the game's end
        ldr     r2, [r0, #G_DEAD]
        orrs    r1, r1, r2
        bne     1f
        ldr     r1, over_frames
        add     r1, r1, #1
        str     r1, over_frames
        cmp     r1, #OVER_FRAMES
        bhs     game_over
1:
        .endif
        add     r7, r7, #1
        cmp     r7, #NPOSES
        blo     frame
        cmp     r8, #0
        beq     orbit
        subs    r8, r8, #1
        bne     orbit
        mov     r12, #TUBE              @ (dirty_runs used R12)
        mov     r0, #0xFF
        bl      put
        mov     r12, #TUBE              @ R2 empty before the Executive has it back:
9:      ldrb    r0, [r12, #R2STATUS]    @ the host's keys, until its &FF
        tst     r0, #0x80
        beq     9b
        ldrb    r0, [r12, #R2DATA]
        cmp     r0, #0xFF
        bne     9b
        swi     0x11                    @ Exit

        .ifdef  DEMO
@ The prototype's ?demo keys, for flying without a player: thrust,
@ and in turn 4 s level, 4 s banking left, 4 s banking right. R12 -> the
@ flight block. Corrupts R0, R1.
demo_keys:
        ldr     r0, demo_tick
        add     r0, r0, #1
        cmp     r0, #100
        moveq   r0, #0
        str     r0, demo_tick
        ldr     r1, demo_phase
        addeq   r1, r1, #1
        cmpeq   r1, #3
        moveq   r1, #0
        str     r1, demo_phase
        mov     r0, #KEY_THRUST
        cmp     r1, #1
        orreq   r0, r0, #KEY_LEFT
        cmp     r1, #2
        orreq   r0, r0, #KEY_RIGHT
        str     r0, [r12, #FL_KEYS]
        mov     pc, r14
demo_tick:
        .word   -1                      @ so the first tick is the phase's 0th
demo_phase:
        .word   0
        .endif

@ Send what R1 has room for, from send_ptr to send_end. Keeps all registers.
pump:
        .ifdef  PUMP_OFF
        mov     pc, r14
        .endif
pump_now:
        stmfd   r13!, {r0-r3, r14}
        adr     r0, send_ptr
        ldmia   r0, {r1, r2}
        mov     r3, #TUBE
1:      cmp     r1, r2
        bhs     2f
        ldrb    r14, [r3, #R1STATUS]
        tst     r14, #0x40
        beq     2f
        ldrb    r14, [r1], #1
        strb    r14, [r3, #R1DATA]
        b       1b
2:      str     r1, [r0]
        ldmfd   r13!, {r0-r3, pc}
send_ptr:
        .word   0, 0

put:                                    @ R0 to R1, waiting for room; R12 = TUBE
        ldrb    r1, [r12, #R1STATUS]
        tst     r1, #0x40
        beq     put
        strb    r0, [r12, #R1DATA]
        mov     pc, r14

vdu_setup:
        .byte   22, 2, 23, 1, 0, 0, 0, 0, 0, 0, 0, 0
vdu_setup_end:
        .align  2
        .ltorg
sprites:                                @ the frame's sprites (humans.s, sprite.s): a count, then
        .word   0                       @ 5 words each; the humans, the moving objects (at most
        .space  5 * 4 * 64              @ OBJECT_ROOM), the ship, the shrapnel, the popups (MAX_SPRITES)
sendbuf:                                @ a frame to send: count, lines, sprites, clear
        .space  4 + 4 * 254 + 1 + 3 * 64 + 1 + 3 * 200 + 4
        .align  2
clears:                                 @ two run lists (phgame.dirty), 1 KB apart
        .byte   255
        .space  1023
        .byte   255
        .space  1023
        .org    GEOM - 0x8000
geom_blob:
        .incbin "live-geometry.bin"
        .ifndef FLY                     @ (flying, the poses are the ship's: room on the disc)
poses:
        .incbin "live-poses.bin"
        .endif
        .ifdef  FLY
flight_block:
        .incbin "live-flight.bin"
radial_blob:                            @ the terrain index (radial.s)
        .incbin "live-radial.bin"
game_block:                             @ the game (game.s), as game_ref.new_game starts it
        .incbin "live-game.bin"
        .endif
ctx_template:
        .incbin "live-context.bin"
