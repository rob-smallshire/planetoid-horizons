@ Bench entry points for the game's frame (run with phgame.armtime).
        .text
        .global start
start:
init_entry:
        bl      init_squares
init_done:
        mov     r0, r0
game_entry:
        bl      game_frame
game_done:
        mov     r0, r0
