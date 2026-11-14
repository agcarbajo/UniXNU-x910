from pathlib import Path
import struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_product_profile_candidate import candidate,parse_dt,validate_manifest

def node(name,props,children=()):
 props=[('name',name.encode()+b'\0'),*props];out=struct.pack('<II',len(props),len(children))
 for key,val in props:
  flag=0x80000000 if key=='product-id' else 0
  out+=struct.pack('<32sI',key.encode(),len(val)|flag)+val+bytes(-len(val)%4)
 return out+b''.join(children)

def fixtures(local=b'X910-LOCAL'):
 current=node('root',[('model',b'iPad17,3\0'),('serial-number',local+b'\0'),('mlb-serial-number',local+b'\0')],[node('product',[('model',b'samsung,x910\0')]),node('arm-io',[('reg',struct.pack('<QQ',0x12340000,0x1000))])])
 firmware=node('root',[('model',b'iPad17,3\0'),('serial-number',b'NEVER_COPY_A_DEVICE_SERIAL\0')],[node('product',[('product-id',bytes(range(20)))])])
 return current,firmware

class PublicProfileTests(unittest.TestCase):
 def test_only_one_nonunique_property_changes(self):
  before,firmware=fixtures();out=candidate(before,firmware);a=parse_dt(before);b=parse_dt(out)
  self.assertEqual(b['/product']['properties'].pop('product-id'),parse_dt(firmware)['/product']['properties']['product-id'])
  for path in a:self.assertEqual(a[path]['properties'],b[path]['properties'])
  self.assertNotIn(b'NEVER_COPY_A_DEVICE_SERIAL',out);self.assertEqual(len(out)-len(before),56)
  self.assertEqual(before,fixtures()[0])
 def test_nonlocal_identity_rejected(self):
  before,fw=fixtures(b'NOT_LOCAL')
  with self.assertRaises(ValueError):candidate(before,fw)
 def test_existing_property_not_overwritten(self):
  before,fw=fixtures();out=candidate(before,fw)
  with self.assertRaises(ValueError):candidate(out,fw)
 def test_bad_shape_and_wrong_model_rejected(self):
  before,fw=fixtures()
  for invalid in [fw[:-10],fw.replace(b'iPad17,3',b'iPad17,1')]:
   with self.assertRaises(ValueError):candidate(before,invalid)
 def test_public_manifest_is_pinned_to_build_and_model(self):
  m={'ProductBuildVersion':'24A446','SupportedProductTypes':['iPad17,3'],'BuildIdentities':[{'Info':{'DeviceClass':'j820ap'},'Ap,ProductType':'iPad17,3','Manifest':{'DeviceTree':{'Info':{'Path':'Firmware/all_flash/DeviceTree.j820ap.im4p'}}}}]}
  validate_manifest(m);m['ProductBuildVersion']='24A445'
  with self.assertRaises(ValueError):validate_manifest(m)
if __name__=='__main__':unittest.main()
