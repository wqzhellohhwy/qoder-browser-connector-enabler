# -*- coding: utf-8 -*-
"""
qoder-browser-connector-enabler - 公共路径与配置模块
所有路径均可通过环境变量覆盖，未设置时自动检测默认值。
可移植设计：不硬编码任何本机专属路径。
"""
import os
import hashlib
import json
import sys

# ---------------------------------------------------------------------------
# 可配置项（环境变量优先，未设置用默认值）
# ---------------------------------------------------------------------------
QODER_DIR = os.environ.get('QODER_HOME', r'C:\Program Files\Qoder')
# 浏览器 User Data 目录（百分浏览器/CentBrowser 默认；Chrome 用户可改为 Google\Chrome）
BROWSER_USER_DATA = os.environ.get(
    'BROWSER_USER_DATA',
    os.path.join(os.environ.get('LOCALAPPDATA', r'C:\Users\<USER>\AppData\Local'),
                 'CentBrowser', 'User Data')
)
# 浏览器扩展目录名（默认 CentBrowser，Chrome 用户改为 Google\Chrome）
BROWSER_BRAND = os.environ.get('BROWSER_BRAND', 'CentBrowser')
# 扩展安装目录（unpacked 扩展存放位置）
UNPACKED_EXT_DIR = os.environ.get(
    'UNPACKED_EXT_DIR',
    os.path.join(os.path.dirname(BROWSER_USER_DATA), 'QoderConnectorV2')
)
# Qoder 浏览器连接器官方扩展 ID
EXT_ID = 'gblapfbnbicdckfhkllcnfleiemhmgeb'
# Native messaging host 名称
HOST_NAME = 'com.aicoding.browser_connector'

# ---------------------------------------------------------------------------
# 派生路径
# ---------------------------------------------------------------------------
MAIN_JS = os.path.join(QODER_DIR, 'resources', 'app', 'out', 'main.js')
EXTENSION_JS = os.path.join(
    QODER_DIR, 'resources', 'app', 'extensions', 'aicoding-agent', 'dist', 'extension.js')
HOST_CJS = os.path.join(
    QODER_DIR, 'resources', 'app', 'resources', 'native-messaging-host', 'aicoding-host.cjs')
AICODING_DIR = os.path.join(os.path.expanduser('~'), '.aicoding', 'browser-connector')
CLIENTS_DIR = os.path.join(AICODING_DIR, 'clients')
MANIFEST_PATH = os.path.join(AICODING_DIR, HOST_NAME + '.json')


def launcher_hash_dir():
    """计算 launcher 所在的 hash 子目录（与 Qoder 的 getNativeHostWrapperPath 算法一致）"""
    try:
        pkg = json.load(open(os.path.join(QODER_DIR, 'resources', 'app', 'package.json'), encoding='utf-8'))
        commit = pkg.get('commit', 'dev') or 'dev'
    except Exception:
        commit = 'dev'
    arch = 'x64' if sys.maxsize > 2 ** 32 else 'ia32'
    raw = '%s\0%s\0%s' % (QODER_DIR, commit, arch)
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()[:16]


def launcher_exe_path():
    """返回 host launcher exe 的完整路径（先 src 编译产物，再已安装位置）"""
    return os.path.join(
        AICODING_DIR, 'bin', 'v2', 'win32-x64', launcher_hash_dir(),
        'aicoding-browser-connector-host-launcher.exe')


def registry_paths():
    """native messaging host 需要注册的注册表键（多个浏览器品牌）"""
    return [
        (r'HKCU:\Software\Google\Chrome\NativeMessagingHosts', 'Google\\Chrome'),
        (r'HKCU:\Software\CentBrowser\NativeMessagingHosts', 'CentBrowser'),
        (r'HKCU:\Software\Chromium\NativeMessagingHosts', 'Chromium'),
    ]


def ensure_backup(path):
    """二进制复制备份，返回备份路径"""
    import shutil
    import time
    if not os.path.exists(path):
        return None
    bak = '%s.bak_%s' % (path, time.strftime('%Y%m%d_%H%M%S'))
    shutil.copy2(path, bak)
    return bak


def read_utf8(path):
    """strict 模式读取（编码损坏立即报错，禁止静默 replace）"""
    with open(path, 'rb') as fh:
        return fh.read().decode('utf-8')


def write_utf8(path, text):
    """二进制安全写回（保持原换行）"""
    with open(path, 'wb') as fh:
        fh.write(text.encode('utf-8'))
