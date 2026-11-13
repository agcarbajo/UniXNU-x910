import copy,sys,unittest,struct,zlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_fairplay_readiness_candidate import change_cache,SERVICE,LABEL,replace_entries
class ReadinessTests(unittest.TestCase):
 def test_only_one_raw_service_policy_changes(self):
  original={'LaunchDaemons':{'fp':{'Label':LABEL,'Program':'/usr/sbin/fairplayd.A2','KeepAlive':True,'UserName':'mobile','MachServices':{SERVICE:True,'com.apple.fairplayd.xpc':True,'com.apple.unfreed':{'HostSpecialPort':17}}},'other':{'Label':'other','KeepAlive':True}},'Version':1}
  snapshot=copy.deepcopy(original);result=change_cache(original)
  self.assertEqual(original,snapshot)
  result['LaunchDaemons']['fp']['MachServices'][SERVICE]=True
  self.assertEqual(result,original)
 def test_missing_or_modified_original_job_rejected(self):
  for original in ({'LaunchDaemons':{}},{'LaunchDaemons':{'fp':{'Label':LABEL,'Program':'different','KeepAlive':True}}}):
   with self.assertRaises(ValueError):change_cache(original)
 def test_unrelated_compressed_entries_preserved(self):
  def record(name,body):
   n=name.encode()+b'\0';p=zlib.compress(body,9)
   return struct.pack('<IIQQ',len(n),0o644,len(body),len(p))+n+bytes(-len(n)%8)+p+bytes(-len(p)%8)
  a=record('original-binary',b'original');b=record('xpc/launchd.plist',b'old');body=a+b
  raw=b'NGPUADD2'+struct.pack('<IIQ',2,0,24+len(body))+body
  candidate=replace_entries(raw,{'xpc/launchd.plist':b'new'})
  self.assertEqual(raw[24:24+len(a)],candidate[24:24+len(a)])
if __name__=='__main__':unittest.main()
