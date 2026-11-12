#!/usr/bin/env bash
# Decrypt an owner-encrypted CI seed; read IV/hash from that same artifact.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
artifact=$(realpath "$1")
output=$(realpath -m "$2")
test ! -e "$output" || { echo "Refuse to overwrite $output" >&2; exit 1; }
export TMPDIR="$root/artifacts/.tmp"
mkdir -p "$TMPDIR"
scratch=$(mktemp -d "$TMPDIR/x910-seed-decrypt.XXXXXX")
trap 'rm -f "$scratch/key" "$scratch/seed.dbr"; rmdir "$scratch"' EXIT
iv=$(python3 - "$artifact/x910-data-seed.json" <<'PY'
import json,re,sys
r=json.load(open(sys.argv[1]))
if not re.fullmatch('[0-9a-f]{32}',r['iv']): raise SystemExit('Invalid IV')
if not re.fullmatch('[0-9a-f]{64}',r['final_sha256']): raise SystemExit('Invalid expected hash')
print(r['iv'])
PY
)
umask 077
openssl pkeyutl -decrypt -inkey "$root/artifacts/ipados-root/owner-keys/owner.pem" \
  -pkeyopt rsa_padding_mode:oaep -pkeyopt rsa_oaep_md:sha256 \
  -in "$artifact/x910-data.key.enc" -out "$scratch/key"
test "$(wc -c < "$scratch/key")" -eq 32
openssl enc -d -aes-256-ctr -K "$(xxd -p -c 64 "$scratch/key")" -iv "$iv" \
  -in "$artifact/x910-data.dbr.enc" -out "$scratch/seed.dbr"
python3 - "$artifact/x910-data-seed.json" "$scratch/seed.dbr" <<'PY'
import hashlib,json,struct,sys
from pathlib import Path
r=json.load(open(sys.argv[1])); blob=Path(sys.argv[2]).read_bytes()
if hashlib.sha256(blob).hexdigest()!=r['final_sha256']: raise SystemExit('Seed SHA-256 mismatch')
if len(blob)!=r['final_bytes']: raise SystemExit('Seed byte count mismatch')
magic,version,page,logical,count=struct.unpack_from('<8sIIQQ',blob)
if (magic,version,page,logical)!=(b'DBRDISK1',1,4096,r['logical_bytes']): raise SystemExit('Seed header mismatch')
print('Verified seed:',r['volume_uuid'],logical,'logical bytes, SHA-256',r['final_sha256'])
PY
mv -n "$scratch/seed.dbr" "$output"
