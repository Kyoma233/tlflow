# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['C:/Users/Administrator/Documents/deepseek-harness/default-workspace/tlflow-repo/launcher.py'],
    pathex=['C:/Users/Administrator/Documents/deepseek-harness/default-workspace/tlflow-repo/src'],
    binaries=[],
    datas=[],
    hiddenimports=['tlflow', 'tlflow.cli', 'tlflow.onboard', 'tlflow.grade', 'tlflow.grade_web', 'tlflow.filter_web', 'tlflow.profiles', 'tlflow.music', 'tlflow.app'],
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
    name='tlflow_dbg',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir='D:/_tlflow_tmp',
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
