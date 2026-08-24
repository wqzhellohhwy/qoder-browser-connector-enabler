# Qoder Browser Connector Enabler - 知识库文档

> 本文档是项目从问题发现到修复完成的全过程技术档案，事无巨细。
> 面向维护者/高级用户，包含：机制原理、每个 patch 的来龙去脉、脚本用法、回滚与排查。

---

## 1. 背景：为什么要做这个项目

### 1.1 症状

Qoder（基于 VS Code 的 AI IDE）内置的浏览器工具 `browser-use`（MCP）在访问部分网站时出现：

- **Google 搜索**：返回 429 / 跳转 `google.com/sorry`（unusual traffic 风控页）
- **百度 / 搜狗**：返回"安全验证"或验证码页（反爬）
- **无法登录账号**：Google 登录被拒

### 1.2 根因链

| 层 | 问题 | 说明 |
|----|------|------|
| 浏览器指纹 | Qoder 启动的是**独立 Chrome 实例**（puppeteer + 独立 profile） | 全新 profile 无历史/无 cookie/`--enable-automation` 标记 → 被 Google 判定为自动化 → 风控 |
| 用户真实浏览器 | 用户日常浏览器（如百分浏览器 CentBrowser）一切正常 | 有完整指纹/登录态/历史 |
| 结论 | 需要让 Qoder 的浏览器工具**控制用户自己的浏览器**（共享登录态） | 即 Qoder 的 **connector 模式（Connect My Chrome）** |

### 1.3 目标

让 Qoder 的 `browser-use` 走 **connector 模式**，通过官方"Qoder 浏览器连接器"扩展控制用户真实浏览器：
- 共享登录态（无需重复登录）
- Google/百度/搜狗全正常（真实浏览器指纹）
- Qoder 重启后自动恢复（持久化）

---

## 2. 架构全景：Qoder connector 的完整链路

```
[Qoder 主进程 main.js]
  BrowserConnectorService
    ├─ Relay（HTTP+WS，随机端口，/app/info 返回 JSON）
    ├─ Native Host 注册（manifest + 注册表 com.aicoding.browser_connector）
    └─ relay record 写入 ~/.aicoding/browser-connector/clients/*.json（含端口+token）
          │
          ▼
[浏览器扩展 "Qoder 浏览器连接器"（Chrome 商店 ID: gblapfbnbicdckfhkllcnfleiemhmgeb）]
  watch 3 个 native host → connectNative(com.aicoding.browser_connector)
    → host 读 relay record → 返回 {relayClientsChanged, port, relayToken}
    → 扩展连 ws://127.0.0.1:<port>/extension/v2（origin 校验 = 扩展 ID 白名单）
    → 连接建立（relay 出现 Established 连接）
          │
          ▼
[Qoder extension host（aicoding-agent/extension.js）]
  BrowserMcpProvider.isAvailable() = getStatus().clients.some(connected)
  → true → mode=connector → browser-use 通过扩展控制用户浏览器
```

### 2.1 关键组件

| 组件 | 位置 | 作用 |
|------|------|------|
| `BrowserConnectorService` | `main.js`（Electron 主进程） | 启动 relay、注册 native host、维护客户端连接 |
| `_p` flag | `main.js` 模块级变量 | **硬禁用开关**（恒为 false，本版本未开放） |
| `aicoding-host.cjs` | `resources/app/resources/native-messaging-host/` | host 协议逻辑（读 relay record 响应扩展） |
| host wrapper | `~/.aicoding/browser-connector/bin/.../xxx.cmd` | 用 Qoder.exe 以 Node 模式跑 cjs |
| **launcher exe**（本项目） | `~/.aicoding/browser-connector/bin/.../xxx-launcher.exe` | **C# 独立实现 host 协议**（解决 .cmd 无法被 Chrome 启动） |
| 扩展 background.js | 扩展目录 | watch host、连 relay、托管标签页 |
| `BrowserMcpProvider` | `extension.js` | 决定 browser-use 用 native/external/connector 模式 |

---

## 3. 五大修复点（每个 patch 的来龙去脉）

### 3.1 Patch A：解除 `_p` 硬禁用（main.js）

**现象**：connector 功能被硬禁用，relay 永不启动。

**根因**：`BrowserConnectorService.activate()/connect()` 开头有 `if(!_p){await this.disconnect();return}`。`_p` 在模块级初始化为 `false`，**整个 bundle 中没有任何代码将其置 true**（已全局搜索确认）——即该版本功能被硬编码禁用。

**修复**：把两处 `if(!_p){...}` 改为 `if(!1){...}`（短路，永远执行后续逻辑）。

**精确目标文本**（各出现 1 次，共 2 处）：
```
if(!_p){await this.disconnect();return}
```

### 3.2 Patch B：注入自动 connect（main.js）

**现象**：解除禁用后，relay 仍不启动——因为 `connect()` 需要 UI 触发，而该版本 UI 无"连接"按钮。

**修复**：在 `initializeBrowserConnectorService` 中注入 `setTimeout(()=>{this.browserConnectorService.connect().catch(()=>{})},2e3)`——服务初始化 2 秒后自动启动 relay + 注册 host。

**精确目标文本**：
```
initializeBrowserConnectorService(e){if(!this.browserConnectorService)try{const i=e||this.instantiationService;this.browserConnectorService=i.createInstance(Gl)}catch(i){console.warn("[MainProcessServices] Failed to initialize BrowserConnectorService:",i)}}
```

### 3.3 Patch C：manifest path → launcher exe（main.js）

**现象**：扩展 connectNative 报 `Error when communicating with the native messaging host`。

**根因**：Qoder 生成的 host manifest 的 `path` 指向 `.cmd` 批处理。**Chromium 的 native messaging 用 `CreateProcess` 直接启动 path，无法执行 `.cmd`**（需 cmd.exe 包装）→ 启动失败。（`cmd /c` 手动测试正常，但 Chrome 不做这个包装。）

**修复**：①用 C# 编写独立 exe（`host_launcher.cs`）内嵌 `aicoding-host.cjs` 的全部协议逻辑（读 `~/.aicoding/browser-connector/clients/*.json`，校验 30 秒过期/pid 存活，响应 `relayClientsChanged`）；②把 manifest 的 `path:i` 替换为 launcher exe 的绝对路径。

**精确目标文本**：
```
const s={name:Wn,description:"AICoding Browser Connector",path:i,type:"stdio",allowed_origins:[v1,...w1].map(c=>`chrome-extension://${c}/`)},o=JSON.stringify(s,null,2)
```

**launcher exe 路径**：`~/.aicoding/browser-connector/bin/v2/win32-x64/<hash>/aicoding-browser-connector-host-launcher.exe`，其中 `<hash>` = `sha256(QODER_DIR\0commit\0arch)` 前 16 位 hex（与 Qoder 的 `getNativeHostWrapperPath()` 算法一致，脚本自动计算）。

### 3.4 Patch D：Quest 强制 connector（extension.js，v3 终版）

**现象**：`settings.json` 的 `configIntegrationsQuestBrowserType` 在 Qoder 重启后被覆盖回 `external` → Quest 模式不走 connector。

**修复（v3 终版）**：把强制逻辑**折进 const 初始化表达式**：
```
r=e.get(t)??"native"
→
r=t===h.SettingKey.QuestBrowserType?"connector":(e.get(t)??"native")
```

**⚠️ 两个致命错误版本（勿重蹈）**：
- **v1（语法崩）**：`r=e.get(t)??"native",t===h.SettingKey.QuestBrowserType&&(r="connector")` ——把表达式塞进 `const` 声明列表，**整个文件解析失败 → Qoder 白屏**。
- **v2（运行时崩）**：`r=e.get(t)??"native";if(t===...){r="connector"}` ——`r` 是 `const`，后置赋值**运行时抛 `Assignment to constant variable`** → MCP Server 启动失败 → 界面显示"会话历史恢复失败"。`node --check` 只查语法，查不出这个。

**教训**：patch 压缩 JS 时，注入必须是**独立语句**且**不修改已有声明结构**；`const` 变量只能在初始化式里决定值。

### 3.5 Patch E：扩展增强（background.js）

**① 延长 watch 重试序列**：原 `[1s,2s,5s,30s]`（4 次后放弃）→ 20 档（覆盖约 6 小时），实现"自主搜索连接"——host/relay 就绪后扩展自动连上，无需手动刷新。

**精确目标文本**：
```
Yr=1500,Jr=Object.freeze([1e3,2e3,5e3,3e4])
```

**② 日志 hook**：尾部注入独立 IIFE，包装 `chrome.runtime.connectNative`，记录 host 连接/消息/断开日志到 service worker 控制台（前缀 `[QoderConnector]`）与 `chrome.storage.local` 的 `qcLog`。

---

## 4. 扩展安装要求（关键前提）

1. **必须开发者模式（unpacked）加载**：crx 安装的扩展受 `_metadata/verified_contents.json` 完整性校验，**修改 background.js 会被 Chrome 自动还原**。unpacked 加载无校验。
2. **manifest 必须带官方 `key` 字段**：unpacked 扩展的 ID 由 key 计算。带官方 key → ID = `gblapfbnbicdckfhkllcnfleiemhmgeb`（在 Qoder 的 origin 白名单内，relay 才接受连接）。
   - 获取官方 key：从 crx 安装目录的 `manifest.json`（Chrome 安装时写入）或 crx 签名头解析。
3. **native messaging 注册表**：Chromium 系按浏览器品牌读注册表。Qoder 只写 `HKCU\Software\Google\Chrome\...`；**百分浏览器读 `HKCU\Software\CentBrowser\...`**，Chrome 读 `Google\Chrome`，其他 Chromium 读 `Chromium`——需补齐（`register_host.py` 自动完成）。

---

## 5. 脚本用法速查

> 所有脚本位于 `scripts/`，共享 `common.py`（路径检测，环境变量可覆盖）。

### 5.1 一键安装（推荐）

```powershell
# 0. 环境变量（可选，默认自动检测；按需修改）
$env:QODER_HOME = "C:\Program Files\Qoder"      # Qoder 安装目录
$env:BROWSER_BRAND = "CentBrowser"              # 你的浏览器品牌（Chrome 改 Google\Chrome）

# 1. 完全退出 Qoder（托盘退出）

# 2. 编译 launcher exe
python scripts\build_launcher.py

# 3. patch main.js（三处：_p 解除 + 自动 connect + manifest path）
python scripts\patch_main.py

# 4. patch extension.js（v3，Quest 强制 connector，自动 node --check）
python scripts\patch_extension.py

# 5. 准备 unpacked 扩展目录（复制 crx 安装目录 + 确保官方 key + patch background.js）
#    需要先安装 crx 版扩展到目标浏览器（获取 manifest key 的来源），然后：
python scripts\patch_ext.py "<unpacked 扩展目录>"

# 6. 注册 native host 到多品牌注册表
python scripts\register_host.py

# 7. 重新启动 Qoder → 浏览器开发者模式加载 unpacked 扩展
```

### 5.2 验证

```powershell
python scripts\verify_connector.py
# ✅ 全绿 = connector 就绪；红色项参考第 6 节排查
```

### 5.3 回滚

```powershell
python scripts\rollback.py --list          # 查看所有备份
python scripts\rollback.py --all           # 恢复全部（选最早备份）
python scripts\rollback.py --main <备份>    # 只回滚 main.js
python scripts\rollback.py --extension <备份>
# 回滚后重启 Qoder
```

---

## 6. 排查指南（症状 → 根因 → 解决）

| 症状 | 根因 | 解决 |
|------|------|------|
| 扩展报 `Specified native messaging host not found` | 注册表缺该品牌的 host 键 | `register_host.py`；手动：`reg add HKCU\Software\CentBrowser\NativeMessagingHosts\com.aicoding.browser_connector /ve /d <manifest路径> /f` |
| 扩展报 `Error when communicating with the native messaging host` | manifest path 是 `.cmd`，CreateProcess 无法启动 | 用 launcher exe（Patch C）；验证 `manifest.json` 的 path 含 `host-launcher.exe` |
| relay 无 Established 连接 | 扩展 service worker 未唤醒 / 重试窗口未到 | 点扩展图标（唤醒 SW）；或等待自主重试（≤6 小时序列）；或重启浏览器 |
| 日志 `Browser mode: external` | settings 被覆盖 + 无强制补丁 | Patch D（v3）强制 connector |
| Qoder 白屏 | patch 语法错误（v1 型：塞 const 列表） | `rollback.py --extension` 恢复 + `node --check` 先行验证 |
| 会话历史恢复失败 + 日志 `Assignment to constant variable` | patch 语义错误（v2 型：const 后置赋值） | `rollback.py --extension` 恢复 + 用 v3 写法（折进初始化式） |
| Google 仍风控 | browser-use 仍走 external（独立 Chrome） | 确认 `Browser mode: connector` 日志；新建对话（模式在会话内缓存） |
| 扩展日志为空（storage 无 qcLog） | MV3 service worker 惰性，未触发 | 点扩展图标打开 popup 触发 SW |
| Qoder 重启后 manifest path 回到 `.cmd` | Qoder 重写 manifest（installNativeHost） | Patch C 已持久化（生成时即指向 exe）；重装后重跑 `patch_main.py` |
| 扩展被还原（background.js 回原版） | crx 完整性校验 | 必须 unpacked 加载 + 官方 key |

---

## 7. 环境变量与可移植性

| 变量 | 默认 | 说明 |
|------|------|------|
| `QODER_HOME` | `C:\Program Files\Qoder` | Qoder 安装目录 |
| `BROWSER_BRAND` | `CentBrowser` | 浏览器品牌（Chrome 用 `Google\Chrome`） |
| `BROWSER_USER_DATA` | `%LOCALAPPDATA%\CentBrowser\User Data` | 浏览器用户数据目录 |
| `UNPACKED_EXT_DIR` | `<浏览器目录>\QoderConnectorV2` | unpacked 扩展存放位置 |
| `CSC_PATH` | 自动检测 | .NET Framework csc.exe 路径 |

**版本适配**：patch 目标文本依赖 Qoder 1.24.x 的压缩产物。若升级后文本不匹配，脚本会报"目标未找到"并中止（安全失败），需按新版本重新定位。

---

## 8. 安全与合规说明

- 本项目仅修改**本机** Qoder 安装目录文件（可回滚），不涉及任何网络操作。
- launcher exe 为本地进程，仅读取 `~/.aicoding/browser-connector/clients/*.json`（relay 元数据），不访问网络。
- 使用 connector 模式意味着 AI 能操作你的真实浏览器——请确认信任 Qoder 会话内容后再启用。
- 所有修改均有 `.bak_*` 备份，`rollback.py --all` 一键还原。
