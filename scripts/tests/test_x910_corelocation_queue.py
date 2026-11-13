import copy,plistlib,struct,sys,unittest,zlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_prepare_corelocation_queue import feature_flags,append_flag,overlay_source
class QueueConfigTests(unittest.TestCase):
    def test_only_queue_policy_changes_and_format_preserved(self):
        original={'CLAutoCohort':{'DevelopmentPhase':'FeatureComplete'},'UnrelatedPrivacyPolicy':{'Enabled':True}}
        for fmt in (plistlib.FMT_XML,plistlib.FMT_BINARY):
            raw=plistlib.dumps(original,fmt=fmt);out=feature_flags(raw);actual=plistlib.loads(out)
            self.assertEqual(out.startswith(b'bplist00'),raw.startswith(b'bplist00'))
            self.assertIs(actual['CLAutoCohort'].pop('Enabled'),False)
            self.assertEqual(actual,original)
        with self.assertRaises(ValueError):feature_flags(plistlib.dumps({'CLAutoCohort':{'Enabled':True}}))
    def test_other_addon_records_preserved(self):
        name=b'original\0';data=zlib.compress(b'original bytes');body=struct.pack('<IIQQ',len(name),0o644,14,len(data))+name+bytes(-len(name)%8)+data+bytes(-len(data)%8)
        raw=b'NGPUADD2'+struct.pack('<IIQ',1,0,24+len(body))+body
        out=append_flag(raw,b'<plist/>');self.assertEqual(raw[24:],out[24:24+len(body)])
        self.assertEqual(struct.unpack_from('<I',out,8)[0],2)
        with self.assertRaises(ValueError):append_flag(out,b'<plist/>')
    def test_mount_requires_explicit_port_boot_option(self):
        source='void f() {\n\tnative_cryptex_os_view(p, scratch);\n}'
        out=overlay_source(source)
        self.assertEqual(out.count('native_cryptex_os_view(p, scratch);'),1)
        self.assertIn('if (x910_cl_independent == 1)',out)
        self.assertNotIn('MNT_RDWR',out)
        with self.assertRaises(ValueError):overlay_source('unknown')
