# Qoder Browser Connector Enabler

> 让 Qoder 的 AI 浏览器工具（browser-use）接管你的**真实浏览器**——共享登录态、告别 Google 风控与验证码。

![platform](https://img.shields.io/badge/platform-Windows%2010%2F11-blue) ![tech](https://img.shields.io/badge/tech-Python%2FC%23%2FJS-yellow) ![license](https://img.shields.io/badge/license-MIT-green)

## 项目背景

Qoder（基于 VS Code 的 AI IDE）内置的浏览器自动化工具 `browser-use` 默认启动一个**独立的 Chrome 实例**（全新 profile + 自动化标记）。这导致：

- **Google 搜索**触发风控（`sorry` 页 / HTTP 429）——全新指纹被判定为自动化
- **百度 / 搜狗**返回安全验证/验证码——反爬拦截
- **无法登录账号**——独立 profile 无任何登录态

而你的日常浏览器一切正常。**本项目通过启用 Qoder 官方预留的 connector 模式（Connect My Chrome），让 AI 直接操作你的真实浏览器**：共享登录态、完整指纹、零风控。

> ⚠️ 原理说明：Qoder 的 connector 后端在 1.24.x 中被 `_p` 硬禁用标志关闭，且原生 host 使用 `.cmd` 批处理（Chromium 无法直接启动）。本项目通过 4 处精准补丁 + 1 个 C# 微服务，完整打通这条官方预留链路。**不注入任何恶意代码，全部可回滚。**

## 核心功能

| 功能 | 说明 |
|------|------|
| 🖥️ **真实浏览器接管** | AI 操作你的百分浏览器/Chrome，非独立实例 |
| 🔑 **共享登录态** | 已登录的网站（Google/GitHub 等）直接可用，无需重复登录 |
| 🚫 **零风控** | 真实指纹 + 历史记录，Google/百度/搜狗全部正常 |
| 🔄 **自主重连** | 扩展持续自动搜索 host（6 小时重试序列），Qoder 重启后自动恢复 |
| 📝 **诊断日志** | 扩展内置日志 hook（`[QoderConnector]` 前缀），连接问题一眼定位 |
| ♻️ **一键回滚** | 所有补丁自动备份，`rollback.py --all` 恢复原状 |

## 技术栈

- **Python 3** — 补丁/验证/回滚脚本（标准库，零依赖）
- **C#（.NET Framework）** — native messaging host 微服务（Windows 自带 csc.exe 编译）
- **JavaScript** — Qoder 压缩 bundle 精准字符串补丁（webpack 单行文件）
- **Chromium 扩展（MV3）** — 官方"Qoder 浏览器连接器"的增强版加载

## 架构

```
Qoder 主进程 (main.js)
  BrowserConnectorService ──► Relay (HTTP+WS, 随机端口)
        │                        │
        │ 生成 manifest/注册表     │ relay record (~/.aicoding/...)
        ▼                        ▼
  C# host-launcher.exe ◄── 扩展 watch ──► ws 连接 ──► AI 控制你的浏览器
```

## 快速开始

### 前置条件

- Windows 10/11，已安装 **Qoder 1.24.x**（其他版本需核对补丁目标文本）
- **Python 3**（任何版本，仅用标准库）
- 一个 Chromium 系浏览器（百分浏览器 / Chrome / Edge 均可）
- **Node.js**（用于补丁后的 `node --check` 语法验证，强烈建议）

### 一键安装（4 步）

```powershell
# 0.（可选）按需设置环境变量，不设置则自动检测
$env:QODER_HOME   = "C:\Program Files\Qoder"   # Qoder 安装目录
$env:BROWSER_BRAND = "CentBrowser"             # 你的浏览器（Chrome 改 "Google\Chrome"）

# 1. 完全退出 Qoder（重要！托盘图标也退出）

# 2. 编译 C# host + 打补丁（main.js 三处 / extension.js v3）
python scripts\build_launcher.py
python scripts\patch_main.py
python scripts\patch_extension.py          # 自动 node --check 验证

# 3. 注册 native host 到多品牌注册表
python scripts\register_host.py

# 4. 重新启动 Qoder
```

### 扩展安装（一次性手动步骤）

1. **安装一次官方 crx**：从 Chrome 应用商店安装 "Qoder 浏览器连接器"（获取 manifest 中的官方 `key`，或直接从已安装目录复制）
2. **创建 unpacked 副本**：把已安装的扩展目录复制到任意位置（如 `D:\ext\QoderConnector`）
3. **打增强补丁**：`python scripts\patch_ext.py "D:\ext\QoderConnector"`
4. **卸载 crx 版，加载 unpacked 版**：`chrome://extensions` → 开发者模式 → 加载已解压 → 选择该目录
   - 扩展 ID 必须显示为 `gblapfbnbicdckfhkllcnfleiemhmgeb`（manifest 带官方 key 时自动匹配）

> 为什么必须 unpacked？crx 安装的扩展受完整性校验，修改 background.js 会被浏览器自动还原。

### 验证

```powershell
python scripts\verify_connector.py
```

全绿后，在 Qoder 新建一个对话（connector 模式在会话启动时生效），浏览器工具即接管你的真实浏览器。

## 日常使用

- 像平时一样使用 `browser-use` 工具（打开网页、点击、填表、抓取）
- AI 操作的是**你正在使用的浏览器窗口**——不要在该窗口手动操作，避免与 AI 冲突
- 需要登录时：AI 导航到登录页，你手动完成一次，之后全程复用
- 扩展日志：`chrome://extensions` → 扩展详情 → "service worker" → Console（`[QoderConnector]` 前缀）

## 回滚

```powershell
python scripts\rollback.py --list    # 查看备份
python scripts\rollback.py --all     # 恢复全部
# 移除 unpacked 扩展、重启 Qoder 即完全还原
```

## 环境变量（可移植性）

| 变量 | 默认 | 说明 |
|------|------|------|
| `QODER_HOME` | `C:\Program Files\Qoder` | Qoder 安装目录 |
| `BROWSER_BRAND` | `CentBrowser` | 浏览器品牌，Chrome 用 `Google\Chrome` |
| `BROWSER_USER_DATA` | `%LOCALAPPDATA%\<BROWSER_BRAND>\User Data` | 浏览器数据目录 |
| `UNPACKED_EXT_DIR` | `<浏览器目录>\QoderConnectorV2` | unpacked 扩展位置 |
| `CSC_PATH` | 自动检测 | csc.exe 路径（一般无需设置） |

## 目录结构

```
qoder-browser-connector-enabler/
├── README.md               # 本文档
├── docs/
│   └── KNOWLEDGE_BASE.md   # 完整技术档案（机制/每个 patch 来龙去脉/排查指南）
├── scripts/
│   ├── common.py           # 公共路径检测（环境变量可覆盖）
│   ├── patch_main.py       # main.js 三处补丁（_p 解除/自动 connect/manifest path）
│   ├── patch_extension.py  # extension.js v3（Quest 强制 connector）
│   ├── patch_ext.py        # 扩展 background.js（自主重连 + 日志 hook）
│   ├── build_launcher.py   # 编译 C# host exe
│   ├── register_host.py    # 多品牌注册表注册
│   ├── verify_connector.py # 全链路验证
│   └── rollback.py         # 一键回滚
└── src/
    └── host_launcher.cs    # C# native messaging host 源码
```

## 常见问题

**Q: 补丁后 Qoder 打不开/白屏？**
A: 立即 `python scripts\rollback.py --all` 恢复，然后确认 `node --check` 通过后再重试。补丁脚本均做了目标唯一性断言，正常情况下不会出错。

**Q: 扩展一直显示"未发现客户端"？**
A: ①确认 `verify_connector.py` 全绿；②点击扩展图标唤醒 service worker；③确认浏览器已打开且有活动标签页。

**Q: Qoder 升级后补丁失效？**
A: 补丁目标文本是版本相关的；升级后脚本会安全失败（"目标未找到"）。重新运行安装步骤并核对新版本文本即可（见 KNOWLEDGE_BASE.md 第 7 节）。

## 免责声明

- 本项目仅做本机配置修改（可回滚），不破解、不绕过任何付费/授权机制
- 使用 connector 模式后 AI 可操作你的真实浏览器，请仅在信任的会话中使用
- 补丁随 Qoder 版本演进可能失效，请以 `verify_connector.py` 结果为准

## License

MIT
