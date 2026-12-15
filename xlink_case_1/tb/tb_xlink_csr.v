// ============================================================================
// XLINK CSR regression testbench  (owned by the Verification team, v1.1)
//   * L-tests : legacy regression for v1.0 behaviour (must keep passing)
//   * F-tests : new tests for feature XLINK-1427 (idle-timeout interrupt)
//   * a cycle-accurate reference model checks irq/link_en/loopback EVERY cycle
//     and checks PRDATA/PSLVERR on EVERY APB read/write
// The design team may read this file but must NOT edit it.
// ============================================================================
`timescale 1ns/1ps
module tb_xlink_csr;
  // ---------------- signals ----------------
  reg         pclk = 0, presetn = 0;
  reg         psel = 0, penable = 0, pwrite = 0;
  reg  [7:0]  paddr = 0;
  reg  [31:0] pwdata = 0;
  wire [31:0] prdata;
  wire        pready, pslverr;
  reg         link_up = 0, rx_activity = 0;
  wire        link_en, loopback, irq;

  xlink_csr dut (.pclk(pclk), .presetn(presetn), .psel(psel), .penable(penable), .pwrite(pwrite),
                 .paddr(paddr), .pwdata(pwdata), .prdata(prdata), .pready(pready), .pslverr(pslverr),
                 .link_up(link_up), .rx_activity(rx_activity), .link_en(link_en),
                 .loopback(loopback), .irq(irq));

  always #5 pclk = ~pclk;   // 100 MHz

  // ---------------- reference model (from spec v1.1) ----------------
  reg [1:0]  m_ctrl;  reg [15:0] m_tmo;  reg [15:0] m_cnt;  reg m_sts, m_en;
  wire m_wr    = psel & penable & pwrite;
  wire m_run   = m_ctrl[0] & link_up & ~rx_activity & (m_tmo != 0);
  wire m_evt   = m_run & (m_cnt == m_tmo - 16'd1);
  wire m_clr   = m_wr & (paddr == 8'h10) & pwdata[0];
  wire m_irq   = m_sts & m_en;
  integer m_evt_t = -1;                       // time of the last model timeout event
  reg [7:0] lw_a = 0; reg [31:0] lw_d = 0; integer lw_t = -1;   // last APB write
  always @(posedge pclk) begin
    if (presetn && m_evt) m_evt_t = $time;
    if (presetn && m_wr) begin lw_a = paddr; lw_d = pwdata; lw_t = $time; end
  end
  always @(posedge pclk or negedge presetn) begin
    if (!presetn) begin m_ctrl <= 0; m_tmo <= 16'd1000; m_cnt <= 0; m_sts <= 0; m_en <= 0; end
    else begin
      if (m_wr && paddr == 8'h04) m_ctrl <= pwdata[1:0];
      if (m_wr && paddr == 8'h0C) m_tmo  <= pwdata[15:0];
      if (m_wr && paddr == 8'h14) m_en   <= pwdata[0];
      m_cnt <= (!m_run || m_evt) ? 16'd0 : m_cnt + 16'd1;
      if (m_evt) m_sts <= 1'b1; else if (m_clr) m_sts <= 1'b0;
    end
  end
  function [31:0] exp_rd(input [7:0] a);
    case (a)
      8'h00: exp_rd = 32'h584C_0101;
      8'h04: exp_rd = {30'h0, m_ctrl};
      8'h08: exp_rd = {31'h0, link_up};
      8'h0C: exp_rd = {16'h0, m_tmo};
      8'h10: exp_rd = {31'h0, m_sts};
      8'h14: exp_rd = {31'h0, m_en};
      default: exp_rd = 32'h0;
    endcase
  endfunction
  function exp_err(input [7:0] a);
    exp_err = !(a == 8'h00 || a == 8'h04 || a == 8'h08 || a == 8'h0C || a == 8'h10 || a == 8'h14);
  endfunction
  function [8*10-1:0] rname(input [7:0] a);
    case (a) 8'h00: rname = "ID"; 8'h04: rname = "CTRL"; 8'h08: rname = "STATUS"; 8'h0C: rname = "TIMEOUT";
             8'h10: rname = "INT_STATUS"; 8'h14: rname = "INT_EN"; default: rname = "unmapped"; endcase
  endfunction

  // ---------------- test bookkeeping ----------------
  reg [8*28-1:0] tname = "reset";
  integer terr = 0, n_tests = 0, n_pass = 0, total_err = 0;
  task fail(input [8*200-1:0] msg);
    begin
      terr = terr + 1; total_err = total_err + 1;
      if (terr <= 4) $display("       %0s  (t=%0d ns)", msg, $time);
    end
  endtask
  task begin_test(input [8*28-1:0] n); begin tname = n; terr = 0; n_tests = n_tests + 1; end endtask
  task end_test;
    begin
      if (terr == 0) begin n_pass = n_pass + 1; $display("[PASS] %0s", tname); end
      else $display("[FAIL] %0s  (%0d errors)", tname, terr);
    end
  endtask

  // ---------------- every-cycle checker ----------------
  reg [8*200-1:0] msg;
  reg irq_bad = 0;
  always @(negedge pclk) begin
    #4;
    if (presetn) begin
      if (irq !== m_irq && !irq_bad) begin     // report only the first cycle of each mismatch streak
        $sformat(msg, "irq: expected %b got %b | model: INT_STATUS=%b INT_EN=%b TIMEOUT=%0d | last model timeout event t=%0d ns | last APB write 0x%02h<=0x%08h at t=%0d ns",
                 m_irq, irq, m_sts, m_en, m_tmo, m_evt_t, lw_a, lw_d, lw_t);
        fail(msg);
      end
      irq_bad = (irq !== m_irq);
      if (link_en !== m_ctrl[0] || loopback !== m_ctrl[1]) begin
        $sformat(msg, "link_en/loopback outputs: expected %b/%b got %b/%b", m_ctrl[0], m_ctrl[1], link_en, loopback);
        fail(msg);
      end
      if (pready !== 1'b1) fail("pready must always be 1");
    end
  end

  // ---------------- APB bus functional model ----------------
  reg [31:0] rd;
  task apb(input wr, input [7:0] a, input [31:0] d);
    begin
      @(negedge pclk); psel = 1; penable = 0; pwrite = wr; paddr = a; pwdata = d;
      @(negedge pclk); penable = 1;
      #4;
      if (pslverr !== exp_err(a)) begin
        $sformat(msg, "%0s 0x%02h (%0s): PSLVERR expected %b got %b", wr ? "WRITE" : "READ", a, rname(a), exp_err(a), pslverr);
        fail(msg);
      end
      if (!wr && prdata !== exp_rd(a)) begin
        $sformat(msg, "READ 0x%02h (%0s): expected 0x%08h got 0x%08h", a, rname(a), exp_rd(a), prdata);
        fail(msg);
      end
      rd = prdata;
      @(negedge pclk); psel = 0; penable = 0; pwrite = 0;
    end
  endtask
  task wr(input [7:0] a, input [31:0] d); apb(1, a, d); endtask
  task rdc(input [7:0] a);               apb(0, a, 0); endtask
  task idle(input integer n); repeat (n) @(negedge pclk); endtask

  integer i;
  initial begin
    $dumpfile("wave.vcd");
    $dumpvars(0, tb_xlink_csr.dut);
    #23 presetn = 1;

    // ===================== legacy regression (v1.0) =====================
    begin_test("L01_reset_values");      rdc(8'h00); rdc(8'h04); rdc(8'h08); end_test;
    begin_test("L02_ctrl_read_write");   wr(8'h04, 32'h3); rdc(8'h04); wr(8'h04, 32'hFFFF_FFFD); rdc(8'h04);
                                         wr(8'h04, 0); rdc(8'h04); end_test;
    begin_test("L03_ro_regs_ignore_writes"); link_up = 1; wr(8'h00, 32'hDEAD_BEEF); wr(8'h08, 0); rdc(8'h00); rdc(8'h08);
                                         link_up = 0; idle(1); rdc(8'h08); end_test;
    begin_test("L04_unmapped_addr_pslverr"); rdc(8'h18); rdc(8'h40); rdc(8'hFC); rdc(8'h02); wr(8'h20, 32'h1); end_test;

    // ===================== new feature XLINK-1427 =====================
    begin_test("F05_new_reg_reset_values"); rdc(8'h0C); rdc(8'h10); rdc(8'h14); end_test;

    begin_test("F06_timeout_fires_exactly");    // TIMEOUT=20 -> INT_STATUS sets on the 20th idle cycle
      wr(8'h0C, 20); wr(8'h14, 1); wr(8'h04, 1); link_up = 1; rx_activity = 0;
      idle(30); rdc(8'h10); end_test;

    begin_test("F07_activity_restarts_count");
      wr(8'h10, 1);
      for (i = 0; i < 6; i = i + 1) begin idle(14); rx_activity = 1; idle(1); rx_activity = 0; end
      rdc(8'h10); end_test;

    begin_test("F08_count_only_when_enabled");
      rx_activity = 1; wr(8'h10, 1); rx_activity = 0;
      link_up = 0; idle(45); rdc(8'h10);                       // link down
      link_up = 1; wr(8'h04, 0); idle(45); rdc(8'h10);          // LINK_EN = 0
      wr(8'h0C, 0); wr(8'h04, 1); idle(45); rdc(8'h10);         // TIMEOUT = 0 disables
      end_test;

    begin_test("F09_int_status_w1c");
      wr(8'h0C, 8); idle(12); rdc(8'h10);                      // event -> STATUS=1
      wr(8'h04, 0);                                            // stop the counter
      wr(8'h10, 32'h0); rdc(8'h10);                            // writing 0 must NOT clear
      wr(8'h10, 32'hFFFF_FFFE); rdc(8'h10);                    // bit0 = 0 -> must NOT clear
      wr(8'h10, 32'h1); rdc(8'h10);                            // writing 1 clears
      end_test;

    begin_test("F10_irq_masked_by_int_en");
      wr(8'h14, 0); wr(8'h04, 1); idle(12); rdc(8'h10);        // STATUS=1 but irq must stay 0
      wr(8'h14, 1); idle(2); wr(8'h14, 0); idle(2); end_test;

    begin_test("F11_set_wins_over_clear");     // timeout event and W1C in the SAME cycle
      wr(8'h04, 0); wr(8'h10, 1); wr(8'h14, 1); wr(8'h0C, 16); wr(8'h04, 1);
      while (m_cnt != 16 - 3) @(negedge pclk);
      wr(8'h10, 1);                                            // clear lands on the event edge
      rdc(8'h10); end_test;

    begin_test("F12_periodic_refire");
      wr(8'h10, 1); idle(40); rdc(8'h10); wr(8'h10, 1); idle(40); rdc(8'h10); end_test;

    begin_test("F13_random_traffic");
      wr(8'h0C, 5);
      for (i = 0; i < 120; i = i + 1) begin
        link_up = ($random % 8) != 0; rx_activity = ($random % 6) == 0;
        case ($random & 7)
          0: wr(8'h10, $random);  1: wr(8'h14, $random);  2: wr(8'h04, $random | 1);
          3: wr(8'h0C, $random % 9); 4: rdc(8'h10);  5: rdc(8'h0C);  default: idle(2);
        endcase
      end
      end_test;

    $display("------------------------------------------------------------");
    if (n_pass == n_tests) $display("RESULT: PASS  (%0d/%0d tests passed)", n_pass, n_tests);
    else                   $display("RESULT: FAIL  (%0d/%0d tests passed, %0d errors)", n_pass, n_tests, total_err);
    $display("------------------------------------------------------------");
    $finish;
  end
  initial begin #2000000; $display("RESULT: FAIL (timeout)"); $finish; end
endmodule
