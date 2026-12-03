# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules

hiddenimports = ['engineio.async_drivers.threading']
hiddenimports += collect_submodules('simple_websocket')
hiddenimports += collect_submodules('wsproto')


a = Analysis(
    ['app.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('templates', 'templates'), ('static', 'static'),
        ('apps/game/landgrab/templates', 'apps/game/landgrab/templates'),
        ('apps/game/landgrab/static', 'apps/game/landgrab/static'),
        ('apps/game/landgrab/data/world.txt', 'apps/game/landgrab/data'),
        ('apps/game/landgrab/data/korea.txt', 'apps/game/landgrab/data'),
        ('apps/game/landgrab/data/countries.json', 'apps/game/landgrab/data'),
        ('apps/game/landgrab/data/country_maps', 'apps/game/landgrab/data/country_maps'),
    ],
    hiddenimports=hiddenimports,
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
    [],
    exclude_binaries=True,
    name='server',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='server',
)
