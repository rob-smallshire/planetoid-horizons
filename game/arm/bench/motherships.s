@ Bench entry points for the motherships' lines (run with phgame.armtime).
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
ms_entry:
        bl      mothership_lines
ms_done:
        mov     r0, r0
