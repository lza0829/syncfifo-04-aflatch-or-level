// Occupancy lamps: full / empty / almost-full / almost-empty from live level.
//
// 将满灯(almost_full)支持两条回落纪律，由参数 AF_STICKY 与运行端口
// af_sticky_mode 共同选择（任一为 1 即粘灯）：
//   af_level (跟水位，缺省)：almost_full = (level >= AF_LEVEL)。
//       水位当拍低于将满阈值即灭，不等将空。与 data/fixtures/level_truth.txt
//       的刻度真值、以及从未冲过将满的样本完全一致。
//   af_sticky (粘灯)：一旦 level >= AF_LEVEL 亮过，触发器锁存，
//       直到 level <= AE_LEVEL（落到将空阈值及以下）才清零熄灭；
//       两阈值之间保持。锁存状态是本模块实例内的带时钟触发器，
//       每个队列各自一份，甲乙队列互不串动；它不是锁存器(latch)。
//
// 阈值数字 AF_LEVEL/AE_LEVEL 来自 rtl/fifo_params.vh（AF=12, AE=4），本题不改。
module fifo_flags #(
    parameter integer ADDR_W    = 4,
    parameter integer DEPTH     = 16,
    parameter integer AF_LEVEL  = 12,
    parameter integer AE_LEVEL  = 4,
    parameter integer AF_STICKY = 0
) (
    input  wire                 clk,
    input  wire                 rst_n,
    // 运行时纪律选择：接 1'b1 = 粘灯；接 0 或悬空 = 跟水位。
    // 用 === 1'b1 严格判定，旧激励不连接该端口时读到 z 也安全落到跟水位。
    input  wire                 af_sticky_mode,
    input  wire [ADDR_W:0]      level,
    output wire                 full,
    output wire                 empty,
    output reg                  almost_full,
    output wire                 almost_empty
);
    assign full         = (level == DEPTH[ADDR_W:0]);
    assign empty        = (level == {(ADDR_W+1){1'b0}});
    assign almost_empty = (level <= AE_LEVEL[ADDR_W:0]);

    wire af_threshold_hit = (level >= AF_LEVEL[ADDR_W:0]);
    wire ae_threshold_hit = (level <= AE_LEVEL[ADDR_W:0]);
    wire sticky_sel       = (AF_STICKY != 0) || (af_sticky_mode === 1'b1);

    // 粘灯历史：同步于时钟、异步复位的触发器（综合为 DFF，绝不是 latch）。
    reg af_latch;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            af_latch <= 1'b0;
        else if (af_threshold_hit)
            af_latch <= 1'b1;   // 冲过将满：亮过即锁
        else if (ae_threshold_hit)
            af_latch <= 1'b0;   // 落到将空及以下：才许灭
        // 处于两阈值中间时不显式赋值 -> 触发器保持。
    end

    // 对外将满灯：跟水位走当前阈值比较（组合、当拍）；粘灯走本实例锁存态。
    always @(*) begin
        if (sticky_sel)
            almost_full = af_latch;
        else
            almost_full = af_threshold_hit;
    end
endmodule
