# Motor-drive PWM block (pwm_hb) - Specification v1.1

The car's electric motor is driven by a half-bridge: a HIGH-side switch (hs) and a LOW-side switch (ls).
If both are on at the same moment, the battery is short-circuited through them ("shoot-through").
Real switches need time to turn off, so the block leaves a **dead-time gap** between one switch turning off
and the other turning on.

## Ports
`clk, rst_n, en, duty[7:0], deadtime[3:0]` in; `hs, ls` out.

## Behaviour
1. An 8-bit counter runs freely. The PWM signal is high while `counter < duty`.
2. PWM high -> `hs` on. PWM low -> `ls` on.
3. **Dead-time**: after every PWM edge, both switches stay off for exactly **DEADTIME + 1** clock cycles
   (one cycle of edge detection plus DEADTIME). Example: DEADTIME = 2 gives a 3-cycle gap.
4. `hs` and `ls` are never on at the same time.
5. **duty = 0**: the PWM signal never goes high, so `hs` is never on and **`ls` stays on all the time**
   (the motor phase is held at ground).
6. `en = 0` turns both switches off. Reset turns both switches off.
