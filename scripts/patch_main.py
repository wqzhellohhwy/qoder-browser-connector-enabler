# -*- coding: utf-8 -*-
"""
patch_main.py - 对 Qoder 主进程 main.js 应用三处 connector 启用 patch
  1. 解除 BrowserConnectorService 的 _p 硬禁用（2 处 if(!_p){return} → if(!1){return}）
  2. 注入自动 connect()（BrowserConnectorService 初始化 2 秒后自动启动 relay + 注册 host）
  3. manifest path 指向 C# launcher exe（解决 Chrome 无法 CreateProcess 启动 .cmd）
用法:
  python patch_main.py [--dry-run]
  --dry-run  只检查目标文本是否存在，不写入
幂等: 已 patch 过的文件再次运行会跳过（检测 patch 标记）。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common


def patch(data, old, new, label):
    n = data.count(old)
    if n == 0:
        return data, False, '%s: 目标不存在（可能已 patch 或版本不匹配）' % label
    if n > 1:
        raise SystemExit('FATAL: %s 目标出现 %d 次（应唯一），中止！' % (label, n))
    return data.replace(old, new), True, '%s: 已替换（1 处）' % label


def main():
    dry = '--dry-run' in sys.argv
    if not os.path.exists(common.MAIN_JS):
        raise SystemExit('未找到 main.js: %s\n请设置环境变量 QODER_HOME 指向 Qoder 安装目录。' % common.MAIN_JS)

    data = common.read_utf8(common.MAIN_JS)
    results = []
    changed = False

    # ---- Patch 1: _p 硬禁用解除（2 处）----
    old1 = 'if(!_p){await this.disconnect();return}'
    new1 = 'if(!1){await this.disconnect();return}'
    n1 = data.count(old1)
    if n1 == 2:
        data = data.replace(old1, new1)
        changed = True
        results.append('Patch1(_p 解除): 2 处已替换')
    elif n1 == 0 and data.count(new1) == 2:
        results.append('Patch1(_p 解除): 已生效，跳过')
    else:
        raise SystemExit('FATAL: Patch1 目标数量异常（%d 处），中止！' % n1)

    # ---- Patch 2: 自动 connect 注入 ----
    old2 = ('initializeBrowserConnectorService(e){if(!this.browserConnectorService)try{'
            'const i=e||this.instantiationService;this.browserConnectorService=i.createInstance(Gl)}'
            'catch(i){console.warn("[MainProcessServices] Failed to initialize BrowserConnectorService:",i)}}')
    new2 = ('initializeBrowserConnectorService(e){if(!this.browserConnectorService)try{'
            'const i=e||this.instantiationService;this.browserConnectorService=i.createInstance(Gl),'
            'setTimeout(()=>{this.browserConnectorService.connect().catch(()=>{})},2e3)}'
            'catch(i){console.warn("[MainProcessServices] Failed to initialize BrowserConnectorService:",i)}}')
    if old2 in data:
        data = data.replace(old2, new2)
        changed = True
        results.append('Patch2(自动 connect): 已注入')
    elif 'this.browserConnectorService.connect().catch(()=>{})' in data:
        results.append('Patch2(自动 connect): 已生效，跳过')
    else:
        raise SystemExit('FATAL: Patch2 目标未找到，可能 Qoder 版本不匹配，中止！')

    # ---- Patch 3: manifest path → launcher exe ----
    launcher = common.launcher_exe_path().replace('\\', '\\\\')
    old3 = 'const s={name:Wn,description:"AICoding Browser Connector",path:i,type:"stdio",allowed_origins:[v1,...w1].map(c=>`chrome-extension://${c}/`)},o=JSON.stringify(s,null,2)'
    new3 = 'const s={name:Wn,description:"AICoding Browser Connector",path:"' + launcher + '",type:"stdio",allowed_origins:[v1,...w1].map(c=>`chrome-extension://${c}/`)},o=JSON.stringify(s,null,2)'
    if old3 in data:
        data = data.replace(old3, new3)
        changed = True
        results.append('Patch3(manifest path): 已指向 launcher exe')
    elif 'host-launcher.exe' in data:
        results.append('Patch3(manifest path): 已生效，跳过')
    else:
        raise SystemExit('FATAL: Patch3 目标未找到，可能 Qoder 版本不匹配，中止！')

    for r in results:
        print(r)

    if dry:
        print('[dry-run] 未写入')
        return

    if changed:
        bak = common.ensure_backup(common.MAIN_JS)
        print('备份:', bak)
        common.write_utf8(common.MAIN_JS, data)
        print('已写入 main.js')
    else:
        print('无需修改')


if __name__ == '__main__':
    main()
