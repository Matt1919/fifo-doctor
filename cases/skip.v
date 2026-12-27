module fifo_example #(parameter WIDTH=8, DEPTH=8) (
    input wire clk, input wire rst_n,
    input wire wr_en, input wire rd_en,
    input wire [WIDTH-1:0] din,
    output reg [WIDTH-1:0] dout,
    output wire full, output wire empty
);
    reg [WIDTH-1:0] data [0:DEPTH-1];
    reg [2:0] wptr, rptr;
    reg [3:0] count;
    assign empty = (count == 0);
    assign full = (count == DEPTH);
    wire push = wr_en && !full;
    wire pop  = rd_en && !empty;

    always @(posedge clk) begin
        if (!rst_n) begin
            count <= 0;
            wptr <= 0;
            rptr <= 0;
            dout <= 0;
        end else begin
            if (push) begin
                data[wptr] <= din;
                wptr <= wptr + 1;
            end
            if (pop) begin
                dout <= data[rptr];
                rptr <= rptr + 2;
            end
            case ({push,pop})
                2'b10: count <= count + 1;
                2'b01: count <= count - 1;
                default: count <= count;
            endcase
        end
    end
endmodule
