from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest

import a10
import forge_workspace as forge
from test_a10 import extract

ROOT=Path(__file__).resolve().parent


class ForgeWorkspaceTest(unittest.TestCase):
    def test_legacy_exact_and_workspace_preserves_source(self):
        source=b'Opening\r\n\r\nCaf\xc3\xa9 and goal.\n'
        html=forge.document(source,'Field journal')
        self.assertEqual(extract(html)['text'].encode(),source)
        self.assertIn('window.A10Workspace.mount({lines, source,',html)
        self.assertIn('Bookmark current section',html)
        self.assertIn('Find text in this source',html)
        self.assertNotIn('localStorage',html)
        demo=(ROOT/'demo'/'passage.txt').read_bytes()
        self.assertEqual(a10.build(demo,'Weather station field notes').encode(),(ROOT/'demo'/'reader.html').read_bytes())

    def test_source_markup_inert_and_not_a_substitution_marker(self):
        raw=b'Hello. </script><iframe> @@SCRIPT@@'
        html=forge.document(raw,'Original')
        self.assertEqual(extract(html)['text'].encode(),raw)
        self.assertNotIn('</script><iframe>',html)

    def test_selected_mac_source_line_and_utf16_fidelity(self):
        source='Heading 🌱\r\n\r\nCafé, grade one.\nNext line.'
        rows=forge.selected_mac(source.encode(),3,4)
        self.assertEqual([r['source_line'] for r in rows],[3,4])
        data=source.encode('utf-16-le')
        self.assertEqual([data[2*r['start']:2*r['end']].decode('utf-16-le') for r in rows],
                         ['Café, grade one.','Next line.'])

    def test_invalid_audio_lines(self):
        for raw in (b'',b'Hello\0',b'a'*351,b'Hi [[volm 0]]'):
            with self.subTest(raw=raw),self.assertRaises(ValueError):
                forge.selected_mac(raw,None,None)

    def test_main_entry_refuses_replacement_and_has_no_default_audio(self):
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/'out'
            args=[sys.executable,'-B','a10.py','workspace','fixtures/forge/field-journal.txt',str(dest)]
            first=subprocess.run(args,cwd=ROOT,capture_output=True,check=True)
            self.assertTrue(first.stdout.strip().endswith(b'/reader.html'))
            before=(dest/'reader.html').read_bytes()
            self.assertEqual([p.name for p in dest.iterdir()],['reader.html'])
            self.assertEqual(subprocess.run(args,cwd=ROOT,capture_output=True).returncode,2)
            self.assertEqual((dest/'reader.html').read_bytes(),before)

    def test_workspace_boundary_handoff_does_not_alter_legacy_reader(self):
        source=b'Copper dial.\nBlue dial.\n'
        html=forge.document(source,'Fictional instrument')
        original=a10.build(source,'Fictional instrument')
        self.assertIn('if(button && focused.disabled)$("reader").focus();',html)
        self.assertNotIn('if(button && focused.disabled)',original)
        self.assertEqual(extract(original),extract(html))

    def test_draft_binding_only_present_in_workspace(self):
        source = 'The gauge read 31.\nThe gauge read 52.\n'.encode()
        active = forge.document(source, 'Fictional calibration')
        legacy = a10.build(source, 'Fictional calibration')
        self.assertIn('aria-describedby="note-anchor"', active)
        self.assertIn('Return to draft section', active)
        self.assertIn('if(draftIndex!==null&&draftIndex!==i)return;', active)
        self.assertNotIn('draftIndex', legacy)
        self.assertEqual(extract(legacy),extract(active))
