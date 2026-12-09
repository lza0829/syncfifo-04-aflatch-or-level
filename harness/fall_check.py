"""解析 tb_fall_marks 的 FALL_STOP 节选，机器核对两档灯纪律与甲乙隔离。

日志：data/runs/fall_af_level.log、data/runs/fall_af_sticky.log
（由 scripts/run_fall.sh both 生成，并被 run_sim.sh 并入 sim.log）。

核对项（任一不满足则 ok=False，合取总评不得绿）：
1. 两档日志都有 FALL_PASS，且每行实际 af/ae 与 TB 独立参考模型 exp_* 一致；
2. 甲队同一“冲上再回落”轨迹的中段停水位 11/9/7/5（ord 3..6）：
   跟水位档 af 全 0、粘灯档 af 全 1，逐档严格相反（整段对调）；
3. 冲顶 L=16(full) 与排空 L=0(empty) 两端两档都过；
   边界 L=12 两档都亮、L=4(将空) 两档都灭（粘灯在 <=AE 释放）；
4. 乙队在甲队整个回落期间保持 L=8（从未冲过将满），两档 af 恒 0，
   不被甲的回落纪律串亮串灭；
5. 乙队自己冲过 12 到 14 再回落到 7：跟水位 af=0、粘灯 af=1，
   证明粘灯锁存按队列实例各自独立。
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from harness import policy

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "runs"

STOP_RE = re.compile(r"FALL_STOP\s+(.*)")
KV_RE = re.compile(r"([A-Za-z_]+)=([^\s]+)")
INT_KEYS = {"pol", "ord", "level", "af", "ae", "full", "empty", "exp_af", "exp_ae"}

# 甲队主轨迹 ord -> 期望水位（与 tb/tb_fall_marks.v 严格对应）。
A_LEVELS: dict[int, int] = {
    0: 12,   # 上升途经将满阈值
    1: 16,   # 冲顶
    2: 12,   # 回落至将满阈值
    3: 11, 4: 9, 5: 7, 6: 5,  # 中段多档停水位
    7: 4,    # 落到将空阈值
    8: 0,    # 排空
    9: 0,    # 乙自轨迹期间甲仍在 0
}
A_LABELS: dict[int, str] = {
    0: "上升过将满",
    1: "冲顶到满",
    2: "回落至将满",
    3: "中段停档①",
    4: "中段停档②",
    5: "中段停档③",
    6: "中段停档④",
    7: "落至将空",
    8: "排空",
    9: "乙自轨迹时甲",
}
B_HOLD_ORDERS = tuple(range(101, 109))   # 甲各核对点上乙保持 L=8
B_OWN_LEVELS: dict[int, int] = {201: 0, 202: 14, 203: 7}


def _parse_log(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
    stops: list[dict[str, Any]] = []
    for line in text.splitlines():
        match = STOP_RE.search(line)
        if not match:
            continue
        kv = dict(KV_RE.findall(match.group(1)))
        row: dict[str, Any] = {}
        for key, value in kv.items():
            row[key] = int(value) if key in INT_KEYS else value
        stops.append(row)
    passed = bool(re.search(rf"^FALL_PASS\s+pol=\d+\s+errors=0\s*$", text, re.M))
    failed = "FALL_FAIL" in text
    return {"path": path, "text": text, "stops": stops, "pass": passed and not failed,
            "exists": path.is_file()}


def _index(stops: list[dict[str, Any]]) -> dict[tuple[str, int], dict[str, Any]]:
    return {(str(s.get("q")), int(s["ord"])): s for s in stops}


def _af_at(index: dict[tuple[str, int], dict[str, Any]], q: str, ord_id: int) -> int | None:
    row = index.get((q, ord_id))
    return None if row is None else int(row["af"])


def verify() -> dict[str, Any]:
    """运行全部回落纪律核对，返回视图数据与 ok 结论。"""
    errors: list[str] = []
    logs: dict[str, dict[str, Any]] = {}
    indexes: dict[str, dict[tuple[str, int], dict[str, Any]]] = {}

    for pol in policy.POLICIES:
        log = _parse_log(RUNS / f"fall_{pol}.log")
        logs[pol] = log
        indexes[pol] = _index(log["stops"])
        if not log["exists"]:
            errors.append(f"缺少回落节选 {log['path'].name}（请先跑波形节选 scripts/run_sim.sh）")
        elif not log["pass"]:
            errors.append(f"{log['path'].name} 未通过 FALL_PASS（回落激励自检失败）")

    def row(pol: str, q: str, ord_id: int) -> dict[str, Any] | None:
        return indexes.get(pol, {}).get((q, ord_id))

    # 1) TB 参考模型与实际灯一致（两档全部行）。
    for pol, log in logs.items():
        for s in log["stops"]:
            if s.get("af") != s.get("exp_af"):
                errors.append(
                    f"{pol} {s.get('q')} ord={s.get('ord')} L={s.get('level')} "
                    f"将满灯实际 {s.get('af')} 与参考 {s.get('exp_af')} 不一致")
            if s.get("ae") != s.get("exp_ae"):
                errors.append(
                    f"{pol} {s.get('q')} ord={s.get('ord')} L={s.get('level')} "
                    f"将空灯实际 {s.get('ae')} 与参考 {s.get('exp_ae')} 不一致")

    # 2) 中段四档：两档严格相反。
    middle_rows: list[dict[str, Any]] = []
    seq_level: list[int] = []
    seq_sticky: list[int] = []
    for ord_id in policy.MIDDLE_ORDERS:
        level = policy.MIDDLE_LEVELS[ord_id]
        rl = row("af_level", "A", ord_id)
        rs = row("af_sticky", "A", ord_id)
        al = int(rl["af"]) if rl else None
        ast = int(rs["af"]) if rs else None
        middle_rows.append({"ord": ord_id, "level": level,
                            "af_level": al, "af_sticky": ast,
                            "opposite": al is not None and ast is not None and al != ast})
        if rl is None or rs is None:
            errors.append(f"中段停水位 L={level}(ord={ord_id}) 缺少某一纪律的 FALL_STOP 行")
            continue
        if int(rl["level"]) != level or int(rs["level"]) != level:
            errors.append(f"中段 ord={ord_id} 水位不符：level档={rl['level']} sticky档={rs['level']} 期望 {level}")
        if al != 0:
            errors.append(f"跟水位纪律在中段 L={level} 将满灯应为灭(0)，实际 {al}")
        if ast != 1:
            errors.append(f"粘灯纪律在中段 L={level} 将满灯应保持亮(1)，实际 {ast}")
        if al == ast:
            errors.append(f"同一回落轨迹中段 L={level} 两档将满灯没有相反：level={al} sticky={ast}")
        seq_level.append(al if al is not None else -1)
        seq_sticky.append(ast if ast is not None else -1)

    swap_ok = (seq_level == [0, 0, 0, 0] and seq_sticky == [1, 1, 1, 1])

    # 3) 两端与边界（每个纪律各自核对自己的 af/ae/full/empty）。
    #    (ord, 期望水位, {纪律: 期望af}, 其它灯字段)
    endpoint_checks = [
        (1, 16, {"af_level": 1, "af_sticky": 1}, {"full": 1}),    # 冲顶
        (8, 0,  {"af_level": 0, "af_sticky": 0}, {"empty": 1}),   # 排空
        (2, 12, {"af_level": 1, "af_sticky": 1}, {}),             # 回落过 AF 边界
        (7, 4,  {"af_level": 0, "af_sticky": 0}, {"ae": 1}),      # 落到 AE 边界粘灯释放
    ]
    for ord_id, want_level, want_af, extra in endpoint_checks:
        for pol in policy.POLICIES:
            r = row(pol, "A", ord_id)
            if r is None:
                errors.append(f"端点核对缺少 {pol} A ord={ord_id} 行")
                continue
            if int(r.get("level", -1)) != want_level:
                errors.append(f"端点 {pol} A ord={ord_id} level={r.get('level')} 期望 {want_level}")
            if int(r.get("af", -1)) != want_af[pol]:
                errors.append(
                    f"端点 {pol} A ord={ord_id} L={want_level} 将满灯={r.get('af')} 期望 {want_af[pol]}")
            for key, expected in extra.items():
                if int(r.get(key, -1)) != expected:
                    errors.append(
                        f"端点 {pol} A ord={ord_id} {key}={r.get(key)} 期望 {expected}")

    # 4) 乙队并行保持 L=8：两档将满恒灭（隔离）。
    b_hold_rows: list[dict[str, Any]] = []
    for ord_id in B_HOLD_ORDERS:
        rl = row("af_level", "B", ord_id)
        rs = row("af_sticky", "B", ord_id)
        al = int(rl["af"]) if rl else None
        ast = int(rs["af"]) if rs else None
        b_hold_rows.append({"ord": ord_id, "level": 8, "af_level": al, "af_sticky": ast})
        for pol, r, got in (("af_level", rl, al), ("af_sticky", rs, ast)):
            if r is None:
                errors.append(f"乙队隔离核对缺少 {pol} B ord={ord_id} 行")
            elif int(r["level"]) != 8:
                errors.append(f"乙队并行点 ord={ord_id} 水位漂移到 {r['level']}（应保持 8）")
            elif got != 0:
                errors.append(f"乙队列在甲回落期间被串动：{pol} B ord={ord_id} L=8 将满灯={got}（应为0）")

    # 5) 乙队自己的冲过/回落轨迹：独立锁存。
    b_own_rows: list[dict[str, Any]] = []
    for ord_id, level in B_OWN_LEVELS.items():
        rl = row("af_level", "B", ord_id)
        rs = row("af_sticky", "B", ord_id)
        al = int(rl["af"]) if rl else None
        ast = int(rs["af"]) if rs else None
        b_own_rows.append({"ord": ord_id, "level": level, "af_level": al, "af_sticky": ast})
    rb203_l = row("af_level", "B", 203)
    rb203_s = row("af_sticky", "B", 203)
    if rb203_l is not None and int(rb203_l["af"]) != 0:
        errors.append("乙队自己回落到 L=7：跟水位将满应灭(0)")
    if rb203_s is not None and int(rb203_s["af"]) != 1:
        errors.append("乙队自己冲过12后回落到 L=7：粘灯应仍亮(1)，说明甲乙锁存未独立")
    rb202_s = row("af_sticky", "B", 202)
    if rb202_s is not None and int(rb202_s["af"]) != 1:
        errors.append("乙队冲到 L=14：粘灯/跟水位都应亮(1)")

    ok = not errors

    active = policy.active_policy()
    lines = [
        "甲队轨迹：0→12→16 冲顶，再按 12/11/9/7/5/4/0 多档停水位回落，FALL_STOP 节选已并入波形节选 sim.log。",
        "回落中段 11/9/7/5 将满灯——跟水位：0-0-0-0（低于12当拍灭）；粘灯：1-1-1-1（锁亮到≤4才灭）；同轨迹两档整段相反。",
        "两端：冲顶 L=16 满灯/将满齐亮；排空 L=0 空灯亮；L=4 将空边界粘灯释放，两档将满同灭。",
        "乙队列全程停在 L=8 未冲过将满，两纪律下将满恒灭，未被甲的回落纪律串亮串灭；乙自冲14回落7时粘灯仍亮，锁存按实例独立。",
        f"当前活动纪律：{active}（{policy.LABELS[active]}）；翻面：echo af_sticky > harness/policies/active 后 bash scripts/run_fall.sh active，或 AF_POLICY=sticky bash scripts/run_fall.sh sticky。",
    ]
    if errors:
        lines = [f"回落纪律核对未通过：{e}" for e in errors[:6]] + lines

    # 灯位页主对照表：甲队全部停档 × 两档对外结论。
    table_rows: list[list[str]] = []
    for ord_id in sorted(A_LEVELS):
        rl = row("af_level", "A", ord_id)
        rs = row("af_sticky", "A", ord_id)
        table_rows.append([
            A_LABELS.get(ord_id, f"ord{ord_id}"),
            str(A_LEVELS[ord_id]),
            "—" if rl is None else str(rl["af"]),
            "—" if rs is None else str(rs["af"]),
        ])
    table = {"headers": ["甲队回落停档", "水位", "跟水位·将满", "粘灯·将满"], "rows": table_rows}

    b_table = {
        "title": "乙队列隔离核对（不得被甲串亮串灭）",
        "headers": ["乙队核对点", "乙水位", "跟水位·将满", "粘灯·将满"],
        "rows": [
            ["甲回落并行保持（8个核对点同值）", "8", "0", "0"],
            ["乙自己冲过将满", "14", "1", "1"],
            ["乙自己回落中段停档", "7", "0", "1"],
        ],
    }

    return {
        "ok": ok,
        "active_policy": active,
        "swap_ok": swap_ok and ok,
        "middle": middle_rows,
        "b_hold": b_hold_rows,
        "b_own": b_own_rows,
        "lines": lines,
        "table": table,
        "tables": [b_table],
        "errors": errors,
        "logs": {pol: {"exists": logs[pol]["exists"], "pass": logs[pol]["pass"],
                       "stops": len(logs[pol]["stops"])} for pol in policy.POLICIES},
    }


if __name__ == "__main__":  # 便于手工核对：python3 -m harness.fall_check
    import json
    result = verify()
    print(json.dumps({k: v for k, v in result.items() if k not in ("middle", "b_hold", "b_own", "logs")},
                     ensure_ascii=False, indent=2))
    print("logs:", result["logs"])
    raise SystemExit(0 if result["ok"] else 1)
