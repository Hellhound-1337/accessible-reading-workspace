import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

from html_source import html_outline

ROOT = Path(__file__).resolve().parent


class HtmlSourceTest(unittest.TestCase):
    def test_parser(self):
        data, kinds = html_outline(b'<h1>Heading</h1><p>Sea<br> level &amp; waves. <em>North</em><span hidden> OMIT</span></p><script>bad</script>')
        self.assertEqual((data, kinds), (b'Heading\nSea level & waves. North', ['h1', 'p']))
        with self.assertRaises(ValueError):
            html_outline(b'<style>body{display:none}</style><div>No supported blocks</div>')

    def test_actual_cli_preserves_both_hashes_and_safe_text(self):
        src = ROOT / 'fixtures/forge/tidal-learning.html'
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/'reader'
            cmd = [sys.executable, '-B', str(ROOT/'a10.py'), 'workspace', str(src), str(out)]
            subprocess.run(cmd, check=True, capture_output=True)
            page=(out/'reader.html').read_text()
            source=json.loads(re.search(r'id="source-record"[^>]*>(.*?)</script>',page,re.S)[1])
            self.assertEqual(source['outline']['container_sha256'],hashlib.sha256(src.read_bytes()).hexdigest())
            self.assertEqual(source['sha256'],hashlib.sha256(source['text'].encode()).hexdigest())
            self.assertEqual(source['outline']['kinds'],['h1','p','h2','li','li','p'])
            self.assertIn('amber buoy at dusk & logged',source['text'])
            self.assertNotIn('Internal draft',source['text'])
            self.assertNotIn('syntheticScriptShouldNeverRun',page)

    def test_resumes_enclosing_block_after_nested_supported_sections(self):
        from html_source import html_outline
        original=('<ol><li>Parent opens. <ul><li>Child one.</li>'
                  '<li>Child two.</li></ul> Parent closes.</li></ol>\n'
                  '<blockquote>Quote opens. <p>Quoted paragraph.</p>'
                  '<span hidden>not selected</span> Quote closes.</blockquote><h2>Next title.</h2>').encode()
        text,kinds=html_outline(original)
        self.assertEqual(text.decode().splitlines(),
                         ['Parent opens.','Child one.','Child two.','Parent closes.',
                          'Quote opens.','Quoted paragraph.','Quote closes.','Next title.'])
        self.assertEqual(kinds,['li','li','li','li','blockquote','p','blockquote','h2'])
