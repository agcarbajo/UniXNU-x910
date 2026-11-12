"""Replace only the ESP menu (unixnu.toml) with config/x910-ufs-root.toml, after checking the installed menu is a known one."""
import hashlib, os, subprocess, sys
from pathlib import Path
import x910_remote_adb as remote
ROOT = Path(__file__).resolve().parents[1]
MOUNT = '/tmp/x910-ufs-cfg'
# X910_MENU selects another reviewed menu file (config/x910-ufs-root-metal.toml for the Metal-stage candidate).
config = Path(os.environ.get('X910_MENU', ROOT/'config/x910-ufs-root.toml'))
known = set(sys.argv[1:])           # sha256 of menus that may be replaced
digest = hashlib.sha256(config.read_bytes()).hexdigest()
subprocess.run(['adb', '-s', remote.SERIAL, 'push', str(config), '/tmp/x910-ufs-cfg.toml'], check=True, capture_output=True)
print(remote.shell(f'''set -eu
test -n "$(getprop ro.twrp.version)"
mkdir -p {MOUNT}
mount -t vfat /dev/block/sda36 {MOUNT}
trap 'umount {MOUNT}' EXIT
old=$(sha256sum {MOUNT}/EFI/UniXNU/unixnu.toml | cut -d' ' -f1)
case " {' '.join(known)} " in *" $old "*) ;; *) echo "unknown installed menu $old"; exit 1;; esac
test "$(sha256sum /tmp/x910-ufs-cfg.toml | cut -d' ' -f1)" = {digest}
cp /tmp/x910-ufs-cfg.toml {MOUNT}/EFI/UniXNU/unixnu.toml
test "$(sha256sum {MOUNT}/EFI/UniXNU/unixnu.toml | cut -d' ' -f1)" = {digest}
sync
echo "menu replaced $old -> {digest}"
'''))
