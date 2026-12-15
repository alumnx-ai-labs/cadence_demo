// ============================================================================
// XLINK Interface Controller - APB Control/Status Register (CSR) block
// Version : 1.0  (released to customers)
// Owner   : IP Design, Interface Controller team
//
// APB3 slave. The SoC's CPU uses it to configure the controller and read status.
//   0x00 ID      RO  32'h584C_0100  ("XL", major 1, minor 0)
//   0x04 CTRL    RW  bit0 LINK_EN, bit1 LOOPBACK   (reset 0)
//   0x08 STATUS  RO  bit0 LINK_UP (live value of link_up input)
// Any other address -> PSLVERR=1, PRDATA=0. PREADY is always 1 (no wait states).
// ============================================================================
module xlink_csr (
    // APB3 slave interface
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
    // Controller-side signals
    input  wire        link_up,
    input  wire        rx_activity,
    output wire        link_en,
    output wire        loopback,
    output wire        irq
);
  localparam [31:0] ID_VALUE = 32'h584C_0100;

  localparam [7:0] A_ID     = 8'h00;
  localparam [7:0] A_CTRL   = 8'h04;
  localparam [7:0] A_STATUS = 8'h08;

  wire wr_en = psel & penable & pwrite;

  // ---------------- CTRL register ----------------
  reg [1:0] ctrl_q;
  always @(posedge pclk or negedge presetn) begin
    if (!presetn)                       ctrl_q <= 2'b00;
    else if (wr_en && paddr == A_CTRL)  ctrl_q <= pwdata[1:0];
  end
  assign link_en  = ctrl_q[0];
  assign loopback = ctrl_q[1];

  // ---------------- APB read mux + error ----------------
  always @(*) begin
    prdata  = 32'h0;
    pslverr = 1'b0;
    case (paddr)
      A_ID:     prdata = ID_VALUE;
      A_CTRL:   prdata = {30'h0, ctrl_q};
      A_STATUS: prdata = {31'h0, link_up};
      default:  pslverr = psel & penable;
    endcase
  end

  assign pready = 1'b1;
  assign irq    = 1'b0;   // no interrupt sources in v1.0
endmodule
