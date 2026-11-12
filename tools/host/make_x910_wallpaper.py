"""Overlay for the default iPadOS 17 wallpaper, as UniXNU's make-wallpaper-overlay.py builds it but without macOS's sips.

Usage: make_x910_wallpaper.py SOURCE_ANIMATION_DIR OUTPUT_DIR
SOURCE_ANIMATION_DIR is the .ca directory read from the IPSW's root volume. Needs heif-convert (libheif-examples) and Pillow.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

IMAGES = ('J120', 'J120-Dark')
EDGE = 2732

source, output = Path(sys.argv[1]), Path(sys.argv[2])
if not (source/'main.caml').is_file():
    sys.exit('No wallpaper animation at '+str(source))
if output.exists():
    sys.exit('Refuse to overwrite '+str(output))
output.mkdir(parents=True)
for name in ('index.xml', 'assetManifest.caml'):
    (output/name).write_bytes((source/name).read_bytes())
main_caml = (source/'main.caml').read_text()
with tempfile.TemporaryDirectory() as scratch:
    for image in IMAGES:
        main_caml = main_caml.replace(f'"/assets/{image}.HEIC"', f'"/{image}.png"').replace(f'"assets/{image}.HEIC"', f'"{image}.png"')
        raw = Path(scratch)/f'{image}.png'
        subprocess.run(['heif-convert', str(source/'assets'/f'{image}.HEIC'), str(raw)], check=True, stdout=subprocess.DEVNULL)
        picture = Image.open(raw).convert('RGB')
        picture.thumbnail((EDGE, EDGE))
        picture.save(output/f'{image}.png', optimize=True)
if '.HEIC"/>' in main_caml:
    sys.exit('main.caml still points at a HEIC image')
(output/'main.caml').write_text(main_caml)
for path in sorted(output.iterdir()):
    print(path.stat().st_size, path.name)
