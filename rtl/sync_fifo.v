// Top-level synchronous queue: storage + pointers + occupancy lamps.
`include "fifo_params.vh"

module sync_fifo #(
    parameter integer DATA_W    = `FIFO_DATA_W,
    parameter integer DEPTH     = `FIFO_DEPTH,
    parameter integer ADDR_W    = `FIFO_ADDR_W,
    parameter integer AF_LEVEL  = `FIFO_AF_LEVEL,
    parameter integer AE_LEVEL  = `FIFO_AE_LEVEL,
    // 将满灯纪律缺省档：0=跟水位(af_level，与刻度真值一致)；1=粘灯(af_sticky)。
    // 运行时还可用端口 af_sticky_mode 翻面；两者任一生效即为粘灯。
    parameter integer AF_STICKY = 0
) (
    input  wire                 clk,
    input  wire                 rst_n,
    input  wire                 wr_en,
    input  wire [DATA_W-1:0]    wr_data,
    input  wire                 rd_en,
    output wire [DATA_W-1:0]    rd_data,
    output wire                 full,
    output wire                 empty,
    output wire                 almost_full,
    output wire                 almost_empty,
    output wire [ADDR_W:0]      level,
    // 将满灯纪律运行时选择（1=粘灯，0/悬空=跟水位）。旧激励按名连接、不接此口即缺省。
    input  wire                 af_sticky_mode
);
    wire [ADDR_W-1:0] wptr;
    wire [ADDR_W-1:0] rptr;
    wire              we;
    wire              ptr_full;
    wire              ptr_empty;

    assign we = wr_en & ~ptr_full;

    fifo_ptr #(
        .DEPTH(DEPTH),
        .ADDR_W(ADDR_W)
    ) u_ptr (
        .clk   (clk),
        .rst_n (rst_n),
        .push  (wr_en),
        .pop   (rd_en),
        .wptr  (wptr),
        .rptr  (rptr),
        .count (level),
        .full  (ptr_full),
        .empty (ptr_empty)
    );

    fifo_mem #(
        .DATA_W(DATA_W),
        .DEPTH (DEPTH),
        .ADDR_W(ADDR_W)
    ) u_mem (
        .clk   (clk),
        .we    (we),
        .waddr (wptr),
        .wdata (wr_data),
        .raddr (rptr),
        .rdata (rd_data)
    );

    fifo_flags #(
        .ADDR_W    (ADDR_W),
        .DEPTH     (DEPTH),
        .AF_LEVEL  (AF_LEVEL),
        .AE_LEVEL  (AE_LEVEL),
        .AF_STICKY (AF_STICKY)
    ) u_flags (
        .clk              (clk),
        .rst_n            (rst_n),
        .af_sticky_mode   (af_sticky_mode),
        .level            (level),
        .full             (full),
        .empty            (empty),
        .almost_full      (almost_full),
        .almost_empty     (almost_empty)
    );
endmodule
