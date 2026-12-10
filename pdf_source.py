"""Run the explicitly built system PDFKit helper for a local authorized PDF."""
import hashlib
import json
import math
import platform
from pathlib import Path
import subprocess

PDF_LIMIT=2_097_152
HELPER=Path(__file__).resolve().parent/'native/.bin/pdfkit_read'
ERRORS={
    'Expected a PDF file within the 2 MiB limit.','PDFKit could not open this PDF.',
    'Encrypted PDF files are not supported.','PDF must contain 1–24 pages.',
    'An unreadable or rotated PDF page is unsupported.','Unsupported PDF CropBox.',
    'PDF text has unsupported line boundaries.','PDF native text exceeds the line limit.',
    'PDF native text exceeds 256 KiB.','No supported native text; OCR is not included.',
    'PDF extraction receipt exceeds the output cap.',
}


def geometry(v):
    return (isinstance(v,list) and len(v)==4 and all(type(x) in (float,int) and math.isfinite(x) and abs(x)<=20000 for x in v)
            and v[2]>0 and v[3]>0)


def read_pdf(raw):
    if not raw.startswith(b'%PDF-') or len(raw)>PDF_LIMIT:
        raise ValueError('Expected a PDF file within the 2 MiB limit.')
    if platform.system()!='Darwin' or not HELPER.is_file() or HELPER.is_symlink():
        raise ValueError('Native PDF is unavailable. Build the optional PDFKit helper on macOS, or use a trusted UTF-8 text or HTML export.')
    try:
        call=subprocess.run([str(HELPER)],input=raw,capture_output=True,timeout=9,check=False)
    except subprocess.TimeoutExpired:
        raise ValueError('PDFKit exceeded the local extraction time limit.') from None
    if call.returncode:
        last=call.stderr.decode('utf-8',errors='replace').strip().splitlines()
        reason=last[-1] if last and last[-1] in ERRORS else 'Native PDF extraction failed.'
        raise ValueError(reason)
    if len(call.stdout)>1_048_576:
        raise ValueError('PDF extraction receipt exceeds the output cap.')
    data=json.loads(call.stdout)
    if (not isinstance(data,dict) or data.get('schema')!='a10-pdfkit-text-1' or
        type(data.get('page_count')) is not int or not 1<=data['page_count']<=24 or
        not isinstance(data.get('lines'),list) or not 1<=len(data['lines'])<=1200 or
        not isinstance(data.get('no_text_pages'),list)):
        raise ValueError('Invalid PDFKit extraction metadata.')
    blank=data['no_text_pages']
    if any(type(v) is not int or not 1<=v<=data['page_count'] for v in blank) or len(blank)!=len(set(blank)):
        raise ValueError('Invalid no-native-text page metadata.')
    locations=[]; lines=[]; seen=set()
    for row in data['lines']:
        if (not isinstance(row,dict) or set(row)!={'line','page','crop','bounds'} or
            type(row['page']) is not int or not 1<=row['page']<=data['page_count'] or
            (locations and row['page']<locations[-1]['page']) or not geometry(row['crop']) or
            (row['bounds'] is not None and not geometry(row['bounds'])) or
            not isinstance(row['line'],str) or not row['line'].strip() or
            not all(c.isprintable() or c=='\t' for c in row['line'])):
            raise ValueError('PDF text or geometry is unsupported. Export trusted plain text if appropriate.')
        seen.add(row['page'])
        lines.append(row['line'])
        locations.append({'page':row['page'],'crop_box_points':row['crop'],'line_box_points':row['bounds']})
    if seen != set(range(1,data['page_count']+1))-set(blank):
        raise ValueError('PDFKit page coverage did not pass validation.')
    text='\n'.join(lines).encode()
    if len(text)>262_144:
        raise ValueError('PDF native text exceeds 256 KiB.')
    return text,{'format':'a10-pdfkit-v1','page_count':data['page_count'],'pages_without_native_text':blank,
                 'container_sha256':hashlib.sha256(raw).hexdigest(),'text_sha256':hashlib.sha256(text).hexdigest(),
                 'kinds':['pdf-line']*len(lines),'locations':locations,
                 'coordinate_system':'PDFKit page-space points; CropBox and native text selection bounds. No tagged structure, OCR, or visual reading-order proof.'}
