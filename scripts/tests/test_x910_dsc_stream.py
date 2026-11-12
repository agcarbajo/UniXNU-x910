#!/usr/bin/env python3
import hashlib
from io import BytesIO
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_oslog_dsc_stream import (
    MAX_DSC_BYTES, dsc_candidates, stream_payload)
from x910_oslog_uuidtext_offline import verify_metadata


class DSCStreamTests(unittest.TestCase):
    def test_actual_dsc_size_and_filename_accepted(self):
        candidate = {"ok":True,"entries":[
            {"name":"A"*32,"bytes":189422024},
            {"name":"../escape","bytes":200},
            {"name":"B"*32,"bytes":MAX_DSC_BYTES+1}]}
        self.assertEqual(dsc_candidates(candidate),candidate["entries"][:1])

    def test_fixed_chunk_stream_sha_and_header(self):
        data=b"hcsd"+b"hello world!"*512
        dest=BytesIO()
        sha=stream_payload(BytesIO(data),dest,len(data),chunk_size=48)
        self.assertEqual(dest.getvalue(),data)
        self.assertEqual(sha,hashlib.sha256(data).hexdigest())

    def test_bad_header_or_short_read_rejected(self):
        with self.assertRaises(ValueError):
            stream_payload(BytesIO(b"wrong"),BytesIO(),5)
        with self.assertRaises(EOFError):
            stream_payload(BytesIO(b"hcsd"),BytesIO(),8)

    def test_atomic_mac_dsc_manifest_accepted(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            path=root/"uuidtext"/"dsc"/("A"*32)
            path.parent.mkdir(parents=True)
            data=b"hcsd"+b"\0"*400
            path.write_bytes(data)
            inventory={"schema":1,"copies":[{"folder":"dsc",
                     "file":"A"*32,"bytes":len(data),
                     "sha256":hashlib.sha256(data).hexdigest()}]}
            (root/"dsc-inventory.json").write_text(json.dumps(inventory))
            files,fingerprint=verify_metadata(root)
            self.assertEqual(len(files),1)
            self.assertEqual(files[0][0],"dsc")
            self.assertEqual(len(fingerprint),64)
            path.write_bytes(b"broken")
            self.assertEqual(len(verify_metadata(root)[0]),0)


if __name__=="__main__":
    unittest.main()
