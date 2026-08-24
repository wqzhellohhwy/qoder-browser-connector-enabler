# -*- coding: utf-8 -*-
"""
rollback.py - 回滚全部/指定 patch
  从 .bak_* 备份恢复原始文件（二进制复制）。
用法:
  python rollback.py --list                 # 列出所有可用备份
  python rollback.py --main <备份路径>       # 恢复 main.js
  python rollback.py --extension <备份路径>  # 恢复 extension.js
  python rollback.py --ext <备份路径>        # 恢复扩展 background.js
  python rollback.py --all                  # 恢复全部（自动选最早的备份）
"""
import glob
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common

TARGETS = {
    'main': (common.MAIN_JS, 'main.js'),
    'extension': (common.EXTENSION_JS, 'extension.js'),
}


def list_backups():
    print('=== 可用备份 ===')
    for key, (target, name) in TARGETS.items():
        baks = sorted(glob.glob(target + '.bak_*'))
        if baks:
            for b in baks:
                print('  [%s] %s' % (key, b))
        else:
            print('  [%s] (无备份)' % key)


def restore(target, bak, label):
    if not os.path.exists(bak):
        raise SystemExit('备份不存在: %s' % bak)
    shutil.copy2(bak, target)
    print('✅ %s 已从 %s 恢复' % (label, bak))


def main():
    args = sys.argv[1:]
    if '--list' in args or not args:
        list_backups()
        return

    if '--all' in args:
        for key, (target, name) in TARGETS.items():
            baks = sorted(glob.glob(target + '.bak_*'))
            if baks:
                restore(target, baks[0], name)
            else:
                print('⚠ %s 无备份，跳过' % name)
        return

    for key in ('main', 'extension'):
        if '--' + key in args:
            idx = args.index('--' + key)
            if idx + 1 >= len(args):
                raise SystemExit('缺少备份路径: python rollback.py --%s <备份>' % key)
            target, name = TARGETS[key]
            restore(target, args[idx + 1], name)
            return

    raise SystemExit('未知参数。用法见文件头。')


if __name__ == '__main__':
    main()
