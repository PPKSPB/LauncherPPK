# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['main_v18.py'],
    pathex=[],
    binaries=[],
    datas=[('assets/launcher.ico', 'assets'), ('assets/themes', 'assets/themes')],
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
    name='LauncherPPK',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # Сборка 17: UPX-упаковка отключена — устраняет блокировку
                # временных DLL антивирусом 360 Total Security и снижает
                # ложные эвристические срабатывания.
                # Примечание: PyInstaller 6.22.3 не имеет опции подавления
                # сообщения "Failed to remove temporary directory" в EXE();
                # опция hide_console неприменима при console=False.
                # Мусор _MEI* подчищается в main_v17._cleanup_stale_mei_dirs().
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['assets/launcher.ico'],
)
