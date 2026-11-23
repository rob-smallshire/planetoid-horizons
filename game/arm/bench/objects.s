@ Bench entry points for the frame's sprites: humans, raiders, captives (phgame.armtime).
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
objects_entry:
        bl      object_sprites
objects_done:
        mov     r0, r0
game_entry:
        bl      game_frame
game_done:
        mov     r0, r0
ms_entry:
        bl      mothership_lines
ms_done:
        mov     r0, r0
effects_entry:
        stmfd   r13!, {r7, r8}          @ the effects, then the range brackets, as live.s
        bl      effect_lines
        ldmfd   r13!, {r7, r8}
        bl      bracket_lines
effects_done:
        mov     r0, r0
hud_entry:
        bl      hud_lines
hud_done:

ship_entry:
        bl      ship_sprite
ship_done:

reticle_entry:
        bl      reticle_sprite
reticle_done:

palette_entry:
        bl      palette_lines
palette_done:

popups_entry:
        stmfd   r13!, {r8, r9}          @ the shrapnel, then the popups, as live.s
        bl      shrapnel_sprites
        ldmfd   r13!, {r8, r9}
        bl      popup_sprites
popups_done:
        mov     r0, r0
