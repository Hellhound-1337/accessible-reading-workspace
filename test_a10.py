import hashlib,json,re,subprocess,sys,tempfile,unittest
from pathlib import Path
from a10 import build,LIMIT
ROOT=Path(__file__).resolve().parent
def extract(out):
    return json.loads(re.search(r'<script id="source-record" type="application/json">(.*?)</script>',out,re.S)[1])
class TestA10(unittest.TestCase):
    def test_exact_roundtrip(self):
        b='\ufeff  Café 🌙 \r\n\r\n\tsecond\rfinal\n'.encode()
        d=extract(build(b,'Fixture'))
        self.assertEqual(d['text'].encode(),b)
        self.assertEqual(d['sha256'],hashlib.sha256(b).hexdigest())
    def test_markup_escaped(self):
        s='</script><img src="https://example.invalid/a" onerror="bad">@@SCRIPT@@'
        html=build(s.encode(),s)
        self.assertNotIn(s,html)
        self.assertEqual(extract(html)['text'],s)
        self.assertEqual(extract(html)['title'],s)
    def test_input_limits(self):
        for b,title in [(b'x'*(LIMIT+1),'Trial'),(b'\xff','Trial'),(b'a','\n')]:
            with self.assertRaises(ValueError):build(b,title)
    def test_example_byte_identical(self):
        raw=(ROOT/'demo'/'passage.txt').read_bytes()
        self.assertEqual(build(raw,'Weather station field notes').encode(),(ROOT/'demo'/'reader.html').read_bytes())
    def test_cli_new_output_and_overwrite_guard(self):
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/'out.html'
            args=[sys.executable,str(ROOT/'a10.py'),str(ROOT/'demo'/'passage.txt'),str(dest)]
            subprocess.run(args,check=True)
            b=dest.read_bytes()
            self.assertEqual(subprocess.run(args,capture_output=True).returncode,2)
            self.assertEqual(dest.read_bytes(),b)
    def test_explicit_offline_policy(self):
        h=build(b'hi','Trial')
        self.assertIn("default-src 'none'",h)
        self.assertNotIn('localStorage',h)
        self.assertNotIn('fetch(',h)
