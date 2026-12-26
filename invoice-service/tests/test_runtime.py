import os,tempfile,unittest
from unittest.mock import patch
from pathlib import Path
from fastapi.testclient import TestClient
from ocr_engine import extract_text
from suggestions import propose,number
from review import Review,validate
from brand_comparison import candidate_score
from storage import identify,object_path
from app import app

# Synthetic OCR blocks only for unit tests of the parser, not a model accuracy test.
PAGES=[{'res':{'parsing_res_list':[{'block_label':'text','block_content':'Factuurnummer: TEST-001'},{'block_label':'table','block_content':'<table><tr><th>Omschrijving</th><th>Aantal</th><th>Eenheidsprijs</th><th>Bedrag</th></tr><tr><td>Kikkererwten</td><td>10</td><td>0,80</td><td>8,00</td></tr></table>'}]}}]

def review(**kwargs):
    values=dict(supplier_id=1,branch_code='Breda',invoice_number='TEST-001',invoice_date='2026-12-26',subtotal='8',vat_total='.72',grand_total='8.72',confirmed_original=True,lines=[dict(description='Kikkererwten',quantity='10',unit_price='.80',line_total='8',product_id=1,units_per_invoice_unit=1)])
    values.update(kwargs);return Review(**values)

class Tests(unittest.TestCase):
    def test_text(self):
        result=extract_text(PAGES);self.assertIn('Factuurnummer',result);self.assertIn('Kikkererwten\t10\t0,80\t8,00',result);self.assertNotIn('<td>',result)
    def test_empty_model_text(self):
        with self.assertRaises(ValueError):extract_text([{}])
    def test_table_proposals(self):
        r=propose(PAGES);self.assertEqual(len(r),1);self.assertEqual(r[0]['unit_price'],'0.80');self.assertEqual(r[0]['source_page'],1)
    def test_decimal(self):
        self.assertEqual(number('€ 1.234,56'),'1234.56');self.assertIsNone(number('1.234'))
    def test_valid(self):self.assertEqual(validate(review()),[])
    def test_wrong_total(self):self.assertTrue(validate(review(grand_total='8.73') )==[]);self.assertTrue(validate(review(grand_total='9.00')))
    def test_explicit_approval(self):self.assertTrue(validate(review(confirmed_original=False)))
    def test_discount_separate(self):
        r=review(subtotal='7',grand_total='7.72',lines=[dict(description='Example',quantity='10',unit_price='.80',line_total='7')],extras=[dict(kind='discount',amount='-1',line_no=1)])
        self.assertEqual(validate(r),[]);self.assertEqual(str(r.lines[0].unit_price),'0.80')
    def test_unit_conversion_required(self):
        r=review(lines=[dict(description='Example',quantity='10',unit_price='.80',line_total='8',product_id=1)])
        self.assertTrue(validate(r))
    def test_signature(self):
        self.assertEqual(identify(b'%PDF-1.7\n'),'.pdf')
        with self.assertRaises(ValueError):identify(b'<html>not a PDF</html>')
    def test_path_escape(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'DOCUMENT_DIR':d}):
            self.assertEqual(object_path('a'*64+'.pdf').parent,Path(d));self.assertRaises(ValueError,object_path,'../secret')
    def test_brand(self):
        self.assertEqual(candidate_score({'name':'Burcu Kikkererwten','brand':'Burcu'},{'name':'Suntat Kikkererwten','brand':'Suntat'}),1)
        self.assertLess(candidate_score({'name':'Chickpeas','brand':'A'},{'name':'Rice','brand':'B'}),.35)
    def test_api_auth(self):
        with patch.dict(os.environ,{'OCR_API_TOKEN':'x'*32}),TestClient(app) as c:
            self.assertEqual(c.get('/').status_code,200);self.assertEqual(c.get('/health').json()['model'],'PaddleOCR-VL 1.6')
            self.assertEqual(c.get('/api/documents').status_code,401);self.assertEqual(c.get('/api/documents/1/original').status_code,401)
            self.assertEqual(c.get('/api/mail').status_code,401)
            with patch('app.list_documents',return_value=[]):self.assertEqual(c.get('/api/documents',headers={'Authorization':'Bearer '+'x'*32}).json(),[])
    def test_upload_api(self):
        with patch.dict(os.environ,{'OCR_API_TOKEN':'x'*32}),patch('app.enqueue_document',return_value={'id':1,'status':'pending','duplicate':False}) as enqueue,TestClient(app) as c:
            r=c.post('/ocr',headers={'Authorization':'Bearer '+'x'*32},files={'file':('test.pdf',b'%PDF-test','application/pdf')});self.assertEqual(r.status_code,202);enqueue.assert_called_once()
            self.assertEqual(r.json()['status'],'pending')
    def test_failure_validation_endpoint(self):
        with patch.dict(os.environ,{'OCR_API_TOKEN':'x'*32}),TestClient(app) as c:
            r=c.post('/api/validate',headers={'Authorization':'Bearer '+'x'*32},json=review(grand_total='100').model_dump(mode='json'));self.assertEqual(r.status_code,200);self.assertTrue(r.json()['errors'])
if __name__=='__main__':unittest.main()
