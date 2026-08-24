# -*- coding: utf-8 -*-
"""
patch_extension.py - 对 aicoding-agent 扩展 extension.js 应用 v3 持久化补丁
  让 Quest 模式强制走 connector（即使 settings.json 被 Qoder 重启覆盖回 external）
  ★ 关键：把强制逻辑折进 const 初始化表达式（r=...?"connector":(...)）
    严禁：① 声明后对 const 赋值（运行时抛 Assignment to constant variable，
          导致 MCP Server 启动失败、会话历史恢复失败，node --check 查不出）
          ② 把表达式塞进 const 声明列表（整个文件解析失败，Qoder 白屏）
用法:
  python patch_extension.py [--dry-run]
  修改后必须通过 node --check 验证（脚本自动尝试）。
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common

# v3 终版：折进初始化表达式，不碰声明结构
OLD = 'r=e.get(t)??"native"'
NEW = 'r=t===h.SettingKey.QuestBrowserType?"connector":(e.get(t)??"native")'


def main():
    dry = '--dry-run' in sys.argv
    if not os.path.exists(common.EXTENSION_JS):
        raise SystemExit('未找到 extension.js: %s\n请设置 QODER_HOME 环境变量。' % common.EXTENSION_JS)

    data = common.read_utf8(common.EXTENSION_JS)
    n = data.count(OLD)
    already = data.count(NEW)

    if already > 0:
        print('v3 补丁已生效，跳过')
        return

    if n != 1:
        raise SystemExit('FATAL: 目标文本出现 %d 次（应唯一），中止！' % n)

    if dry:
        print('[dry-run] 将替换目标（1 处），未写入')
        return

    bak = common.ensure_backup(common.EXTENSION_JS)
    print('备份:', bak)
    common.write_utf8(common.EXTENSION_JS, data.replace(OLD, NEW))
    print('已写入 extension.js')

    # ---- 语法验证（必须通过）----
    print('正在 node --check 验证...')
    r = subprocess.run(['node', '--check', common.EXTENSION_JS],
                       capture_output=True, text=True)
    if r.returncode == 0:
        print('✅ node --check 通过')
    else:
        print('❌ node --check 失败，正在回滚...')
        common.write_utf8(common.EXTENSION_JS, data)
        print('已回滚到原始内容')
        raise SystemExit('语法验证失败，已自动回滚。')


if __name__ == '__main__':
    main()
