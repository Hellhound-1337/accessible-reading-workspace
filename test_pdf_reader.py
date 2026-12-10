import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import pdf_source

ROOT=Path(__file__).resolve().parent


def fictional_pdf(blank=False, rotated=False):
    objects=[b'<< /Type /Catalog /Pages 2 0 R >>',
             b'<< /Type /Pages /Count 3 /Kids [3 0 R 4 0 R 5 0 R] >>']
    for i in range(3):
        rot=b' /Rotate 90' if rotated and i==0 else b''
        objects.append(b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /CropBox [0 0 612 792] /Resources << /Font << /F1 6 0 R >> >> /Contents '+str(i+7).encode()+b' 0 R'+rot+b' >>')
    objects.append(b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>')
    for line in (b'Fictional willow survey',b'Route marker is amber.',b''):
        ops=b'BT /F1 18 Tf 66 710 Td ('+line+b') Tj ET' if line and not blank else b'q 90 710 32 20 re S Q'
        objects.append(b'<< /Length '+str(len(ops)).encode()+b' >>\nstream\n'+ops+b'\nendstream')
    packet=b'%PDF-1.4\n'
    offsets=[0]
    for n,item in enumerate(objects,1):
        offsets.append(len(packet))
        packet+=str(n).encode()+b' 0 obj\n'+item+b'\nendobj\n'
    xref=len(packet)
    packet+=b'xref\n0 '+str(len(offsets)).encode()+b'\n0000000000 65535 f \n'
    for x in offsets[1:]:packet+=f'{x:010d} 00000 n \n'.encode()
    packet+=f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode()
    return packet


class PdfA10Test(unittest.TestCase):
    def test_signature_and_missing_native_helper(self):
        with self.assertRaisesRegex(ValueError,'Expected a PDF'):
            pdf_source.read_pdf(b'other')
        with patch('pdf_source.platform.system',return_value='Linux'):
            with self.assertRaisesRegex(ValueError,'Native PDF is unavailable'):
                pdf_source.read_pdf(fictional_pdf())

    @unittest.skipUnless(sys.platform=='darwin' and pdf_source.HELPER.exists(),'Optional built macOS PDFKit helper')
    def test_native_actual_cli_pdf_location_and_fingerprints(self):
        raw=fictional_pdf()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); src=root/'source.pdf'; src.write_bytes(raw)
            page=root/'reader'
            proc=[sys.executable,'-B',str(ROOT/'a10.py'),'workspace',str(src),str(page)]
            subprocess.run(proc,check=True,capture_output=True)
            meta=json.loads((page/'pdf-reading-source.json').read_bytes())
            source_html=(page/'reader.html').read_text()
            source=json.loads(re.search(r'id="source-record"[^>]*>(.*?)</script>',source_html,re.S)[1])
            self.assertEqual(source['text'],'Fictional willow survey\nRoute marker is amber.')
            self.assertEqual(meta['container_sha256'],hashlib.sha256(raw).hexdigest())
            self.assertEqual(meta['text_sha256'],hashlib.sha256(source['text'].encode()).hexdigest())
            self.assertEqual(meta['pages_without_native_text'],[3])
            self.assertEqual(meta['locations'][1]['page'],2)
            self.assertAlmostEqual(meta['locations'][1]['line_box_points'][0],66.,places=4)
            self.assertEqual(meta['locations'][1]['crop_box_points'],[0,0,612,792])
            self.assertIn('Nothing from those pages was read.',source_html)
            self.assertIn('Original PDF bytes SHA-256:',source_html)

    @unittest.skipUnless(sys.platform=='darwin' and pdf_source.HELPER.exists(),'Optional built macOS PDFKit helper')
    def test_image_like_textless_and_rotated_fail_closed(self):
        for name,raw,expected in [
            ('blank.pdf',fictional_pdf(blank=True),'No supported native text'),
            ('rotated.pdf',fictional_pdf(rotated=True),'rotated PDF page')]:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as d:
                src=Path(d)/name; src.write_bytes(raw)
                out=Path(d)/'out'
                proc=subprocess.run([sys.executable,'-B',str(ROOT/'a10.py'),'workspace',str(src),str(out)],capture_output=True)
                self.assertEqual(proc.returncode,2)
                self.assertIn(expected,proc.stderr.decode())
                self.assertFalse(out.exists())
