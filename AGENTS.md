# AGENTS.md — Home Design MVP (`hd`) 工程治理宪法

本仓库是一个**纯确定性家装设计 Agent 工具箱（`hd` CLI + 领域 Skills + 多版本工程文件夹）**，配合外部多模态 GUI Harness（Antigravity / Claude Code / Codex）完成全平层住宅从非标 `.dwg` 解析到 3D 渲染、单柜木作深化、全案报价、施工图 `.dwg` / `.skp` / BOM 导出与零断链打包的端到端工作流。

---

## 一、必须严格遵守的 6 条防过度设计红线（由 `scripts/arch_guard.py` 强制守护）

1. **第一铁律：零服务端、零数据库、零大模型 SDK（纯 CLI 工具边界）**
   - 严禁在代码中 `import` 任何 Web 框架（`fastapi`, `flask`, `django`, `starlette`, `tornado`, `aiohttp`）、数据库或持久化引擎（`sqlalchemy`, `sqlite3`, `redis`, `pymongo`, `psycopg`）、Agent 框架（`langchain`, `langgraph`, `autogen`, `crewai`）或任何大模型 SDK（`openai`, `anthropic`, `google.genai`, `litellm`）。
   - 所有多模态识图、审美判断与多轮规划均由外部 Harness 完成；本仓库 **100% 只做纯确定性文件读写、几何计算、SVG/DXF 渲染与无头 Blender 脚本生成**。

2. **第二铁律：单文件 <= 300 行硬上限 + 禁用无意义抽象类**
   - `src/` 下所有 `.py` 源码文件（含空行与注释）不得超过 **300 行**。
   - 严禁定义 `Base*` 或 `Abstract*` 抽象基类（Pydantic 的 `BaseModel` 与标准库继承除外），严禁写复杂工厂模式或元编程注册表。优先使用 **`Pydantic BaseModel` + 纯函数**。

3. **第三铁律：数据契约冻结机制（Schema-First Lock）**
   - `src/hd/schema.py` 是全仓库唯一的事实契约（定义 `BaseShell` 与 `VariantState`）。
   - 开发或扩展某个子命令/校验规则时，默认**禁止顺手修改 `schema.py`**；确需新增字段时，必须单独提交 Schema 变更并采用 `Optional[...] = None` 向后兼容扩展。

4. **第四铁律：垂直窄切片开发纪律**
   - 每个增量开发任务严格限定为 **单次聚焦 <= 2 个源码文件 + 对应单元测试**，禁止一次性铺开跨层大重构。
   - 新增校验规则直接在 `src/hd/spatial/rules/` 新增单文件规则函数并在 `validator.py` 注册，不修改核心框架。

5. **第五铁律：禁止静默吞异常（Fail-Loud）**
   - 严禁出现裸 `except:` 或 `except Exception: pass`（或仅 `continue` / `return None` 吞掉异常）。
   - 找不到文件、JSON 格式错误、引用的 `wall_id` / `room_id` 不存在、坐标退化时，必须显式抛出带有具体文件路径与字段路径上下文的 `ValueError` / `FileNotFoundError`。

6. **第六铁律：零第三方冗余封装（薄胶水原则）**
   - 直接调用 `ezdxf`、`shapely`、`pydantic`、`bpy` 原生 API，严禁自造 `GeometryEngineWrapper`、`CadManager` 等中间包装层。

---

## 二、共享资源与项目工作区多版本目录规范（「共享资产库 + 1 份只读底图 + 多方案独立目录」）

仓库根目录集中托管跨项目复用的预核验 `+Y` 3D 家具白名单库 [`assets_library/`](assets_library/index.json) 与共享 2K 多通道 PBR 贴图/HDRI 库 `textures_library/`；任何真实或示例家装项目都必须遵循以下目录结构（禁止把多套方案塞进同一个大 JSON）：

```text
<project_dir>/
├── inputs/                  # 原始输入：raw_all.dwg / .dxf、风格参考图、sheets_index.svg
├── base/                    # 【唯一只读地基】全方案共享物理红线（左下角对齐 0,0 毫米坐标）
│   ├── base_shell.json      # 承重墙、原隔墙、门窗洞口、排污立管、梁柱、房间外轮廓
│   └── base.svg             # 含 elevation_markers.png 层高与门窗标高确认图
├── assets/                  # 项目级归一化 3D 资产与 palettes/*.json 自定义色板
├── variants/                # 【多方案并行沙盒】每套方案独立子目录，支持多 Agent 并行深化
│   ├── v1_keep_3rooms/
│   │   ├── state.json       # 相对 base 的拆改墙 ID + 新建墙 + 房间软硬装 + 材质灯光机位
│   │   ├── layout_2d.svg    # hd solve-check 刷新产出（含 .png 与 overlay/ 叠图差分）
│   │   ├── .snapshots/      # 每次校验通过（0 errors）自动快照
│   │   ├── elevations/      # hd millwork-elevations 2D 定制木作立面展开图 (.svg)
│   │   ├── renders_pbr/     # hd render-suite 渲染成果（另含 renders_clay/、renders_cutaway/）
│   │   ├── millwork_studio/ # hd millwork-studio 独立单柜 LOD 350 深化模型、四合一 CAD 与拆单表
│   │   ├── quotation/       # hd quote 上海三档硬装·主材·定制预算 CSV、交互式 HTML 工作台与 JSON
│   │   ├── exports/         # hd export 5 图联排 .dxf/.dwg、SketchUp .dae/.glb/.rb/.skp 与 BOM
│   │   └── bundle/          # hd bundle 零断链交互画册与自包含交付包
│   └── v2_open_study/
│       └── ...
└── .hd_logs/                # 第三方进程（dwg2dxf / ODA / Blender）详细运行日志
```

---

## 三、CLI 输出信噪比准则

- 所有 `hd` 子命令的标准输出（`stdout`）**严格输出单条精简 JSON 摘要（格式化后 < 25 行）**，包含 `ok`、核心计数、关键诊断与输出文件路径。
- 第三方外部进程（`dwg2dxf`、ODA、Blender）的冗长控制台输出全部重定向写入项目 `.hd_logs/` 目录，严禁刷屏污染 Harness 上下文。
- `hd solve-check` 发现碰撞、挡门或承重墙误拆时，必须返回非零退出码（`exit 1`）并输出包含**具体毫米差值与周边富余空间修复建议（Actionable Diagnostics）**的结构化列表。
