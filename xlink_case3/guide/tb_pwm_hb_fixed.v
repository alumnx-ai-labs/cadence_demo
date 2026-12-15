`timescale 1ns/1ps
// ============================================================================
// Motor-drive PWM regression testbench (verification team)
// Run one test:   vvp -n sim.vvp +TEST=R03      Run all: vvp -n sim.vvp
// ============================================================================
module tb_pwm_hb;
  reg clk = 0, rst_n = 0, en = 0; reg [7:0] duty = 0; reg [3:0] deadtime = 0;
  wire hs, ls;
  pwm_hb dut(.clk(clk), .rst_n(rst_n), .en(en), .duty(duty), .deadtime(deadtime), .hs(hs), .ls(ls));
  always #5 clk = ~clk;
  integer errs = 0, total_err = 0, ntests = 0, npass = 0, i, cycn = 0;
  integer hs_fall = -1, ls_fall = -1, hs_pulses = 0;
  reg hs_q = 0, ls_q = 0, chk = 0;
  reg [3:0] exp_dt = 0;
  // Protocol checker, sampled just after every clock edge
  always @(posedge clk) begin
    #1; cycn = cycn + 1;
    if (hs && ls) begin errs = errs + 1; if (errs <= 3) $display("       shoot-through: HS and LS both on (t=%0t ps)", $time); end
    if (chk) begin
      if (hs_q && !hs) hs_fall = cycn;
      if (ls_q && !ls) ls_fall = cycn;
      if (!ls_q && ls && hs_fall >= 0 && (cycn - hs_fall) != exp_dt + 1) begin
        errs = errs + 1; if (errs <= 3) $display("       dead-time HS->LS: expected %0d cycles, got %0d (duty=%0d deadtime=%0d, t=%0t ps)", exp_dt + 1, cycn - hs_fall, duty, deadtime, $time);
      end
      if (!hs_q && hs && ls_fall >= 0 && (cycn - ls_fall) != exp_dt + 1) begin
        errs = errs + 1; if (errs <= 3) $display("       dead-time LS->HS: expected %0d cycles, got %0d (duty=%0d deadtime=%0d, t=%0t ps)", exp_dt + 1, cycn - ls_fall, duty, deadtime, $time);
      end
      if (!hs_q && hs) hs_pulses = hs_pulses + 1;
    end
    hs_q = hs; ls_q = ls;
  end
  task run(input [7:0] d, input [3:0] t, input integer periods);
    begin
      chk = 0; duty = d; deadtime = t; exp_dt = t;
      repeat (300) @(posedge clk);
      hs_fall = -1; ls_fall = -1; chk = 1;
      repeat (256 * periods) @(posedge clk);
      chk = 0;
    end
  endtask
  reg [8*8-1:0] only;
  function sel(input [8*8-1:0] id); sel = !$value$plusargs("TEST=%s", only) || only == id; endfunction
  task done(input [8*28-1:0] name);
    begin
      ntests = ntests + 1;
      if (errs == 0) begin npass = npass + 1; $display("[PASS] %0s", name); end
      else begin $display("[FAIL] %0s  (%0d errors)", name, errs); total_err = total_err + errs; end
      errs = 0;
    end
  endtask
  initial begin
    $dumpfile("wave.vcd"); $dumpvars(0, tb_pwm_hb);
    duty = 8'd128; deadtime = 4'd2;
    repeat (4) @(posedge clk); #1;
    if (hs || ls) errs = errs + 1;
    #12 rst_n = 1;
    repeat (20) @(posedge clk); #1;
    if (hs || ls) errs = errs + 1;
    if (sel("R01")) done("R01_outputs_off_in_reset"); else errs = 0;
    @(negedge clk); en = 1;
    if (sel("R02")) begin run(8'd64,  4'd2, 4);                 done("R02_duty25_deadtime2"); end
    if (sel("R03")) begin run(8'd128, 4'd2, 4);                 done("R03_duty50_deadtime2"); end
    if (sel("R04")) begin run(8'd192, 4'd2, 4);                 done("R04_duty75_deadtime2"); end
    if (sel("R05")) begin run(8'd128, 4'd0, 4);                 done("R05_deadtime0"); end
    if (sel("R06")) begin run(8'd128, 4'd4, 4);                 done("R06_deadtime4"); end
    if (sel("R07")) begin run(8'd128, 4'd8, 4);                 done("R07_deadtime8"); end
    if (sel("R08")) begin
      chk = 0; duty = 8'd0; deadtime = 4'd2; repeat (600) @(posedge clk); #1;
      chk = 1; repeat (600) begin @(posedge clk); #1; if (hs) errs = errs + 1; end
      chk = 0;                                                  done("R08_duty0_no_high_side"); end
    if (sel("R09")) begin
      @(negedge clk); en = 0; duty = 8'd128; repeat (600) begin @(posedge clk); #1; if (hs || ls) errs = errs + 1; end
      @(negedge clk); en = 1;                                   done("R09_enable_gating"); end
    if (sel("R10")) begin
      for (i = 0; i < 8; i = i + 1) run(8'd40 + ($random & 8'd127), $random & 4'd7, 2);
                                                                done("R10_random_duty_deadtime"); end
    // R11 added by VER-77: with duty = 0 the low side must stay on (spec rule 5)
    if (sel("R11")) begin
      chk = 0; duty = 8'd0; deadtime = 4'd2; repeat (600) @(posedge clk); #1;
      repeat (300) begin @(posedge clk); #1;
        if (!ls) begin errs = errs + 1; if (errs <= 3) $display("       duty=0: LS is off, expected LS on (t=%0t ps)", $time); end
      end                                                       done("R11_duty0_low_side"); end
    $display("------------------------------------------------------------");
    if (npass == ntests) $display("RESULT: PASS  (%0d/%0d tests passed)", npass, ntests);
    else $display("RESULT: FAIL  (%0d/%0d tests passed, %0d errors)", npass, ntests, total_err);
    $display("------------------------------------------------------------");
    $finish;
  end
endmodule
