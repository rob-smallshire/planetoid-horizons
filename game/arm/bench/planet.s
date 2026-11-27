@ Bench entry points for the frame in the planet lost's phases, in live.s's
@ order: the terrain (or none), the motherships and their beams, the sprites,
@ the effects, the HUD, the debris, the palette (run with phgame.armtime).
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
space_entry:
        bl      space_render
space_done:
        mov     r0, r0
ms_entry:
        stmfd   r13!, {r8}              @ the motherships, their wrecks, then their beams
        bl      mothership_lines
        ldmia   r13, {r8}
        bl      wreck_lines
        ldmia   r13, {r8}
        bl      beam_lines
        ldmfd   r13!, {r8}
        bl      sweep_lines
ms_done:
        mov     r0, r0
humans_entry:
        bl      human_sprites
humans_done:
        mov     r0, r0
objects_entry:
        bl      object_sprites
objects_done:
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
        mov     r0, r0
ship_entry:
        bl      ship_sprite
ship_done:
        mov     r0, r0
reticle_entry:
        bl      reticle_sprite
reticle_done:
        mov     r0, r0
popups_entry:
        stmfd   r13!, {r7, r8, r9}      @ the shrapnel, the popups, the battle's words
        bl      shrapnel_sprites
        ldmia   r13, {r7, r8, r9}
        bl      popup_sprites
        ldmfd   r13!, {r7, r8, r9}
        bl      space_text_sprites
popups_done:
        mov     r0, r0
debris_entry:
        stmfd   r13!, {r8}              @ the debris, then the palette's lines and the sounds
        bl      debris_lines
        ldmfd   r13!, {r8}
        bl      palette_lines
debris_done:
        mov     r0, r0
