@ Bench entry points for the flight model (run with phgame.armtime).
        .text
        .global start
start:
init_entry:
        bl      init_squares
init_done:
        mov     r0, r0
tick_entry:
        bl      flight_tick
tick_done:
        mov     r0, r0
pose_entry:
        bl      camera_pose
pose_done:
        mov     r0, r0
