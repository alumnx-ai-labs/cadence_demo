# XLINK CSR block - Register Specification v1.1

## Bus interface: AMBA APB3 slave (32-bit data, 8-bit byte address)
- A transfer has a SETUP phase (`psel=1, penable=0`) then an ACCESS phase (`psel=1, penable=1`).
- `pready` is always 1 (no wait states), so every transfer completes in its first ACCESS cycle.
- **Writes** take effect on the rising `pclk` edge at the end of the ACCESS phase (`psel & penable & pwrite`).
- **Reads**: `prdata` must be valid during the ACCESS phase. It is a combinational function of `paddr`.
- **Errors**: an access to any address NOT in the map below drives `pslverr=1` during the ACCESS phase
  and `prdata=0`. Mapped addresses drive `pslverr=0`.
- Reset: `presetn` is active-low and asynchronous. All registers return to their reset values.
- The RTL must be synthesizable: no latches, no `initial` blocks, no `#` delays.

## Register map
| Offset | Name | Access | Reset | Bits |
|---|---|---|---|---|
| 0x00 | ID | RO | 0x584C_0101 | Constant. Writes are ignored. |
| 0x04 | CTRL | RW | 0x0 | bit0 `LINK_EN` (drives output `link_en`), bit1 `LOOPBACK` (drives output `loopback`). Other bits read 0. |
| 0x08 | STATUS | RO | - | bit0 `LINK_UP` = live value of input `link_up`. Writes are ignored. |
| 0x0C | TIMEOUT | RW | 1000 (0x3E8) | bits[15:0] idle timeout in `pclk` cycles. 0 = timeout disabled. Bits[31:16] read 0. |
| 0x10 | INT_STATUS | **W1C** | 0x0 | bit0 `IDLE_TMO`: sticky flag, set by the hardware when the idle timeout expires. |
| 0x14 | INT_EN | RW | 0x0 | bit0 `IDLE_TMO_EN`: interrupt enable for `IDLE_TMO`. |

**W1C = "write 1 to clear"**: writing 1 to bit0 clears `IDLE_TMO`; writing 0 leaves it unchanged.

## New in v1.1: idle-timeout detector (XLINK-1427)
1. An internal 16-bit idle counter **runs** only when ALL are true: `CTRL.LINK_EN == 1`, `link_up == 1`,
   `rx_activity == 0`, and `TIMEOUT != 0`.
2. In any cycle where it does not run, the counter resets to 0 (so any `rx_activity` pulse restarts it).
3. When the counter has run for **TIMEOUT consecutive cycles** (i.e. on the clock edge where the count
   would reach TIMEOUT), a timeout event occurs: `INT_STATUS.IDLE_TMO` is set to 1 and the counter
   restarts from 0. With TIMEOUT = 20 the flag is set on the 20th consecutive idle clock edge.
4. If a timeout event and a W1C clear of `IDLE_TMO` happen in the **same cycle, the event wins**
   (the flag stays 1), so no interrupt is ever lost.
5. Output `irq = INT_STATUS.IDLE_TMO & INT_EN.IDLE_TMO_EN` (level interrupt, combinational from the registers).

## Ports (unchanged from v1.0 - do not add or rename ports)
`pclk, presetn, psel, penable, pwrite, paddr[7:0], pwdata[31:0], prdata[31:0], pready, pslverr,
link_up, rx_activity, link_en, loopback, irq`
