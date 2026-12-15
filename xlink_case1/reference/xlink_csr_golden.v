// ============================================================================
// XLINK Interface Controller - APB CSR block   Version 1.1  (REFERENCE ANSWER)
// Adds XLINK-1427: link idle-timeout detector + interrupt.
// ============================================================================
module xlink_csr (
    input  wire        pclk,
    input  wire        presetn,
    input  wire        psel,
    input  wire        penable,
    input  wire        pwrite,
    input  wire [7:0]  paddr,
    input  wire [31:0] pwdata,
    output reg  [31:0] prdata,
    output wire        pready,
    output reg         pslverr,
    input  wire        link_up,
    input  wire        rx_activity,
    output wire        link_en,
    output wire        loopback,
    output wire        irq
);
  localparam [31:0] ID_VALUE = 32'h584C_0101;

  localparam [7:0] A_ID      = 8'h00;
  localparam [7:0] A_CTRL    = 8'h04;
  localparam [7:0] A_STATUS  = 8'h08;
  localparam [7:0] A_TIMEOUT = 8'h0C;
  localparam [7:0] A_INT_STS = 8'h10;
  localparam [7:0] A_INT_EN  = 8'h14;

  wire wr_en = psel & penable & pwrite;

  // ---------------- CTRL ----------------
  reg [1:0] ctrl_q;
  always @(posedge pclk or negedge presetn) begin
    if (!presetn)                       ctrl_q <= 2'b00;
    else if (wr_en && paddr == A_CTRL)  ctrl_q <= pwdata[1:0];
  end
  assign link_en  = ctrl_q[0];
  assign loopback = ctrl_q[1];

  // ---------------- TIMEOUT (RW, 16 bit, reset 1000) ----------------
  reg [15:0] timeout_q;
  always @(posedge pclk or negedge presetn) begin
    if (!presetn)                          timeout_q <= 16'd1000;
    else if (wr_en && paddr == A_TIMEOUT)  timeout_q <= pwdata[15:0];
  end

  // ---------------- idle counter ----------------
  wire       cnt_run = link_en & link_up & ~rx_activity & (timeout_q != 16'd0);
  reg [15:0] idle_cnt;
  wire       tmo_evt = cnt_run & (idle_cnt == timeout_q - 16'd1);
  always @(posedge pclk or negedge presetn) begin
    if (!presetn)      idle_cnt <= 16'd0;
    else if (!cnt_run) idle_cnt <= 16'd0;
    else if (tmo_evt)  idle_cnt <= 16'd0;
    else               idle_cnt <= idle_cnt + 16'd1;
  end

  // ---------------- INT_STATUS (W1C) and INT_EN (RW) ----------------
  reg int_sts_q, int_en_q;
  wire clr = wr_en & (paddr == A_INT_STS) & pwdata[0];
  always @(posedge pclk or negedge presetn) begin
    if (!presetn)     int_sts_q <= 1'b0;
    else if (tmo_evt) int_sts_q <= 1'b1;      // a new event beats a same-cycle clear
    else if (clr)     int_sts_q <= 1'b0;
  end
  always @(posedge pclk or negedge presetn) begin
    if (!presetn)                         int_en_q <= 1'b0;
    else if (wr_en && paddr == A_INT_EN)  int_en_q <= pwdata[0];
  end
  assign irq = int_sts_q & int_en_q;

  // ---------------- APB read mux + error ----------------
  always @(*) begin
    prdata  = 32'h0;
    pslverr = 1'b0;
    case (paddr)
      A_ID:      prdata = ID_VALUE;
      A_CTRL:    prdata = {30'h0, ctrl_q};
      A_STATUS:  prdata = {31'h0, link_up};
      A_TIMEOUT: prdata = {16'h0, timeout_q};
      A_INT_STS: prdata = {31'h0, int_sts_q};
      A_INT_EN:  prdata = {31'h0, int_en_q};
      default:   pslverr = psel & penable;
    endcase
  end

  assign pready = 1'b1;
endmodule
