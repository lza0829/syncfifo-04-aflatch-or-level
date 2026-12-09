# 将满灯纪律（AF lamp discipline）

本题只解决“水位先冲过将满(AF=12)、再掉回两阈值中间(AE=4 与 AF=12 之间)”时
将满灯听哪条规则的问题。阈值数字（`rtl/fifo_params.vh` 的 `AF=12 / AE=4 / DEPTH=16`）
与 `data/fixtures/level_truth.txt` 中从未冲过将满的样本一律不改。

| 档位 | 目录/标记 | 规则 | 回落中段 11/9/7/5 的将满灯 |
| --- | --- | --- | --- |
| 跟水位（缺省） | [`af_level/`](af_level/policy.txt) | `almost_full = (level >= 12)`，当拍随水位，低于 12 即灭 | `0 0 0 0` |
| 粘灯 | [`af_sticky/`](af_sticky/policy.txt) | 冲过 12 后锁亮，落到 `level <= 4` 才灭（实例内 DFF） | `1 1 1 1` |

同一条“冲上 16 → 回落，多档停在 11/9/7/5”的轨迹，两档中段亮灭**整段相反**；
`harness/fall_check.py` 解析 `data/runs/fall_af_level.log` 与
`data/runs/fall_af_sticky.log` 逐档核对，并校验乙队列（全程停在 8、从未冲过将满）
的将满灯不被甲队列的回落纪律串亮串灭。

## 翻面后重走同一回落

```bash
# 方式一：标记文件（控制面 / 脚本共用）
echo af_sticky > harness/policies/active
bash scripts/run_fall.sh active          # 只重跑活动档，写 data/runs/fall_af_sticky.log

# 方式二：环境变量
AF_POLICY=af_sticky bash scripts/run_fall.sh active

# 方式三：不翻面，一次把两档都跑出来并自动供合取门禁比对
bash scripts/run_sim.sh                  # 含主对拍 + 刻度 + 两档回落，轨迹并入 data/runs/sim.log
bash scripts/run_fall.sh both            # 只跑回落两档
```

页面上可在「满空灯位」页用“跟水位 / 粘灯”开关翻面（`POST /api/policy`），
「水位刻度」页保持阈值真值表不变，「合取总评」把“回落纪律”作为独立门禁，
灯位页、刻度页、总评的对外亮灭结论由同一份 `FALL_STOP` 节选对账，不会互相打架。

> 本题不包含“满后再写锁队”和“空读读口钉字”，那两项是后续题目，未在此实现中并题。
