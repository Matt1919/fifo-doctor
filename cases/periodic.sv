module periodic_queue (
  input clock, reset, push, pop,
  input [15:0] in_data,
  output [15:0] out_data,
  output empty, full
);
  localparam DEPTH=10;
  reg [15:0] storage [0:9];
  reg [3:0] used, write_index, read_index;
  assign empty = used == 0;
  assign full = used == DEPTH;
  wire send_ok = push && !full;
  wire take_ok = pop && !empty;
  assign out_data = storage[read_index];
  always @(posedge clock) begin
    if (reset) begin
      used <= 0;
      read_index <= 0;
      write_index <= 0;
    end else begin
      if (take_ok) read_index <= read_index == 9 ? 0 : read_index + 1;
      if (send_ok) begin
        storage[write_index] <= in_data;
        write_index <= write_index == 9 ? 0 : write_index + 1;
      end
      if (send_ok && !take_ok) used <= used + 1;
      if (!send_ok && take_ok) used <= used - 1;
    end
  end
endmodule
