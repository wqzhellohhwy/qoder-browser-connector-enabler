# -*- coding: utf-8 -*-
"""
register_host.py - 注册 native messaging host 到多个浏览器品牌的注册表键
  Chromium 系的 native messaging 按浏览器品牌读取注册表：
    Google\Chrome / CentBrowser / Chromium（HKCU\Software\<品牌>\NativeMessagingHosts）
  Qoder 默认只写 Google\Chrome；百分浏览器等读自己的键，需补齐。
用法:
  python register_host.py [--manifest <manifest 路径>] [--dry-run]
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common


def main():
    dry = '--dry-run' in sys.argv
    manifest = common.MANIFEST_PATH
    if '--manifest' in sys.argv:
        manifest = sys.argv[sys.argv.index('--manifest') + 1]

    if not os.path.exists(manifest):
        raise SystemExit('manifest 不存在: %s\n请先启动 Qoder（patch 后自动生成）或手动创建。' % manifest)

    for reg_root, brand in common.registry_paths():
        key = reg_root + '\\' + common.HOST_NAME
        if dry:
            print('[dry-run] 将注册 %s = %s' % (key, manifest))
            continue
        try:
            subprocess.run(['reg', 'add', key, '/ve', '/t', 'REG_SZ', '/d', manifest, '/f'],
                           check=True, capture_output=True)
            print('✅ 已注册:', key)
        except Exception as e:
            print('❌ 注册失败 %s: %s' % (key, e))


if __name__ == '__main__':
    main()
