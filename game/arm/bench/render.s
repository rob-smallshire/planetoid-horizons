@ Bench entry points for the renderer (run with phgame.armtime).
        .text
        .global start
start:
init_entry:
        bl      init_squares
init_done:
        mov     r0, r0
project_entry:
        bl      project_frame
project_done:
        mov     r0, r0
render_entry:
        bl      render_frame
render_done:
        mov     r0, r0
order_entry:
        bl      order_groups
order_done:
        mov     r0, r0
skyline_entry:
        bl      skyline
skyline_done:
        mov     r0, r0
dirty_entry:
        bl      dirty_runs
dirty_done:
        mov     r0, r0
pump:                                   @ (dirty_runs' hook: nothing to send here)
        mov     pc, r14
        .global pump
