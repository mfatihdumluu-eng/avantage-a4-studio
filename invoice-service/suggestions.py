"""Conservative suggestions from OCR evidence, never automatic approval."""
import re,unicodedata
from html.parser import HTMLParser
from decimal import Decimal,InvalidOperation
from ocr_engine import page_blocks

class Rows(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.rows=[];self.row=None;self.cell=None
    def handle_starttag(self,tag,attrs):
        if tag=='tr':self.row=[]
        elif tag in ('td','th') and self.row is not None:self.cell=[]
    def handle_data(self,data):
        if self.cell is not None:self.cell.append(data)
    def handle_endtag(self,tag):
        if tag in ('td','th') and self.cell is not None:
            self.row.append(' '.join(''.join(self.cell).split()));self.cell=None
        elif tag=='tr' and self.row is not None:self.rows.append(self.row);self.row=None

def norm(s):return ' '.join(re.sub(r'[^a-z0-9 ]',' ',unicodedata.normalize('NFKD',s.lower()).encode('ascii','ignore').decode()).split())

def number(s):
    s=s.strip().replace('€','').replace(' ','').replace('\u00a0','')
    # Dutch decimal comma; reject mixed/ambiguous thousands-only tokens.
    if ',' in s:
        if not re.fullmatch(r'-?(?:\d+|\d{1,3}(?:\.\d{3})+),\d{1,6}',s):return None
        s=s.replace('.','').replace(',','.')
    elif not re.fullmatch(r'-?\d+(?:\.\d{1,2}|\.\d{4,6})?',s):return None
    try:return str(Decimal(s))
    except InvalidOperation:return None

ALIASES={
 'description':{'omschrijving','product','artikelomschrijving','description','artikelnaam','productnaam','urun adi'},
 'quantity':{'aantal','qty','quantity','hoeveelheid','adet','miktar'},
 'unit_price':{'eenheidsprijs','stuksprijs','prijs per stuk','unit price','prijs per eenheid','birim fiyat'},
 'line_total':{'regelbedrag','bedrag','totaal excl','netto bedrag','line total','amount','tutar'},
 'product_code':{'artikelnummer','art nr','artikelcode','item code','product code','urun kodu'},
 'vat_rate':{'btw','btw percentage','vat','vat rate','kdv'},
}

def propose(pages):
    proposed=[]
    for i,page in enumerate(pages or [],1):
        for b in page_blocks(page):
            if b.get('block_label')!='table':continue
            parser=Rows();parser.feed(b['block_content']);parser.close()
            mapping={}
            for row in parser.rows:
                match={key:j for j,cell in enumerate(row) for key,aliases in ALIASES.items() if norm(cell) in aliases}
                required={'description','quantity','unit_price','line_total'}
                if required<=match.keys():mapping=match;continue
                if not mapping or max(mapping.values())>=len(row):continue
                values={key:row[j] for key,j in mapping.items()};out={'description':values['description'],'source_page':i}
                if not out['description'] or norm(out['description']) in {'totaal','subtotaal','total','btw'}:continue
                for field in ('quantity','unit_price','line_total','vat_rate'):
                    if field in values:out[field]=number(values[field].replace('%','') if field=='vat_rate' else values[field])
                if any(out.get(k) is None for k in ('quantity','unit_price','line_total')):continue
                if 'product_code' in values:out['product_code']=values['product_code']
                proposed.append(out)
    return proposed
