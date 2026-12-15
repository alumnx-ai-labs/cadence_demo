// Motor-drive PWM block - half-bridge PWM with dead-time insertion (EV traction inverter).
// Spec: high-side (hs) and low-side (ls) switches are never on together, and
// between one turning off and the other turning on there is a dead window of
// DEADTIME + 1 clock cycles (one cycle of edge detection plus DEADTIME).
`timescale 1ns/1ps
module pwm_hb(input clk, input rst_n, input en, input [7:0] duty, input [3:0] deadtime,
              output hs, output ls);
  reg [7:0] cnt;
  reg       raw_q;
  reg [3:0] dt;
  wire pwm_raw = (cnt < duty);
  wire edge_   = pwm_raw ^ raw_q;
  wire blank   = edge_ | (dt != 4'd0);
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin cnt <= 8'd0; raw_q <= 1'b0; dt <= 4'd0; end
    else begin
      cnt   <= cnt + 8'd1;
      raw_q <= pwm_raw;
      if (edge_)          dt <= deadtime - 4'd1;
      else if (dt != 4'd0) dt <= dt - 4'd1;
    end
  end
  assign hs = en &  pwm_raw & ~blank;
  assign ls = en & ~pwm_raw & ~blank;
endmodule
