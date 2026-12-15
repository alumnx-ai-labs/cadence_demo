`timescale 1ns/1ps
// ============================================================================
// Camera FIFO testbench (verification team)
//   * reference model: checks dout, count, full and empty after EVERY cycle
//   * functional coverage: 18 scenarios from docs/fifo_spec.md
//   * the tests themselves live in tests.vh (included below)
// Tasks you can use in tests.vh:
//   cyc(wr, rd, data)   one clock cycle with these inputs
//   idle                one clock cycle, nothing requested
//   do_reset            pulse reset (model and design)
//   done("NAME")        end of a test: prints PASS or FAIL
// ============================================================================
module tb_fifo4;
  reg clk = 0, rst_n = 0, wr_en = 0, rd_en = 0; reg [7:0] din = 0;
  wire [7:0] dout; wire full, empty; wire [2:0] count;
  fifo4 dut(clk, rst_n, wr_en, rd_en, din, dout, full, empty, count);
  always #5 clk = ~clk;

  // ---- reference model ----
  reg [7:0] m_mem [0:3]; integer m_wp = 0, m_rp = 0, m_cnt = 0; reg [7:0] m_dout = 0;
  integer errs = 0, total_err = 0, ntests = 0, npass = 0, seen_full = 0;

  // ---- functional coverage: 18 scenarios ----
  localparam NB = 18;
  reg [NB-1:0] hit = 0;
  function integer nhit(input integer dummy); integer k; begin nhit = 0; for (k = 0; k < NB; k = k + 1) if (hit[k]) nhit = nhit + 1; end endfunction
  task bin_name(input integer i);
    case (i)
      0:  $display("       - FIFO is empty after reset");
      1:  $display("       - write into an empty FIFO");
      2:  $display("       - read from an empty FIFO (underflow attempt)");
      3:  $display("       - FIFO reaches full");
      4:  $display("       - write when full (overflow attempt)");
      5:  $display("       - read from a full FIFO");
      6:  $display("       - read and write in the same cycle, FIFO half full");
      7:  $display("       - read and write in the same cycle, FIFO empty");
      8:  $display("       - read and write in the same cycle, FIFO full");
      9:  $display("       - write pointer wraps around");
      10: $display("       - read pointer wraps around");
      11: $display("       - fill level reaches 1");
      12: $display("       - fill level reaches 2");
      13: $display("       - fill level reaches 3");
      14: $display("       - drained from full back to empty");
      15: $display("       - data value 0x00 written");
      16: $display("       - data value 0xFF written");
      17: $display("       - reset while data is stored");
    endcase
  endtask
  task report_cov(input [8*56-1:0] label);
    integer i;
    begin
      $display("COVERAGE after %0s: %0d of %0d scenarios hit (%0d%%)", label, nhit(0), NB, (nhit(0) * 100) / NB);
      for (i = 0; i < NB; i = i + 1) if (!hit[i]) bin_name(i);
    end
  endtask

  task cyc(input w, input r, input [7:0] d);
    reg do_wr, do_rd;
    begin
      @(negedge clk); wr_en = w; rd_en = r; din = d;
      // sample coverage on the state before the clock edge
      if (w && m_cnt == 0) hit[1] = 1;
      if (r && m_cnt == 0) hit[2] = 1;
      if (w && m_cnt == 4) hit[4] = 1;
      if (r && !w && m_cnt == 4) hit[5] = 1;
      if (w && r && m_cnt >= 1 && m_cnt <= 3) hit[6] = 1;
      if (w && r && m_cnt == 0) hit[7] = 1;
      if (w && r && m_cnt == 4) hit[8] = 1;
      do_wr = w && (m_cnt != 4); do_rd = r && (m_cnt != 0);
      if (do_wr && m_wp == 3) hit[9] = 1;
      if (do_rd && m_rp == 3) hit[10] = 1;
      if (do_wr && d == 8'h00) hit[15] = 1;
      if (do_wr && d == 8'hFF) hit[16] = 1;
      // model update
      if (do_rd) begin m_dout = m_mem[m_rp]; m_rp = (m_rp + 1) % 4; end
      if (do_wr) begin m_mem[m_wp] = d; m_wp = (m_wp + 1) % 4; end
      m_cnt = m_cnt + do_wr - do_rd;
      if (m_cnt == 1) hit[11] = 1; if (m_cnt == 2) hit[12] = 1; if (m_cnt == 3) hit[13] = 1;
      if (m_cnt == 4) begin hit[3] = 1; seen_full = 1; end
      if (m_cnt == 0 && seen_full) begin hit[14] = 1; seen_full = 0; end
      @(posedge clk); #1;
      if (dout !== m_dout || count !== m_cnt[2:0] || full !== (m_cnt == 4) || empty !== (m_cnt == 0)) begin
        errs = errs + 1;
        if (errs <= 3) $display("       mismatch: model dout=%h count=%0d | dut dout=%h count=%0d full=%b empty=%b (t=%0t)", m_dout, m_cnt, dout, count, full, empty, $time);
      end
      if (empty === 1'b1 && count === 3'd0) hit[0] = 1;
    end
  endtask
  task idle; cyc(0, 0, 8'h00); endtask
  task do_reset;
    begin
      @(negedge clk); if (m_cnt > 0) hit[17] = 1;
      rst_n = 0; wr_en = 0; rd_en = 0; m_wp = 0; m_rp = 0; m_cnt = 0; m_dout = 0; seen_full = 0;
      @(negedge clk); rst_n = 1;
    end
  endtask
  task done(input [8*40-1:0] name);
    begin
      ntests = ntests + 1;
      if (errs == 0) begin npass = npass + 1; $display("[PASS] %0s", name); end
      else begin $display("[FAIL] %0s  (%0d errors)", name, errs); total_err = total_err + errs; end
      errs = 0;
    end
  endtask

  integer i;
  initial begin
    $dumpfile("wave.vcd"); $dumpvars(0, tb_fifo4);
    #22 rst_n = 1;
`include "tests.vh"
    $display("------------------------------------------------------------");
    report_cov("all tests");
    if (npass == ntests) $display("RESULT: PASS  (%0d/%0d tests passed)", npass, ntests);
    else $display("RESULT: FAIL  (%0d/%0d tests passed, %0d errors)", npass, ntests, total_err);
    $display("------------------------------------------------------------");
    $finish;
  end
endmodule
