# 04 · 灵魂之核 8 个自定义补丁与暗月小岛（Map 920）离线排雷报告

扫描脚本：`tools/soulcore_audit/audit_mpqs.py`（严格只读，原始数据见 `mpq_audit_raw.json`）

## 一、8 个自定义补丁包体积与资产明细

| 补丁文件 | 体积 (MB) | 清单文件数 | DBC | ADT | WDT | M2 | BLP | 备注 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `patch-7.MPQ` | 360.60 | 1,321 | 0 | 351 | 2 | 251 | 226 | 含 `azeroth`/`kalimdor`/`northrend`/`icecrowncitadel` 等地形 |
| `patch-C.MPQ` | 213.63 | 2,433 | 0 | 0 | 0 | 157 | 858 | 模型与贴图资源 |
| `patch-D.MPQ` | 170.46 | 392 | 0 | 94 | 13 | 0 | 261 | 含 **`islandgeneric` 50 个文件**（暗月小岛地形底座） |
| `patch-M.MPQ` | 722.38 | 2,462 | 0 | 0 | 0 | 276 | 1,910 | 高清/自定义模型与贴图 |
| `patch-R.MPQ` | 385.28 | 6,475 | 0 | 0 | 0 | 15 | 5,637 | 贴图资源包 |
| `patch-T.MPQ` | 363.37 | 16,698 | 0 | 0 | 0 | 5,947 | 4,804 | 大规模模型/装备/外观包 |
| `zhCN/patch-zhCN-U.MPQ` | 34.09 | 1,070 | 0 | 0 | 0 | 6 | 1,044 | 中文界面/贴图资源 |
| `zhCN/patch-zhCN-Z.MPQ` | 9.95 | 359 | **38** | 0 | 0 | 0 | 319 | **核心：全部 38 张自定义 DBC** |

## 二、暗月小岛（Map 920）核实结果
直接从 `zhCN/patch-zhCN-Z.MPQ` 的 `DBFilesClient\Map.dbc` 读取：
- `ID = 920`
- `Directory = islandgeneric`
- `Name (enUS) = Darkmoon Island`
- `Name (zhCN) = 暗月小岛`
- `Fields = 66`（与 12340 原版列数完全一致）
- 对应地形文件位于 `patch-D.MPQ`（`World\Maps\islandgeneric\*`，共 50 个文件）

## 三、38 张自定义 DBC 表头全量对账
- 对照 `reference/3.3.5a-dbc.tsv` 逐张核对列数（另 1 张 `CharHairTextures.dbc` 不在原版参考清单中）：
  - **全部 37 张参考追踪表列数 100% 吻合，0 个列数冲突**！
  - 重点外观表（`ItemDisplayInfo`: 59,537 行 × 25 列、`CharSections`: 18,305 行 × 10 列、`CreatureDisplayInfo`: 24,989 行 × 16 列、`Spell`: 50,187 行 × 234 列）表头全部合法。

## 四、国服历史遗留 `alternate.MPQ` 排雷
- `Data\alternate.MPQ` 实测存在（97,256,727 字节）。
- `benilla-wotlk` 原版遇到该文件会直接报错拒绝启动。
- **Beta 0.1（零魔改原版）**：通过 `D:\WoW335\Benilla_Beta01\WoW_View\` 只读硬链接视图排除该文件，不改动原客户端。
- **Beta 0.2（预适配试验版）**：支持 `WOW_SKIP_ALTERNATE_MPQ=1`（默认开启于 `soulcore-client`），无需再维护硬链接视图。

## 五、实证深查：地形块、模型版本、贴图格式与回退行数统计（`tools/soulcore_audit/audit_soulcore_assets.py`）
1. **暗月小岛（`islandgeneric`）地形文件头**：
   - `World\Maps\islandgeneric\islandgeneric.wdt`：`MVER` 版本 `18`（标准 WotLK 3.3.5a）。
   - 共 `49` 个 `.adt` 文件（抽检 10 个）：10/10 均为 `MVER` 版本 `18`。
2. **自定义补丁模型与贴图抽检（4 个大包共 165 个 M2 + 200 张 BLP）**：
   - `patch-T.MPQ`：`MD20 v264`（50/50）、`BLP2 type 1`（50/50）
   - `patch-M.MPQ`：`MD20 v264`（50/50）、`BLP2 type 1`（50/50）
   - `patch-C.MPQ`：`MD20 v264`（50/50）、`BLP2 type 1`（50/50）
   - `patch-R.MPQ`：`MD20 v264`（15/15）、`BLP2 type 1`（50/50）
   - **结论**：抽检样本 100% 为纯正 WotLK 3.3.5a 格式，未混入新版格式。
3. **10 张重点自定义 DBC 中文覆盖率实查**：
   - `Map`、`AreaTable`、`BarberShopStyle`、`DungeonEncounter`、`Faction`、`LFGDungeons`、`MapDifficulty`、`Spell`、`TalentTab`、`WorldSafeLocs` 全部 `rescued_rows = 0`（现有所有带英文的行均已填好中文）。Phase 2 的空值保底回退作为后续新增补丁的安全护栏保留。
