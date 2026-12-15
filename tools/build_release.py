"""Build the release zip: launcher + standalone backend (no Python needed on the player's PC).

  pip install -r requirements-build.txt
  python tools/build_release.py            -> dist/PWND-Offline-Revival-<version>.zip and .sha256
"""
import glob
import hashlib
import os
import shutil
import subprocess
import sys
import sysconfig
import zipfile
from importlib import metadata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'backend'))
from version import VERSION

BUILD, DIST = os.path.join(ROOT, 'build'), os.path.join(ROOT, 'dist')
NAME = 'PWND-Offline-Revival'
OUT = os.path.join(DIST, NAME)

for d in (BUILD, DIST):
    shutil.rmtree(d, ignore_errors=True)
os.makedirs(OUT)

subprocess.run(['cmd', '/c', os.path.join(ROOT, 'launcher', 'build.bat')], check=True)
subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onedir', '--console',
                '--name', 'pwnd-backend', '--icon', os.path.join(ROOT, 'launcher', 'launcher.ico'),
                '--paths', os.path.join(ROOT, 'backend'),
                '--hidden-import', 'server', '--hidden-import', 'report', '--hidden-import', 'setup_game', '--hidden-import', 'catalogue',
                '--exclude-module', 'tkinter', '--exclude-module', 'numpy', '--exclude-module', 'unittest',
                '--distpath', OUT, '--workpath', BUILD, '--specpath', BUILD,
                os.path.join(ROOT, 'backend', 'pwnd_backend.py')], check=True)
shutil.copy(os.path.join(ROOT, 'PWND Launcher.exe'), OUT)
for f in ('README.md', 'LICENSE', 'NOTICE.md'):
    shutil.copy(os.path.join(ROOT, f), OUT)
shutil.copytree(os.path.join(ROOT, 'textures'), os.path.join(OUT, 'textures'))
shutil.copy(os.path.join(ROOT, 'docs', 'RETEXTURING.md'), os.path.join(OUT, 'textures'))
with open(os.path.join(OUT, 'textures', 'Show game textures.bat'), 'w', newline='\r\n') as f:
    f.write('@"%~dp0..\\pwnd-backend\\pwnd-backend.exe" textures || pause\n')

# licences of what the standalone backend contains
lic = os.path.join(OUT, 'licenses')
os.makedirs(lic)
for p in glob.glob(os.path.join(sysconfig.get_config_var('installed_base'), 'LICENSE*')):
    shutil.copy(p, os.path.join(lic, 'Python-LICENSE.txt'))
for pkg in ('pillow', 'pyinstaller'):
    for f in metadata.files(pkg) or []:
        if 'licen' in f.name.lower() or 'copying' in f.name.lower():
            shutil.copy(f.locate(), os.path.join(lic, f'{pkg}-{f.name}' + ('' if f.suffix else '.txt')))

path = os.path.join(DIST, f'{NAME}-{VERSION}.zip')
with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for folder, _, names in os.walk(OUT):
        for n in names:
            p = os.path.join(folder, n)
            z.write(p, os.path.relpath(p, DIST))
with open(path, 'rb') as f:
    digest = hashlib.sha256(f.read()).hexdigest()
with open(path + '.sha256', 'w') as f:
    f.write(f'{digest}  {os.path.basename(path)}\n')
print(f'{path}\n{os.path.getsize(path) / 1e6:.1f} MB, sha256 {digest}')
