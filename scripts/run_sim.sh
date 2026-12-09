#!/bin/sh
set -e
ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/data/runs"
mkdir -p "$OUT"
cd "$ROOT"

RTL="rtl/fifo_mem.v rtl/fifo_ptr.v rtl/fifo_flags.v rtl/sync_fifo.v"

# 1) 主激励：六组读写对拍场景
iverilog -g2012 -I rtl -o "$OUT/tb_sync_fifo.vvp" \
  $RTL tb/tb_sync_fifo.v
vvp "$OUT/tb_sync_fifo.vvp" | tee "$OUT/sim.log"
grep -q "TB_PASS" "$OUT/sim.log"

# 2) 水位刻度激励：0..DEPTH 逐档核对空/将空/将满/满真值
iverilog -g2012 -I rtl -o "$OUT/tb_level_marks.vvp" \
  $RTL tb/tb_level_marks.v
vvp "$OUT/tb_level_marks.vvp" | tee "$OUT/marks.log"
grep -q "MARKS_PASS" "$OUT/marks.log"

# 3) 将满灯回落纪律：同一回落轨迹跑跟水位/粘灯两档 + 甲乙双队列隔离
sh "$ROOT/scripts/run_fall.sh" both

# 把两档回落节选并入波形节选日志，页面与外部解析都能在 sim.log 里复现回落过程。
{
  echo "==== FALL_TRACE af_level（跟水位：level<12 当拍灭）===="
  grep -E 'FALL_(POLICY|STOP|PASS|FAIL)' "$OUT/fall_af_level.log" || true
  echo "==== FALL_TRACE af_sticky（粘灯：冲过12锁亮，<=4才灭）===="
  grep -E 'FALL_(POLICY|STOP|PASS|FAIL)' "$OUT/fall_af_sticky.log" || true
} >> "$OUT/sim.log"

echo "SIM_SUITE_PASS" | tee -a "$OUT/sim.log"
