# Camera FIFO - Specification v1.0

The XLINK chip receives rear-camera video bytes in bursts. Memory takes them at its own pace.
A small FIFO (first in, first out queue) sits in between and holds up to 4 bytes, in arrival order.

## Ports
`clk, rst_n (active low, asynchronous), wr_en, rd_en, din[7:0]` in; `dout[7:0], full, empty, count[2:0]` out.

## Behaviour (all on the rising clock edge)
1. **Write**: `wr_en=1` and not full -> `din` is stored at the back of the queue, `count` goes up by 1.
2. **Read**: `rd_en=1` and not empty -> the oldest byte appears on `dout`, `count` goes down by 1.
3. **Write when full is ignored**: nothing is stored, nothing is overwritten, `count` stays 4.
4. **Read when empty is ignored**: `dout` keeps its value, `count` stays 0.
5. **Read and write in the same cycle**: both happen when allowed. When full only the read happens;
   when empty only the write happens.
6. `full = (count == 4)`, `empty = (count == 0)`.
7. Reset empties the FIFO: `count = 0`, `dout = 0`.

## Coverage plan: 18 scenarios that must each be exercised at least once
empty after reset - write into empty - read from empty - reaches full - write when full - read from full -
read+write same cycle when half full / empty / full - write pointer wraps - read pointer wraps -
fill level 1 / 2 / 3 - drained from full back to empty - data 0x00 written - data 0xFF written -
reset while data is stored.
