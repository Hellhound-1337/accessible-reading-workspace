from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parent


class ReadingLibrary(unittest.TestCase):
    def test_distinct_sources_and_safe_manifest(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            txt=root/'Gauge & marker.txt'; txt.write_text('Copper gauge reads 31.')
            html=root/'Route.html'; html.write_text('<h1>Amber route</h1>\n<p>Follow route 52.</p>')
            args=[sys.executable,'-B',str(ROOT/'a10.py'),'library',str(root/'library'),
                  '--source',str(txt),'--source',str(html)]
            self.assertEqual(subprocess.run(args,capture_output=True).returncode,0)
            files=sorted(x.name for x in (root/'library').iterdir())
            self.assertEqual(files,['document-01.html','document-02.html','index.html'])
            index=(root/'library/index.html').read_text()
            self.assertIn('Gauge &amp; marker',index)
            self.assertNotIn(str(root),index)
            a=(root/'library/document-01.html').read_text()
            b=(root/'library/document-02.html').read_text()
            self.assertIn('Copper gauge reads 31',a)
            self.assertNotIn('Follow route 52',a)
            self.assertIn('Follow route 52',b)
            self.assertIn('href="index.html"',b)
            self.assertEqual(subprocess.run(args,capture_output=True).returncode,2)
            self.assertEqual((root/'library/document-01.html').read_text(),a)

    def test_all_items_validate_before_any_output(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            good=root/'good.txt'; good.write_text('Valid example.')
            second=root/'sample.txt'
            def run():
                return subprocess.run([sys.executable,'-B',str(ROOT/'a10.py'),'library',str(root/'library'),
                                       '--source',str(good),'--source',str(second)],capture_output=True)
            for raw, diagnostic in [(b'',b'readable text'),(b'A\x00B',b'control characters'),
                                    (b'Valid example.',b'duplicates'),(b'\xff',b'utf-8')]:
                second.write_bytes(raw)
                res=run()
                self.assertEqual(res.returncode,2)
                self.assertIn(diagnostic,res.stderr)
                self.assertFalse((root/'library').exists())
            second.unlink(); second.symlink_to(good)
            res=run()
            self.assertEqual(res.returncode,2)
            self.assertIn(b'not a link',res.stderr)
            self.assertFalse((root/'library').exists())

    def test_workspace_narration_initializes_local_seek_metadata(self):
        from forge_workspace import narration_view
        page='<main><audio controls preload="none" aria-label="Generated reading audio"></audio><table><caption>Recorded line cues</caption></table></main>'
        result=narration_view(page)
        self.assertIn('preload="metadata"',result)
        self.assertNotIn('autoplay',result)
        self.assertIn('Math.round(audio.currentTime*cues.wav.sample_rate_hz)',result)
        self.assertIn('loadedmetadata',result)
