# 01 · 灵魂之核专属内测端架构与改动总览

## 一、双轨隔离策略

| 形态 | 分支 / 目录 | 用途 | 改动范围 |
| :--- | :--- | :--- | :--- |
| 稳定主力端 | `D:\WoW335\WowClient_3.3.5_12340_zhCN\` | 日常线上主力 | **严格只读，零改动** |
| 上游主分支 | `D:\魔兽源码\benilla-wotlk` (`main @ 78e87264`) | 干净上游基线 | **零改动** |
| Beta 0.1 零魔改原版 | `build/soulcore-beta-01` → `D:\WoW335\Benilla_Beta01\` | 验货基准线 | 仅新增云端编译工作流，源码零魔改 |
| Beta 0.2 预适配试验版 | `exp/soulcore-beta-02` → `D:\WoW335\Benilla_Beta02\` | 中文化/输入法/专属外壳预适配 | 独立 git worktree `D:\魔兽源码\benilla-wotlk-exp02` |

## 二、Beta 0.2 核心改动清单

1. **多语言数据表空值回退加固**（Phase 2，`crates/benilla-formats/src/locale.rs`）
   - 原版在非英文语言包下无条件用目标语言槽位覆盖英文槽位（列 0）。
   - 加固后：仅当目标槽位字符串偏移有效且指向非空字符串时才覆盖；私服自定义行若仅填了英文、中文为空或越界，自动保留英文保底，避免变成空白。
   - 新增 5 组边界单元测试。

2. **Windows 中文输入法、中文字体兜底与中文断行**（Phase 3）
   - 接入 `WindowEvent::Ime`（启用/禁用/预编辑候选/确认上屏）到输入分发链路与键盘采集器。
   - 输入框获焦时自动启用系统输入法，预编辑期间拦截 `Enter`/`Escape`/`Tab`/`Backspace`/`Delete`/方向键，防止误发消息或误删文字；失焦时自动关闭输入法。
   - 字体引擎自动探测并挂载客户端自带中文 TTF（`ZYKai_T`、`ZYHei`、`ZYKai_C` 等），并增加 Windows 下无客户端中文字体时的系统字体兜底。
   - **修复关键隐藏缺陷**：字形缓存先前在后备字体成形时误用请求字体 ID 作为缓存键，改为保存真实成形的 `GlyphRef::font_id` 并在命中与首次光栅化两条路径都使用真实字体 ID。
   - 中文自动折行支持无空格汉字逐字断行，并加入基础标点避头尾规则，英文单词与物品链接颜色段保持完整不拆散。

3. **8 个自定义补丁离线扫雷与可选跳过国服审查补丁**（Phase 4）
   - 新增只读脚本 `tools/soulcore_audit/audit_mpqs.py`，完整扫描 8 个自定义补丁与中文语言包。
   - 新增可选环境变量 `WOW_SKIP_ALTERNATE_MPQ=1`（默认关闭，不影响上游测试断言），启用后温和跳过 `alternate.MPQ`。

4. **5 大插件全量静态对账**（Phase 5）
   - 新增只读脚本 `tools/soulcore_audit/audit_addons.py`，扫描全部 84 个 Lua/XML 文件（109,484 行）。

5. **协议与跨图稳定性审计**（Phase 6）
   - 核实 `SendAddonMessage`（含 `WHISPER`、`LANG_ADDON`、原始字节透传）与 `CHAT_MSG_ADDON` 四参数事件已实现。
   - 核实 `SMSG_TRANSFER_PENDING` / `SMSG_NEW_WORLD` / `MSG_MOVE_WORLDPORT_ACK` 按 `Map.dbc` 动态加载，无硬编码拦截自定义地图 `920`。

6. **灵魂之核专属扩展壳子与中文诊断**（Phase 7 & 8，`crates/soulcore-client/`）
   - 通过官方预留的 `benilla_app::run_with` 构建独立启动器，保持与上游核心解耦。
   - 默认指向 `soulcore.ccwu.cc:3724` 并自动启用 `WOW_SKIP_ALTERNATE_MPQ=1`。
   - 窗口标题：`灵魂之核 SoulCore · Beta 0.2`。
   - 启动时只读核查客户端目录、`.soulcore_sync.json` 补丁清单版本及 5 个核心插件，写入 `benilla-config/Logs/soulcore-startup.log`。
   - 安装崩溃钩子写入 `benilla-config/Logs/soulcore-crash.log`（附中文排查建议）。
   - 提供可选零开销性能记录器（`SOULCORE_PERF_LOG=1`），每 5 秒记录平均帧率与帧耗时至 `benilla-config/Logs/soulcore-perf.log`。

## 三、实测构建与验货凭据

| 版本 | 云端任务 | CI 门禁 | 成品路径 | 体积 | SHA256（本地与云端日志完全一致） | 云端暂存清理 |
| :--- | :--- | :--- | :--- | :---: | :--- | :---: |
| Beta 0.1 零魔改原版 | `run 51087415433`（52m54s） | —（零魔改基线） | `D:\WoW335\Benilla_Beta01\benilla.exe` | 146.70 MB（153,826,304 字节） | `b3be8dcdc5c7f10a1700bd7bbc3fbd65aec3c8395eaefc359ccbdfccb21b8b75` | 已删除（剩余 0） |
| Beta 0.2 预适配试验版 | `run 51114391281`（51m47s） | `linux-gates` 全绿（32m53s） | `D:\WoW335\Benilla_Beta02\soulcore-client.exe` | 146.78 MB（153,906,688 字节） | `8673c2de3772def3ebf2ed87f8e2e8c14ba39c9765a933d36609892857da0d24` | 已删除（剩余 0） |

- 主分支 `D:\魔兽源码\benilla-wotlk` 保持干净，停留在 `main @ 78e87264`。
- 稳定主力客户端 `D:\WoW335\WowClient_3.3.5_12340_zhCN\` 全程只读，未改动任何文件。
- **验证边界说明**：两版成品均已通过云端编译、校验码核对、以及 Beta 0.2 目标单元测试门禁；但游戏画面、输入法候选框体验、暗月小岛实际渲染、插件实机交互与主城帧率/内存仍需 BOSS 上机实测终验。
