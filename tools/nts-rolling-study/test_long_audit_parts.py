import tempfile,pathlib,unittest,json,hashlib
from long_audit_parts import split,verify,iter_lines
class PartsTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.tmp.name)
  self.src=self.root/'source.jsonl';self.raw=b''.join(json.dumps({'id':i,'raw':'x'*200},separators=(',',':')).encode()+b'\n' for i in range(70))
  self.src.write_bytes(self.raw);self.dst=self.root/'parts'
 def tearDown(self):self.tmp.cleanup()
 def test_exact_round_trip(self):
  m=split(self.src,self.dst,target=1024);self.assertTrue(len(m['parts'])>1)
  self.assertEqual(b''.join(iter_lines(self.dst)),self.raw)
  self.assertEqual(verify(self.dst)['sha256'],hashlib.sha256(self.raw).hexdigest())
 def test_mutated_part(self):
  m=split(self.src,self.dst,target=1024);p=self.dst/m['parts'][1]['name'];p.write_bytes(p.read_bytes().replace(b'xxx',b'yyy',1))
  with self.assertRaises(ValueError):verify(self.dst)
 def test_missing_and_swapped_part(self):
  split(self.src,self.dst,target=1024);p=self.dst/'part-001.jsonl';q=self.dst/'part-002.jsonl'
  a,b=p.read_bytes(),q.read_bytes();p.write_bytes(b);q.write_bytes(a)
  with self.assertRaises(ValueError):verify(self.dst)
  p.unlink()
  with self.assertRaises(ValueError):verify(self.dst)
 def test_manifest_path_traversal(self):
  split(self.src,self.dst,target=1024);p=self.dst/'manifest.json';m=json.loads(p.read_text());m['parts'][0]['name']='../source.jsonl';p.write_text(json.dumps(m))
  with self.assertRaises(ValueError):verify(self.dst)
 def test_partial_record_and_no_overwrite(self):
  self.src.write_bytes(self.raw[:-1])
  with self.assertRaises(ValueError):split(self.src,self.dst,target=1024)
  self.assertFalse(self.dst.exists());self.src.write_bytes(self.raw);split(self.src,self.dst,target=1024)
  with self.assertRaises(ValueError):split(self.src,self.dst,target=1024)
if __name__=='__main__':unittest.main()
