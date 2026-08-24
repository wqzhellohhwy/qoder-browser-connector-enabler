# -*- coding: utf-8 -*-
"""
patch_ext.py - 对 unpacked 扩展的 background.js 应用两处增强
  1. 延长 watch 重试序列（原 [1s,2s,5s,30s] 4 次后放弃 → 20 档覆盖约 6 小时，
     实现"自主搜索连接"——host/relay 就绪后自动连上，无需手动刷新）
  2. 尾部注入日志 hook（监控 connectNative + host 消息，输出 [QoderConnector] 日志
     到 service worker 控制台与 chrome.storage.local 的 qcLog）
用法:
  python patch_ext.py <unpacked 扩展目录> [--dry-run]
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common

OLD_JR = 'Yr=1500,Jr=Object.freeze([1e3,2e3,5e3,3e4])'
NEW_JR = ('Yr=1500,Jr=Object.freeze([1e3,2e3,5e3,1e4,2e4,4e4,6e4,9e4,12e4,18e4,24e4,'
          '3e5,4.5e5,6e5,9e5,12e5,18e5,24e5,3e6,6e6])')

LOG_HOOK = r'''
;(()=>{const st=(k,v)=>{try{chrome.storage.local.set({[k]:v})}catch(e){}};let logs=[];const L=(m)=>{const s="["+new Date().toISOString()+"] "+m;logs.push(s);if(logs.length>200)logs=logs.slice(-200);try{console.log("[QoderConnector]",m);st("qcLog",logs.slice(-50))}catch(e){}};L("hook loaded v2");const _cn=chrome.runtime.connectNative.bind(chrome.runtime);chrome.runtime.connectNative=(h)=>{try{L("connectNative -> "+h);const p=_cn(h);if(!p){L("connectNative null port");return p}const em=p.onMessage&&p.onMessage.addListener?p.onMessage.addListener.bind(p.onMessage):null;em&&em((m)=>{try{L("host msg "+h+": "+JSON.stringify(m).slice(0,600))}catch(e){}});const ed=p.onDisconnect&&p.onDisconnect.addListener?p.onDisconnect.addListener.bind(p.onDisconnect):null;ed&&ed(()=>{const e=chrome.runtime.lastError;L("host disconnect "+h+(e?": "+e.message:""))});return p}catch(e){L("connectNative FAIL "+h+": "+(e&&e.message||e));throw e}};chrome.runtime.onMessage.addListener((m,s,r)=>{if(m==="getQC"||(m&&m.type==="getQC")){try{r({ok:true,log:logs.slice(-100)})}catch(e){}}});setInterval(()=>L("heartbeat alive"),120000);L("hook init done");})();
'''


def main():
    dry = '--dry-run' in sys.argv
    if len(sys.argv) < 2 or sys.argv[1].startswith('-'):
        raise SystemExit('用法: python patch_ext.py <unpacked 扩展目录> [--dry-run]')
    ext_dir = sys.argv[1]
    bg = os.path.join(ext_dir, 'background.js')
    if not os.path.exists(bg):
        raise SystemExit('未找到 background.js: %s' % bg)

    data = common.read_utf8(bg)
    changed = False

    if NEW_JR in data:
        print('重试序列已延长，跳过')
    elif OLD_JR in data:
        data = data.replace(OLD_JR, NEW_JR)
        changed = True
        print('重试序列已延长（20 档 / 约 6 小时）')
    else:
        print('警告: 未找到重试序列目标文本，可能扩展版本不同')

    if 'QoderConnector' in data:
        print('日志 hook 已存在，跳过')
    else:
        data = data.rstrip() + '\n' + LOG_HOOK
        changed = True
        print('日志 hook 已注入')

    if dry:
        print('[dry-run] 未写入')
        return

    if changed:
        bak = common.ensure_backup(bg)
        print('备份:', bak)
        common.write_utf8(bg, data)
        print('已写入 background.js（大小 %d）' % len(data))

        # 语法验证
        import subprocess
        r = subprocess.run(['node', '--check', bg], capture_output=True, text=True)
        print('node --check:', '✅ 通过' if r.returncode == 0 else '❌ 失败（请检查注入代码）')
    else:
        print('无需修改')


if __name__ == '__main__':
    main()
