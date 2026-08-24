# -*- coding: utf-8 -*-
"""
verify_connector.py - 全链路验证 connector 是否就绪
  逐项检查：patch 标记 / relay / manifest / 注册表 / 扩展连接 / 日志模式
用法:
  python verify_connector.py [--quiet]
"""
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common

OK = '✅'
BAD = '❌'


def check(label, cond, detail=''):
    mark = OK if cond else BAD
    print('%s %s%s' % (mark, label, (' - ' + detail) if detail and not cond else ''))
    return cond


def main():
    quiet = '--quiet' in sys.argv
    results = []

    # 1. patch 标记（main.js）
    if os.path.exists(common.MAIN_JS):
        m = common.read_utf8(common.MAIN_JS)
        results.append(check('main.js Patch1(_p 解除)', m.count('if(!1){await this.disconnect();return}') == 2))
        results.append(check('main.js Patch2(自动 connect)',
                             'this.browserConnectorService.connect().catch(()=>{})' in m))
        results.append(check('main.js Patch3(manifest→launcher)', 'host-launcher.exe' in m))
    else:
        check('main.js 存在', False, '未找到 %s' % common.MAIN_JS)

    # 2. patch 标记（extension.js v3）
    if os.path.exists(common.EXTENSION_JS):
        e = common.read_utf8(common.EXTENSION_JS)
        results.append(check('extension.js v3(Quest 强制 connector)',
                             'r=t===h.SettingKey.QuestBrowserType?"connector":' in e))
    else:
        check('extension.js 存在', False, '未找到 %s' % common.EXTENSION_JS)

    # 3. relay record + 端口
    relay_found = False
    if os.path.isdir(common.CLIENTS_DIR):
        for f in os.listdir(common.CLIENTS_DIR):
            if f.endswith('.json'):
                try:
                    import json
                    c = json.load(open(os.path.join(common.CLIENTS_DIR, f), encoding='utf-8'))
                    port = c.get('port')
                    print('   relay record: port=%s pid=%s' % (port, c.get('pid')))
                    # 检查端口是否有 Established 连接（扩展已连）
                    r = subprocess.run(['powershell', '-NoProfile', '-Command',
                                        f'(Get-NetTCPConnection -LocalPort {port} -State Established -ErrorAction SilentlyContinue).Count'],
                                       capture_output=True, text=True)
                    cnt = r.stdout.strip()
                    connected = cnt not in ('', '0')
                    results.append(check('扩展已连 relay (端口 %s)' % port, connected,
                                         '无 Established 连接（等待扩展重试，或确认浏览器已打开）'))
                    relay_found = True
                except Exception as ex:
                    print('   record 读取失败:', ex)
    if not relay_found:
        results.append(check('relay record 存在', False,
                             '~/.aicoding/browser-connector/clients 为空——Qoder 可能未重启或 patch 未生效'))

    # 4. manifest path
    if os.path.exists(common.MANIFEST_PATH):
        import json
        try:
            mp = json.load(open(common.MANIFEST_PATH, encoding='utf-8')).get('path', '')
            results.append(check('manifest path → launcher exe', 'host-launcher.exe' in mp, mp))
        except Exception as ex:
            check('manifest 可读', False, str(ex))
    else:
        check('manifest 存在', False, common.MANIFEST_PATH)

    # 5. 注册表（CentBrowser/Chromium 键）
    reg_ok = True
    for reg_root, brand in common.registry_paths():
        key = reg_root + '\\' + common.HOST_NAME
        r = subprocess.run(['reg', 'query', key], capture_output=True, text=True)
        if r.returncode != 0:
            reg_ok = False
            print('   %s 注册表键缺失: %s' % (BAD, key))
    results.append(check('native host 注册表（多品牌）', reg_ok))

    # 6. 日志模式（最新日志）
    log_dir = os.path.expandvars(r'%APPDATA%\Qoder\logs')
    if os.path.isdir(log_dir):
        latest = sorted(os.listdir(log_dir))[-1]
        log_path = os.path.join(log_dir, latest, 'main.log')
        if os.path.exists(log_path):
            content = open(log_path, encoding='utf-8', errors='replace').read()
            relay_line = re.findall(r'Relay listening on 127\.0\.0\.1:(\d+)', content)
            if relay_line:
                print('   relay 监听端口:', relay_line[-1])
        # 找 exthost 日志中的模式
        for root, _, files in os.walk(os.path.join(log_dir, latest)):
            for f in files:
                if not f.endswith('.log'):
                    continue
                try:
                    c = open(os.path.join(root, f), encoding='utf-8', errors='replace').read()
                    if 'mode=connector' in c or 'Browser mode: connector' in c:
                        print('   ✅ 日志确认 connector 模式已激活')
                        results.append(True)
                        break
                except Exception:
                    pass

    passed = sum(1 for x in results if x)
    total = len(results)
    print('\n结果: %d/%d 通过' % (passed, total))
    if passed < total:
        print('未通过项请参考 docs/KNOWLEDGE_BASE.md 的排查章节。')
        sys.exit(1)
    print('✅ 全部就绪：browser-use 应已控制您的浏览器（connector 模式）。')


if __name__ == '__main__':
    main()
