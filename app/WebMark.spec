# -*- mode: python ; coding: utf-8 -*-
# 打包：cd app && pyinstaller --noconfirm --clean WebMark.spec

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    # 图标等资源要一起塞进 exe（onefile 会在启动时解到临时目录）
    datas=[('assets', 'assets')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='WebMark',
    icon='assets/webmark.ico',
    version='assets/version_info.txt',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
