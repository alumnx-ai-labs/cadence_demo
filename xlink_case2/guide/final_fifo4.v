`timescale 1ns/1ps
// ============================================================================
// Camera FIFO - 4 entries x 8 bit (design team, handed over for verification)
// Buffers video bytes from the XLINK camera link until memory reads them.
// ============================================================================
module fifo4(input clk, input rst_n, input wr_en, input rd_en, input [7:0] din,
             output reg [7:0] dout, output full, output empty, output reg [2:0] count);
  reg [7:0] mem [0:3];
  reg [1:0] wp, rp;
  assign full  = (count == 3'd4);
  assign empty = (count == 3'd0);
  wire do_wr = wr_en & ~full;
  wire do_rd = rd_en & ~empty;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin wp <= 0; rp <= 0; count <= 0; dout <= 0; end
    else begin
      if (do_wr) begin mem[wp] <= din; wp <= wp + 1; end
      if (do_rd) begin dout <= mem[rp]; rp <= rp + 1; end
      count <= count + {2'b0, do_wr} - {2'b0, do_rd};
    end
  end
endmodule
