\ line2 and sprite.asm on their own, for the py65 tests (the sprite table at &8000,
\ no paging in py65's flat memory).
LINE_ZP = &80
LINE_SCREEN = &3000
SPRITE_ZP = &60
SPRITE_BANK = 4
SPRITE_TABLE = &8000
ORG &2000
.origin
INCLUDE "line2.asm"
INCLUDE "sprite.asm"
.end
SAVE origin, end
