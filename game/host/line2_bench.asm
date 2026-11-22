\ line2 on its own, for the py65 tests: the routine and its tables at &2000.
LINE_ZP = &80
LINE_SCREEN = &3000
ORG &2000
.origin
INCLUDE "line2.asm"
.end
SAVE origin, end
