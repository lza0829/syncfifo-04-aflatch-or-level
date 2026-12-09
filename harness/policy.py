"""将满灯(almost_full)回落纪律的选择与命名。

两档纪律（本题只允许这两档，阈值数字 AF=12 / AE=4 不动）：

* ``af_level``（跟水位，缺省）：``almost_full = (level >= AF_LEVEL)``，
  水位当拍低于将满阈值即灭，不等将空。与 ``data/fixtures/level_truth.txt``
  的刻度真值、以及从未冲过将满的样本一致。
* ``af_sticky``（粘灯）：一旦 ``level >= AF_LEVEL`` 亮过即锁存，
  直到 ``level <= AE_LEVEL``（落到将空阈值及以下）才灭；
  锁存态是每个队列灯模块实例内的触发器，甲乙队列互不串动。

翻面方式（任选其一，优先级从高到低）：
1. 环境变量 ``AF_POLICY=af_sticky``（也接受 ``sticky`` / ``level``）；
2. 标记文件 ``harness/policies/active``（内容为 ``af_level`` 或 ``af_sticky``）；
3. 缺省 ``af_level``。

``scripts/run_fall.sh`` 与本模块共用同一约定；``run_sim.sh`` 会强制两档都跑，
用于核对同一回落轨迹中段亮灭整段相反。
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POLICY_DIR = ROOT / "harness" / "policies"
ACTIVE_MARKERS = ("active", "current", "selected", "policy", "ACTIVE")

POLICIES: tuple[str, ...] = ("af_level", "af_sticky")
LABELS: dict[str, str] = {
    "af_level": "跟水位",
    "af_sticky": "粘灯",
}
# 同一回落轨迹上、严格处于两阈值之间的停水位档（甲队 ord 3..6）。
MIDDLE_ORDERS: tuple[int, ...] = (3, 4, 5, 6)
MIDDLE_LEVELS: dict[int, int] = {3: 11, 4: 9, 5: 7, 6: 5}


def normalize(name: str | None) -> str | None:
    """把常见写法归一到 af_level / af_sticky；无法识别返回 None。"""
    if name is None:
        return None
    token = name.strip().lower().replace("-", "_")
    if token in ("af_level", "level", "follow", "water"):
        return "af_level"
    if token in ("af_sticky", "sticky", "latch", "latched"):
        return "af_sticky"
    return None


def marker_policy() -> str | None:
    for marker in ACTIVE_MARKERS:
        path = POLICY_DIR / marker
        if path.is_file():
            found = normalize(path.read_text(encoding="utf-8", errors="replace"))
            if found:
                return found
    # 兼容在某一档目录里放 SELECTED 标记的写法。
    for pol in POLICIES:
        if (POLICY_DIR / pol / "SELECTED").is_file():
            return pol
    return None


def active_policy() -> str:
    """当前对外选用的纪律；环境变量 > 标记文件 > 缺省跟水位。"""
    env = normalize(os.environ.get("AF_POLICY")) or normalize(os.environ.get("AF_LAMP_POLICY"))
    if env:
        return env
    marked = marker_policy()
    if marked:
        return marked
    return "af_level"


def set_active_policy(policy: str) -> str:
    """写入活动标记文件供脚本/页面翻面；返回归一后的纪律名。"""
    normalized = normalize(policy)
    if normalized not in POLICIES:
        raise ValueError(f"未知将满灯纪律: {policy!r}（只支持 {POLICIES}）")
    POLICY_DIR.mkdir(parents=True, exist_ok=True)
    (POLICY_DIR / "active").write_text(normalized + "\n", encoding="utf-8")
    return normalized
