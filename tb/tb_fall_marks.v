`timescale 1ns/1ps
`include "../rtl/fifo_params.vh"

// tb_fall_marks.v —— 将满灯回落纪律核对（本题核心轨迹）。
//
// 同一条“冲上再落到中间档”的轨迹，在两种灯纪律下各跑一遍（同一编译产物，
// 仅 plusarg 翻面），中段停水位的将满灯必须整段相反：
//   +AF_STICKY=0  (或 +AF_POLICY=level)   -> af_level 跟水位：level<12 当拍灭
//   +AF_STICKY=1  (或 +AF_POLICY=sticky)  -> af_sticky 粘灯：冲过12后锁亮，
//                                            落到 level<=4(将空) 才灭
//
// 轨迹：
//   甲队 A：0 -> 12(过将满) -> 16(冲顶) -> 12 -> 11 -> 9 -> 7 -> 5
//           -> 4(将空边界) -> 0(排空)，每个中间档都停稳核对（多档停水位）。
//   乙队 B：先灌到 8（从未冲过将满）并在甲队整个回落期间保持 8，
//           核对乙的将满灯不被甲的回落纪律串亮串灭；
//           末尾乙自己再 0->14(冲过12)->7，证明粘灯锁存状态按队列实例各自独立。
//
// 机器可读行 FALL_STOP / FALL_PASS 由 harness/fall_check.py 对账；
// +VCD=<path> 可额外导出波形。
module tb_fall_marks;
    localparam integer DATA_W = `FIFO_DATA_W;
    localparam integer DEPTH  = `FIFO_DEPTH;
    localparam integer ADDR_W = `FIFO_ADDR_W;
    localparam integer AF_LVL = `FIFO_AF_LEVEL;
    localparam integer AE_LVL = `FIFO_AE_LEVEL;

    reg                  clk;
    reg                  rst_n;

    // 甲队 A 激励与灯
    reg                  a_wr_en;
    reg  [DATA_W-1:0]    a_wr_data;
    reg                  a_rd_en;
    wire [DATA_W-1:0]    a_rd_data;
    wire                 a_full;
    wire                 a_empty;
    wire                 a_af;
    wire                 a_ae;
    wire [ADDR_W:0]      a_level;

    // 乙队 B 激励与灯
    reg                  b_wr_en;
    reg  [DATA_W-1:0]    b_wr_data;
    reg                  b_rd_en;
    wire [DATA_W-1:0]    b_rd_data;
    wire                 b_full;
    wire                 b_empty;
    wire                 b_af;
    wire                 b_ae;
    wire [ADDR_W:0]      b_level;

    // 纪律翻面输入（同时接到甲乙两个队列；各自灯模块内有独立锁存器）
    reg                  pol_mode;
    integer              pol_sticky;
    reg  [1023:0]        vcd_path;

    integer              i;
    integer              errors;
    integer              a_latch_ref; // TB 侧甲队粘灯参考模型
    integer              b_latch_ref; // TB 侧乙队粘灯参考模型

    sync_fifo #(
        .DATA_W(DATA_W), .DEPTH(DEPTH), .ADDR_W(ADDR_W),
        .AF_LEVEL(AF_LVL), .AE_LEVEL(AE_LVL)
    ) dut_a (
        .clk(clk), .rst_n(rst_n),
        .wr_en(a_wr_en), .wr_data(a_wr_data),
        .rd_en(a_rd_en), .rd_data(a_rd_data),
        .full(a_full), .empty(a_empty),
        .almost_full(a_af), .almost_empty(a_ae),
        .level(a_level), .af_sticky_mode(pol_mode)
    );

    sync_fifo #(
        .DATA_W(DATA_W), .DEPTH(DEPTH), .ADDR_W(ADDR_W),
        .AF_LEVEL(AF_LVL), .AE_LEVEL(AE_LVL)
    ) dut_b (
        .clk(clk), .rst_n(rst_n),
        .wr_en(b_wr_en), .wr_data(b_wr_data),
        .rd_en(b_rd_en), .rd_data(b_rd_data),
        .full(b_full), .empty(b_empty),
        .almost_full(b_af), .almost_empty(b_ae),
        .level(b_level), .af_sticky_mode(pol_mode)
    );

    initial clk = 1'b0;
    always #5 clk = ~clk;

    initial begin
        if ($value$plusargs("VCD=%s", vcd_path)) begin
            $dumpfile(vcd_path);
            $dumpvars(0, tb_fall_marks);
        end
    end

    // 多等一个空闲沿，让水位寄存器与灯寄存器/组合逻辑都稳定在“停水位”上。
    task automatic settle;
        begin
            @(posedge clk);
            #2;
        end
    endtask

    task automatic a_push(input [DATA_W-1:0] d);
        begin
            @(posedge clk); #1;
            a_wr_en   = 1'b1;
            a_wr_data = d;
            @(posedge clk); #1;
            a_wr_en   = 1'b0;
        end
    endtask

    task automatic a_pop;
        begin
            @(posedge clk); #1;
            a_rd_en = 1'b1;
            @(posedge clk); #1;
            a_rd_en = 1'b0;
        end
    endtask

    task automatic b_push(input [DATA_W-1:0] d);
        begin
            @(posedge clk); #1;
            b_wr_en   = 1'b1;
            b_wr_data = d;
            @(posedge clk); #1;
            b_wr_en   = 1'b0;
        end
    endtask

    task automatic b_pop;
        begin
            @(posedge clk); #1;
            b_rd_en = 1'b1;
            @(posedge clk); #1;
            b_rd_en = 1'b0;
        end
    endtask

    // 甲队停水位核对并输出 FALL_STOP。ord 约定：
    //   0=上升到12  1=冲顶16  2=回落到12  3/4/5/6=中段 11/9/7/5
    //   7=落到4(将空边界)  8=排空0  9=乙自轨迹期间甲仍在0
    task automatic report_a(input integer ord_id);
        integer exp_af;
        integer exp_ae;
        begin
            // 独立参考模型：按当前停稳水位推进“粘灯历史”，再按所选纪律给期望。
            if (a_level >= AF_LVL)
                a_latch_ref = 1;
            else if (a_level <= AE_LVL)
                a_latch_ref = 0;
            exp_af = pol_sticky ? a_latch_ref : (a_level >= AF_LVL);
            exp_ae = (a_level <= AE_LVL);
            $display("FALL_STOP pol=%0d q=A ord=%0d level=%0d full=%0d empty=%0d af=%b ae=%b exp_af=%0d exp_ae=%0d",
                     pol_sticky, ord_id, a_level, a_full, a_empty,
                     a_af, a_ae, exp_af, exp_ae);
            if (a_af !== exp_af[0]) begin
                $display("FAIL FALL_AF q=A ord=%0d level=%0d got=%b exp=%0d sticky=%0d",
                         ord_id, a_level, a_af, exp_af, pol_sticky);
                errors = errors + 1;
            end
            if (a_ae !== exp_ae[0]) begin
                $display("FAIL FALL_AE q=A ord=%0d level=%0d got=%b exp=%0d",
                         ord_id, a_level, a_ae, exp_ae);
                errors = errors + 1;
            end
        end
    endtask

    // 乙队停水位核对。ord 约定：101..108=甲队回落各核对点上乙保持在8；
    //   201=乙排空到0  202=乙自己冲到14  203=乙回落到7。
    task automatic report_b(input integer ord_id);
        integer exp_af;
        integer exp_ae;
        begin
            if (b_level >= AF_LVL)
                b_latch_ref = 1;
            else if (b_level <= AE_LVL)
                b_latch_ref = 0;
            exp_af = pol_sticky ? b_latch_ref : (b_level >= AF_LVL);
            exp_ae = (b_level <= AE_LVL);
            $display("FALL_STOP pol=%0d q=B ord=%0d level=%0d full=%0d empty=%0d af=%b ae=%b exp_af=%0d exp_ae=%0d",
                     pol_sticky, ord_id, b_level, b_full, b_empty,
                     b_af, b_ae, exp_af, exp_ae);
            if (b_af !== exp_af[0]) begin
                $display("FAIL FALL_AF q=B ord=%0d level=%0d got=%b exp=%0d sticky=%0d",
                         ord_id, b_level, b_af, exp_af, pol_sticky);
                errors = errors + 1;
            end
            if (b_ae !== exp_ae[0]) begin
                $display("FAIL FALL_AE q=B ord=%0d level=%0d got=%b exp=%0d",
                         ord_id, b_level, b_ae, exp_ae);
                errors = errors + 1;
            end
        end
    endtask

    initial begin
        errors = 0;
        a_latch_ref = 0;
        b_latch_ref = 0;
        a_wr_en = 1'b0; a_wr_data = 8'h00; a_rd_en = 1'b0;
        b_wr_en = 1'b0; b_wr_data = 8'h00; b_rd_en = 1'b0;
        pol_mode = 1'b0;

        // 纪律翻面：plusarg 显式指定；两种写法都认，缺省跟水位。
        pol_sticky = 0;
        if ($test$plusargs("AF_STICKY=1"))
            pol_sticky = 1;
        else if ($test$plusargs("AF_POLICY=sticky"))
            pol_sticky = 1;
        else if ($test$plusargs("AF_POLICY=af_sticky"))
            pol_sticky = 1;
        pol_mode = pol_sticky[0];
        // 机器可读横幅只打数值 pol，纪律名由日志文件名/脚本参数对应，避免字符串向量填充。
        if (pol_sticky)
            $display("FALL_POLICY name=af_sticky pol=1");
        else
            $display("FALL_POLICY name=af_level pol=0");

        // 复位
        rst_n = 1'b0;
        repeat (3) @(posedge clk);
        #1;
        rst_n = 1'b1;
        repeat (2) @(posedge clk);
        #2;

        // 乙队先灌到中段 8（从未冲过将满），之后整段保持，充当甲队回落的隔离对照。
        for (i = 0; i < 8; i = i + 1)
            b_push(8'hB0 + i[7:0]);
        settle;
        report_b(101);

        // 甲队上升：0 -> 12（越过将满阈值）-> 16（冲顶）。
        for (i = 0; i < AF_LVL; i = i + 1)
            a_push(8'hA0 + i[7:0]);
        settle;
        report_a(0); // L=12，阈值档（两纪律都亮）
        for (i = AF_LVL; i < DEPTH; i = i + 1)
            a_push(8'hA0 + i[7:0]);
        settle;
        report_a(1); // L=16 冲顶
        if (a_full !== 1'b1 || a_level != DEPTH[ADDR_W:0]) begin
            $display("FAIL A peak full/level full=%b level=%0d", a_full, a_level);
            errors = errors + 1;
        end

        // 甲队回落，多档停水位核对；每个甲核对点同时记录乙，查串亮串灭。
        repeat (4) a_pop; settle; report_a(2); report_b(102); // 16->12
        repeat (1) a_pop; settle; report_a(3); report_b(103); // 12->11 中段
        repeat (2) a_pop; settle; report_a(4); report_b(104); // ->9  中段
        repeat (2) a_pop; settle; report_a(5); report_b(105); // ->7  中段
        repeat (2) a_pop; settle; report_a(6); report_b(106); // ->5  中段
        repeat (1) a_pop; settle; report_a(7); report_b(107); // ->4  将空边界
        repeat (4) a_pop; settle; report_a(8); report_b(108); // ->0  排空
        if (a_empty !== 1'b1 || a_level != 0) begin
            $display("FAIL A drain empty/level empty=%b level=%0d", a_empty, a_level);
            errors = errors + 1;
        end

        // 乙队独立轨迹：先排空自己的 8，再亲自冲过将满到 14，回落停在 7。
        repeat (8) b_pop; settle; report_b(201); // B L=0
        for (i = 0; i < 14; i = i + 1)
            b_push(8'hC0 + i[7:0]);
        settle;
        report_b(202); // B L=14 冲过将满
        repeat (7) b_pop; settle; report_b(203); // B L=7 中段：粘灯仍亮 / 跟水位已灭
        report_a(9); // 此时甲仍在 0，甲的将满灯两纪律都应为灭

        if (errors == 0)
            $display("FALL_PASS pol=%0d errors=0", pol_sticky);
        else
            $display("FALL_FAIL pol=%0d errors=%0d", pol_sticky, errors);
        $finish;
    end
endmodule
