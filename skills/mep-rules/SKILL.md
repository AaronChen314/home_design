---
name: mep-rules
description: 家装水电点位规划、国标回路划分（GB 50096 / 50311 / 50242 / 50015）、开关防装门后铁律、房间标配点位与 `VariantState.mep` 结构化落盘规范。在深化水电点位、过 `hd solve-check` 水电审计或导出第 6 张水电施工图时使用。
---

# 家装水电点位规划与施工规矩规范 (`mep-rules`)

所有水电深化统一落盘到 `variants/<v>/state.json` 的 **`mep` 字段**（`points: list[MepPoint]` + `circuits: list[MepCircuit]`）。写完后运行 `hd solve-check` 自动审计、`hd export` 自动追加第 6 张 `06_水电点位与回路图`、`hd quote` 自动由按面积粗估切换为按实测点位/回路算量。

---

## 一、国标回路划分参考（`mep.circuits`）

| 回路前缀 | 系统 (`system`) | 覆盖范围 | 导线/管径 (`wire_spec`) | 断路器 (`breaker_spec`) | 常规走法 (`routing`) |
|---|---|---|---|---|---|
| `L1..Ln` | `light` | 照明灯具（每路 `≤ 16` 盏） | `BV 2.5mm²` | `C16 1P+N` | `ceiling`（走顶） |
| `S1..Sn` | `power` | 一般五孔/USB插座（每路 `≤ 12` 点） | `BV 2.5mm²` | `C16 1P+N 30mA漏保` | `floor`（走地） |
| `K1..Kn` | `power` | 厨房独立插座（含烟机/冰箱，≥10 点分两路） | `BV 4mm²` | `C25 1P+N 30mA漏保` | `ceiling`（厨卫走顶） |
| `B1..Bn` | `power` | 各卫生间独立插座 | `BV 4mm²` | `C20 1P+N 30mA漏保` | `ceiling`（厨卫走顶） |
| `AC1..ACn` | `power` | 挂机两台一路 / 柜机与中央空调独立 | `BV 4mm²` | `C20/C25 1P+N` | `ceiling` |
| `W1` | `weak` | 弱电箱至各房间网口/电视（星形不接头） | `Cat6 非屏蔽` | `—` | `floor`（距强电 ≥300mm） |
| `C1 / H1` | `cold` / `hot` | 进水总阀/热水器至各用水点（左热右冷） | `PPR De25/20` | `—` | `ceiling`（水走顶） |
| `D1` | `drain` | 地漏与墙排至立管（45°斜接、坡度 ≥2.6%） | `PVC De50` | `—` | `floor` |

---

## 二、五大硬性施工铁律（`hd solve-check` 自动拦截）

1. **开关严禁装门后（`MEP_SWITCH_BEHIND_DOOR`）**：
   - 优先装在**门把手（门锁）一侧**，离门框 `150~200mm`，离地 `1300mm`；
   - 绝不可落在平开门 `90°` 开启扇形扫掠区内；卫生间与露天阳台开关装在门外。
2. **卫生间强制防水插座（`MEP_BATH_NON_WATERPROOF_SOCKET`）**：
   - 卫生间禁止放普通 `socket` / `socket_usb`，一律使用 `socket_wp`（配防溅盒）；马桶侧必配 `cold` 冷水角阀。
3. **开关与灯具 100% 闭环关联（`MEP_UNLINKED_LIGHT` / `MEP_SWITCH_NO_LINKS`）**：
   - 每一盏主灯、筒灯、吊灯与 `strip` 灯带都必须被至少一个开关的 `links` 引用；不允许空挂开关或跨半套房（`> 8m`）误控。
4. **标准安装高度（`MEP_HEIGHT_OUT_OF_RANGE`）**：
   - 常规墙面开关：`1300mm`（允许 `1100~1450mm`）；卧室床头双控开关：`650~1000mm`；
   - 常规插座：`300mm`（严禁低于 `200mm` 防受潮踢碰）；台面插座：`1100~1250mm`；
   - 挂机空调插座：`2000~2200mm`（允许 `1800~2400mm`）；油烟机插座：`2150~2200mm`。
5. **分房间标配清单（`MEP_ROOM_POINT_SHORTAGE` + `MEP_MISSING_PANEL`）**：
   - **全屋**：必须有 `panel`（强电箱）与 `weak_panel`（弱电箱，两者间距 `≥ 300mm`）；
   - **双人卧室（≥ 8㎡）**：必配 `switch2` 双控（门口 + 床头）且床两侧插座 `≥ 2` 个；
   - **厨房**：必配 `socket_hood`（烟机插座）且台面+冰箱插座 `≥ 4` 个，建议配 `smoke`（燃气/烟感报警）；
   - **客厅**：插座 `≥ 4` 个（建议电视墙 4 + 沙发两侧 2）。
