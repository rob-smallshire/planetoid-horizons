@ Hello from the ARM1: the first program for the AES.
@
@ The Executive's *RUN enters a program in user mode at its exec address.
@ R13 is not a usable stack (seen: &FFFFFFF8 or 0), so a program sets up
@ its own. R14 points back into the Executive, but returning through it
@ re-enters the program rather than the prompt (seen in the emulator), so
@ a program ends with SWI &11 (Exit), which prints "Finished after ..."
@ and returns to the A* prompt.
@
@ Prints a message with SWI &0 (WriteC: the character in R0).

        .text
        .global start
start:
        adr     r13, stack_top          @ our own (full, descending) stack
        adr     r4, message
loop:
        ldrb    r0, [r4], #1
        cmp     r0, #0
        beq     done
        swi     0                       @ WriteC
        b       loop
done:
        swi     0x11                    @ Exit, back to the Executive

message:
        .asciz  "Hello from the ARM1\r\n"
        .align  2
stack:
        .space  256
stack_top:
