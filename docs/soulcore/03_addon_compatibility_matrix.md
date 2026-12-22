# 03 · 五大核心插件全量静态兼容性矩阵

扫描对象（严格只读）：`D:\WoW335\WowClient_3.3.5_12340_zhCN\Interface\AddOns\`

## 一、扫描规模总览

| 插件 | 脚本/布局文件数 | 总行数 | 注册事件数 | 控件类型数 | 方法调用数 | 插件通信文件数 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `Journal`（冒险指南） | 24 | 80,446 | 15 | 7 | 119 | 2 |
| `Transmog`（栏位幻化衣柜） | 34 | 21,585 | 6 | 10 | 235 | 6 |
| `WarbandCamp`（战团领地） | 18 | 5,006 | 5 | 9 | 110 | 2 |
| `AIO_Client`（通信底座） | 6 | 2,154 | 4 | 3 | 55 | 1 |
| `GuildLevels`（公会等级） | 2 | 293 | 5 | 4 | 29 | 1 |
| **合计** | **84** | **109,484** | **25（去重）** | **16（含自定义模板名）** | **339（去重）** | **12** |

## 二、核心结论

1. **事件兼容：25 / 25（100% 命中，零缺失）**
   - 所有 5 个插件调用的 `RegisterEvent(...)` 事件名在 `benilla-ui` / `benilla-app` 中均有对应实现。
2. **控件类型兼容：全部核心原生控件已覆盖**
   - `Frame`、`Button`、`CheckButton`、`EditBox`、`ScrollFrame`、`Slider`、`StatusBar`、`GameTooltip`、`Model`、`PlayerModel`、`DressUpModel` 均已存在。
3. **疑似缺失的 47 个大写全局调用分类说明**
   - 绝大多数为暴雪原版 `FrameXML` Lua 辅助函数（启动时从客户端 MPQ 直接加载），例如 `ShowUIPanel`、`HideUIPanel`、`StaticPopup_Show`、`FauxScrollFrame_*`、`PanelTemplates_*`、`EasyMenu`、`CloseDropDownMenus`、`ChatFrame_AddMessageEventFilter` 等。
   - `RegisterAddonMessagePrefix`：大灾变 4.0 才引入的 API，3.3.5a 原版不存在（插件中通常自带判空保护，实测时重点观察）。
   - `IsGMClient` / `GetStateMapId` / `GetPlayersInWorld` / `RegisterPlayerEvent` / `RegisterServerEvent`：服务端或 GM 专用/框架内部名称，需在实机上观察是否有报错弹窗。

完整机器扫描原始明细见同目录 `addon_audit_raw.json`。

## 三、二次核查：剩余方法候选说明
对 `addon_audit_raw.json` 中 `missing_methods` 的前缀过滤共得到 55 个候选方法，逐一人工复核后全部为**插件自身定义的内部方法**（如 `ClearSetDetail`、`RefreshPendingGlows`、`SetBackpacksTabActive`、`IsOutfitAppearanceCompatible`、`SetTileLook` 等），**未发现缺失的 WoW 3.3.5a 核心引擎控件方法**。

## 四、待实机重点核验项
- `Journal`（8 万行中文数据表）首次加载内存占用与打开延迟；
- `Transmog` 内嵌 3D `DressUpModel` / `PlayerModel` 试衣间旋转缩放与新外观显示；
- `WarbandCamp` / `AIO_Client` / `GuildLevels` 的 `CHAT_MSG_ADDON`（含 `WHISPER`）压缩包收发完整性。
