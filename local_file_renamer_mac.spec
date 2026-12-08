# -*- mode: python ; coding: utf-8 -*-
import sys
from pathlib import Path

ROOT = Path(SPECPATH)
sys.path.insert(0, str(ROOT))
from release_metadata import APP_NAME, MAC_BUNDLE_ID, VERSION

bundle_name = f"{APP_NAME} V{VERSION.replace('.', '_')}"
a = Analysis(
    [str(ROOT / 'local_file_renamer_app.py')], pathex=[str(ROOT)],
    binaries=[], datas=[(str(ROOT / 'VERSION'), '.'),
                       (str(ROOT / 'assets/local_file_renamer_icon.png'), 'assets'),
                       (str(ROOT / 'assets/neb-default-profile.json'), 'assets')],
    hiddenimports=['tkinter'], hookspath=[], hooksconfig={}, runtime_hooks=[],
    excludes=[], noarchive=False, optimize=0,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=bundle_name,
          debug=False, bootloader_ignore_signals=False, strip=False, upx=True,
          console=False, disable_windowed_traceback=False, argv_emulation=False,
          target_arch='arm64', codesign_identity=None, entitlements_file=None,
          icon=[str(ROOT / 'assets/local_file_renamer.icns')])
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=True, upx_exclude=[], name=bundle_name)
app = BUNDLE(coll, name=f'{bundle_name}.app', icon=str(ROOT / 'assets/local_file_renamer.icns'),
             bundle_identifier=MAC_BUNDLE_ID, version=VERSION,
             info_plist={'CFBundleVersion': VERSION, 'CFBundleDisplayName': APP_NAME})
