# XLINK-1427  [Feature]  Link idle-timeout interrupt in XLINK CSR block

| Field | Value |
|---|---|
| Project | XLINK Interface Controller IP |
| Component | `rtl/xlink_csr.v` (APB register block) |
| Requested by | Customer: automotive SoC team (power-management firmware) |
| Target release | XLINK IP v1.1 |
| Assignee | Design engineer (new joiner) - reviewer: IP design lead |

## Problem
The customer's power-management firmware must detect when the XLINK link has been idle
(link up, but no received traffic) for a programmable time, so it can move the link into a
low-power state. Today firmware has to poll the STATUS register in a loop, which wastes
CPU time and battery. They want the IP to raise an **interrupt** instead.

## What to change
Add the 3 new registers and the idle-timeout logic described in `docs/xlink_csr_spec.md`
(section "New in v1.1"). Bump the ID register to `32'h584C_0101` (minor version 1).

## Definition of done (team sign-off checklist)
1. **Lint clean**: `run_lint` reports 0 warnings (approved waivers in `lint/waivers.vlt` only). No inferred latches.
2. **Regression green**: all legacy tests (L01-L04) AND all new feature tests (F05-F13) pass.
3. **Synthesis clean**: synthesizes with 0 latches; report the cell and flip-flop count.
4. **Backward compatible**: existing registers and ports behave exactly as in v1.0 (except the ID value).
5. Change summary submitted for code review.
