@ Bench entry points for the terrain radius (run with phgame.armtime).
        .text
        .global start
start:
init_entry:
        bl      init_squares
init_done:
        mov     r0, r0
radius_entry:
        bl      terrain_radius
radius_done:
        mov     r0, r0
