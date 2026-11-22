@ Bench entry points for the humans' sprites (run with phgame.armtime).
        .text
        .global start
start:
init_entry:
        bl      init_squares
init_done:
        mov     r0, r0
render_entry:
        bl      render_frame
render_done:
        mov     r0, r0
humans_entry:
        bl      human_sprites
humans_done:
        mov     r0, r0
