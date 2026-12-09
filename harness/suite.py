"""Multi-goal gate: wave sim pass AND synth latch-free AND scoreboard/lamps agree."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import List

from harness import level_table, policy, synth_parse, wave_parse, fall_check

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "runs"


def _run(script: str) -> tuple[bool, str]:
    path = ROOT / "scripts" / script
    RUNS.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        ["sh", str(path)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=180,
    )
    text = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
    return proc.returncode == 0, text


def run_simulation() -> dict:
    ok, log = _run("run_sim.sh")
    fall = fall_check.verify()
    tail = [ln for ln in log.splitlines() if ln.strip()][-10:]
    lines = [
        "波形节选含：六组读写对拍、0..16 水位刻度逐档、以及甲队“冲上再回落多档停水位”双纪律节选。",
        f"回落纪律机器核对：{'通过（中段两档整段相反，乙队隔离）' if fall['ok'] else '未通过'}",
        *tail,
    ][-16:]
    return {
        "title": "波形节选",
        "summary": "六组激励、水位刻度激励与回落双纪律节选均通过" if ok and fall["ok"] else "波形节选未通过",
        "lines": lines or ["（无输出）"],
        "table": {
            "headers": ["项", "结果"],
            "rows": [
                ["主激励", "通过" if ok else "失败"],
                ["水位刻度激励", "通过" if ok else "失败"],
                ["回落纪律·双档翻面", "通过" if fall["ok"] else "失败"],
                ["波形标记", wave_parse.sim_banner()],
            ],
        },
        "ok": ok and fall["ok"],
        "log": log,
    }


def run_synth() -> dict:
    ok, log = _run("run_synth.sh")
    status = synth_parse.synth_status()
    # Prefer live log when just ran
    latch_hit = synth_parse.latch_hit(log) if log else status["latch_hit"]
    ok = ok and (not latch_hit) and ("SYNTH_PASS" in log)
    lines = [ln for ln in log.splitlines() if ln.strip()][-12:] or status["lines"]
    return {
        "title": "综合体检",
        "summary": "未发现锁存器痕迹" if ok else "综合体检未通过",
        "lines": lines or ["（无输出）"],
        "table": {
            "headers": ["项", "结果"],
            "rows": [
                ["综合脚本", "通过" if ok else "失败"],
                ["锁存器痕迹", "有" if latch_hit else "无"],
            ],
        },
        "ok": ok,
        "log": log,
    }


def scoreboard_view() -> dict:
    rows = wave_parse.scenario_rows()
    ok = all(r[2] == "过" for r in rows) if rows else False
    banner = wave_parse.sim_banner()
    return {
        "title": "读写对拍",
        "summary": "激励与期望队列对齐" if ok else "尚未通过对拍（请先跑波形节选）",
        "lines": [
            "对拍内容覆盖顺序灌排、交替读写、空读满写、中途复位、阈值灯位与同拍读写。",
            f"最近仿真标记：{banner}",
        ],
        "table": {"headers": ["序号", "用例", "状态"], "rows": rows},
        "ok": ok,
    }


def flags_view() -> dict:
    marks = level_table.marks_ok()
    fall = fall_check.verify()
    active = policy.active_policy()
    ok = marks and fall["ok"]
    return {
        "title": "满空灯位",
        "summary": (
            f"当前纪律：{policy.LABELS[active]}（{active}）；满/空/将满/将空与水位、回落双档节选自洽"
            if ok else "灯位尚未由仿真确认，或回落纪律核对未通过"
        ),
        "lines": [
            "满灯：水位到顶(16)时应亮，不能再写入；空灯：水位归零(0)时应亮，不能再读出。",
            "将空：水位 ≤ 4 点亮（两纪律一致）；将满阈值固定 AF=12，刻度真值与从未冲过将满的样本不改。",
            "将满·跟水位(af_level，缺省)：当前水位 ≥12 即亮；冲上后回落到 11 的当拍就灭，不等将空。",
            "将满·粘灯(af_sticky)：一旦 ≥12 亮过即锁存，回落中段 11/9/7/5 仍亮，落到 ≤4 才灭；锁存按队列实例独立。",
            *fall["lines"][:3],
        ],
        "table": {
            "headers": ["灯位 / 纪律", "对外结论（与刻度页、总评同一份仿真节选）"],
            "rows": [
                ["满", "水位 == 16 亮，不能再写入"],
                ["空", "水位 == 0 亮，不能再读出"],
                ["将空", "水位 <= AE=4 亮"],
                ["将满·跟水位", "水位 >= AF=12 亮；回落低于 12 当拍灭（中段 11/9/7/5 全灭）"],
                ["将满·粘灯", "冲过 12 后锁亮；中段 11/9/7/5 全亮，落到 <=4 才灭"],
                ["回落中段对照", "同一轨迹 11/9/7/5：跟水位 0-0-0-0，粘灯 1-1-1-1，整段相反"],
                ["乙队列隔离", "乙保持水位 8 未冲过将满，两纪律下将满恒灭，不被甲串亮串灭"],
                ["当前活动纪律", f"{active}（{policy.LABELS[active]}）；翻面写 harness/policies/active 或设 AF_POLICY"],
            ],
        },
        # 逐停档量化对照表 + 乙队隔离表，供灯位页直接核对“亮灭结论”。
        "tables": [fall["table"], *fall["tables"]],
        "active_policy": active,
        "fall": {"ok": fall["ok"], "swap_ok": fall["swap_ok"], "errors": fall["errors"]},
        "ok": ok,
    }


def policy_view() -> dict:
    """灯纪律翻面控制面：返回当前纪律与两档对照结论。"""
    fall = fall_check.verify()
    active = policy.active_policy()
    return {
        "title": "将满灯纪律",
        "summary": f"当前为{policy.LABELS[active]}（{active}）；翻面后重跑同一回落，中段亮灭整段对调",
        "lines": [
            "跟水位 af_level：level<12 当拍灭，与水位刻度真值表同源。",
            "粘灯 af_sticky：亮过就锁，落到 level<=4 才灭；甲乙队列各有独立锁存。",
            "翻面：POST /api/policy {\"policy\":\"af_sticky\"}，或 echo af_sticky > harness/policies/active 后跑 scripts/run_fall.sh active。",
            *fall["lines"][:2],
        ],
        "table": {
            "headers": ["纪律", "回落中段 11/9/7/5 将满", "熄灭条件"],
            "rows": [
                ["af_level 跟水位", "0 / 0 / 0 / 0（全灭）", "当前水位 < 12 当拍即灭"],
                ["af_sticky 粘灯", "1 / 1 / 1 / 1（全亮）", "水位落到 <= AE=4 才灭"],
            ],
        },
        "tables": [fall["table"]],
        "active_policy": active,
        "ok": fall["ok"],
    }


def set_active_policy(name: str) -> dict:
    normalized = policy.set_active_policy(name)
    return {
        "title": "将满灯纪律",
        "summary": f"已翻面为{policy.LABELS[normalized]}（{normalized}）；请重跑回落核对",
        "lines": [
            f"活动标记 harness/policies/active 已写入 {normalized}。",
            "运行 AF_POLICY=" + normalized + " scripts/run_fall.sh active 可只重跑该档；",
            "scripts/run_sim.sh 会两档都跑并自动核对整段对调与乙队隔离。",
        ],
        "active_policy": normalized,
        "ok": True,
    }


def level_view() -> dict:
    rows = level_table.truth_rows()
    ok = level_table.marks_ok() and bool(rows)
    return {
        "title": "水位刻度",
        "summary": f"对照表共 {len(rows)} 档水位（AF=12 / AE=4 阈值数字未改）" if rows else "缺少水位对照表",
        "lines": [
            "刻度从空到满逐档列出空灯、将空、将满、满灯的期望；跑完波形节选后刻度激励逐档核对。",
            "本表是“当前水位→灯”的刻度真值（即跟水位 af_level 规则）；0..11 等从未冲过将满的样本与 fixture 原样一致，本题不改。",
            "粘灯 af_sticky 是“冲过将满之后”的历史保持规则，只改变回落中段(5..11)的将满灯结论，不改任何阈值数字与本表；两档逐档对照见『满空灯位』页。",
        ],
        "table": {
            "headers": ["水位", "空", "将空", "将满", "满"],
            "rows": rows,
        },
        "ok": ok,
    }


def catalog_view() -> dict:
    rtl = sorted((ROOT / "rtl").glob("*.v"))
    hdr = sorted((ROOT / "rtl").glob("*.vh"))
    tb = sorted((ROOT / "tb").glob("*.v"))
    rows = (
        [[p.name, "器件"] for p in rtl]
        + [[p.name, "参数头"] for p in hdr]
        + [[p.name, "激励"] for p in tb]
    )
    return {
        "title": "器件一览",
        "summary": f"共 {len(rtl)} 个器件、{len(hdr)} 个参数头、{len(tb)} 套激励",
        "lines": [f"{name}（{kind}）" for name, kind in rows],
        "table": {"headers": ["文件", "类别"], "rows": rows},
        "ok": len(rtl) >= 4 and len(tb) >= 2,
    }


def contrast_view() -> dict:
    return {
        "title": "对照说明",
        "summary": "仿真过不等于综合过；两边都要绿才算多项总评完成",
        "lines": [
            "只跑波形、不跑综合：锁存器问题不会暴露。",
            "只跑综合、不跑波形：读写对拍与满空灯位无法核。",
            "多项总评要求：波形节选、综合体检、读写对拍、满空灯位同时通过。",
        ],
        "table": {
            "headers": ["只做一半", "后果"],
            "rows": [
                ["只仿真", "可能漏掉锁存器"],
                ["只综合", "可能漏掉功能对拍"],
                ["不看水位刻度", "阈值灯位可能漂"],
            ],
        },
        "ok": True,
    }


def run_suite() -> dict:
    sim = run_simulation()
    syn = run_synth()
    board = scoreboard_view()
    flags = flags_view()
    levels = level_view()
    fall = fall_check.verify()
    parts: List[str] = [
        f"波形节选：{'过' if sim['ok'] else '否'}",
        f"综合体检：{'过' if syn['ok'] else '否'}",
        f"读写对拍：{'过' if board['ok'] else '否'}",
        f"满空灯位：{'过' if flags['ok'] else '否'}",
        f"水位刻度：{'过' if levels['ok'] else '否'}",
        f"回落纪律：{'过' if fall['ok'] else '否'}",
    ]
    ok = bool(
        sim["ok"] and syn["ok"] and board["ok"]
        and flags["ok"] and levels["ok"] and fall["ok"]
    )
    return {
        "title": "合取总评",
        "summary": "全部通过" if ok else "未全部通过",
        "lines": parts,
        "report": "多项总评报告\n" + "\n".join(parts) + ("\n总评：通过" if ok else "\n总评：未通过"),
        "table": {
            "headers": ["门禁", "结果"],
            "rows": [[a.split("：")[0], a.split("：")[1]] for a in parts],
        },
        "ok": ok,
    }
