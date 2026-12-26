"""Only the pinned PaddleOCR-VL 1.6 pipeline. No fallback or fabricated output."""
import os
import threading
from html.parser import HTMLParser

MODEL = 'PaddleOCR-VL 1.6'
_lock = threading.Lock()
_pipeline = None

def loaded():
    return _pipeline is not None

def recognize(path):
    global _pipeline
    with _lock:
        if _pipeline is None:
            from paddleocr import PaddleOCRVL
            _pipeline = PaddleOCRVL(pipeline_version='v1.6', device=os.environ.get('OCR_DEVICE','cpu'))
        pages = [result.json for result in _pipeline.predict(input=str(path), use_ocr_for_image_block=True)]
    if not pages:
        raise ValueError('OCR did not return pages')
    return pages

class TableText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts=[]
    def handle_data(self,data):
        self.parts.append(data)
    def handle_endtag(self,tag):
        if tag in ('td','th'): self.parts.append('\t')
        if tag in ('tr','p','div','table'): self.parts.append('\n')
    def handle_starttag(self,tag,attrs):
        if tag=='br': self.parts.append('\n')

def page_blocks(page):
    # PaddleOCRVL json output includes a `res` envelope in some builds.
    if not isinstance(page,dict): return []
    data=page.get('res',page)
    if not isinstance(data,dict): return []
    blocks=data.get('parsing_res_list',[])
    return [b for b in blocks if isinstance(b,dict) and isinstance(b.get('block_content'),str)]

def extract_text(pages):
    sections=[]
    for i,page in enumerate(pages,1):
        parts=[]
        for b in page_blocks(page):
            value=b['block_content']
            if b.get('block_label')=='table' and '<' in value:
                parser=TableText(); parser.feed(value); parser.close(); value=''.join(parser.parts)
            if value.strip(): parts.append(value.strip())
        sections.append(f'--- Sayfa {i} ---\n'+'\n'.join(parts))
    if not any(b['block_content'].strip() for p in pages for b in page_blocks(p)):
        raise ValueError('No recognized text blocks')
    return '\n\n'.join(sections)
