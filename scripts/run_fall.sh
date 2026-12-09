#!/bin/sh
# 回落纪律核对：编译一次 tb_fall_marks，用 plusarg 翻面跑同一回落轨迹。
# 用法：
#   scripts/run_fall.sh both     # 跑 af_level + af_sticky 两档并各自出日志/VCD（默认）
#   scripts/run_fall.sh level    # 只跑跟水位 +AF_STICKY=0 -> data/runs/fall_af_level.log
#   scripts/run_fall.sh sticky   # 只跑粘灯   +AF_STICKY=1 -> data/runs/fall_af_sticky.log
#   scripts/run_fall.sh active    # 按 AF_POLICY 环境变量或 harness/policies/active 标记选档
# 翻面示例：
#   echo af_sticky > harness/policies/active && AF_POLICY=sticky scripts/run_fall.sh active
set -e
ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/data/runs"
mkdir -p "$OUT"
cd "$ROOT"

RTL="rtl/fifo_mem.v rtl/fifo_ptr.v rtl/fifo_flags.v rtl/sync_fifo.v"
VVP="$OUT/tb_fall_marks.vvp"

iverilog -g2012 -I rtl -o "$VVP" \
  $RTL tb/tb_fall_marks.v

run_one() {
    pol="$1"      # af_level | af_sticky
    stick="$2"    # 0 | 1
    log="$OUT/fall_${pol}.log"
    # 相对路径（脚本已 cd 到 ROOT），避免长绝对路径灌进 TB 字符串寄存器。
    vcd="data/runs/fall_${pol}.vcd"
    echo "== run fall discipline: ${pol} (AF_STICKY=${stick}) =="
    vvp "$VVP" "+AF_STICKY=${stick}" "+VCD=${vcd}" 2>&1 | tee "$log"
    grep -q "FALL_PASS pol=${stick}" "$log"
}

resolve_active() {
    p="${AF_POLICY:-}"
    if [ -z "$p" ] && [ -f "$ROOT/harness/policies/active" ]; then
        p="$(tr -d '[:space:]' < "$ROOT/harness/policies/active")"
    fi
    case "$p" in
        sticky|af_sticky) echo "af_sticky" ;;
        level|af_level|"") echo "af_level" ;;
        *) echo "$p" ;;
    esac
}

case "${1:-both}" in
    both|"")
        run_one af_level 0
        run_one af_sticky 1
        ;;
    level|af_level)
        run_one af_level 0
        ;;
    sticky|af_sticky)
        run_one af_sticky 1
        ;;
    active)
        active_pol="$(resolve_active)"
        case "$active_pol" in
            af_level)  run_one af_level 0 ;;
            af_sticky) run_one af_sticky 1 ;;
            *) echo "unknown AF_POLICY: ${active_pol}" >&2; exit 2 ;;
        esac
        ;;
    *)
        echo "usage: $0 [both|level|sticky|active]" >&2
        exit 2
        ;;
esac

echo "FALL_SUITE_PASS"
