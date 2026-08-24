# -*- coding: utf-8 -*-
"""
build_launcher.py - 编译 C# host launcher exe 到 Qoder 期望的 hash 子目录
  自动检测 csc.exe（.NET Framework 自带），无需安装任何依赖。
用法:
  python build_launcher.py [--csc <路径>] [--src <host_launcher.cs 路径>]
"""
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common


def find_csc():
    """定位 .NET Framework 的 C# 编译器"""
    candidates = [
        os.environ.get('CSC_PATH', ''),
        r'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe',
        r'C:\Windows\Microsoft.NET\Framework\v4.0.30319\csc.exe',
    ]
    for c in candidates:
        if c and os.path.exists(c):
            return c
    # 尝试命令路径
    p = shutil.which('csc')
    if p:
        return p
    raise SystemExit('未找到 csc.exe，请用 --csc 指定 .NET Framework 编译器路径')


def main():
    args = sys.argv[1:]
    # 默认取项目根目录下的 src/host_launcher.cs（与脚本位置相对，可移植）
    src = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        'src', 'host_launcher.cs')
    if '--src' in args:
        src = args[args.index('--src') + 1]
    csc = find_csc()

    out_dir = os.path.dirname(common.launcher_exe_path())
    os.makedirs(out_dir, exist_ok=True)
    out_exe = common.launcher_exe_path()

    print('csc:', csc)
    print('src:', src)
    print('out:', out_exe)
    r = subprocess.run([csc, '/nologo', '/out:' + out_exe, src], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit('编译失败:\n' + r.stdout + r.stderr)
    print('✅ 编译成功:', out_exe)
    print('提示: patch_main.py 的 Patch3 会把 manifest path 指向该 exe；'
          '若在 patch_main 之后编译，需重跑 patch_main.py 或手动改 manifest.')


if __name__ == '__main__':
    main()
