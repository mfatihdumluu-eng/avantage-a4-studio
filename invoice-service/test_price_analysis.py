import unittest
from decimal import Decimal as D
from research import classify

def row(price, qty, unit=None, pack=None, **kw):
    return dict(product_id=1,currency="EUR",quantity=D(qty),net_unit_price=D(price),
                billing_unit=unit,pack_size=D(pack) if pack else None,**kw)

class Normalization(unittest.TestCase):
    def test_equal_pack_piece(self):
        r=classify([row("7.2","2","koli","12"),row(".6","24","adet")])
        self.assertEqual(len(r["reference_records"]),2)
        self.assertEqual(r["differences"],[])
    def test_real_difference(self):
        r=classify([row("7.2","2","koli","12"),row(".7","24","adet", extra_info=["credit"])])
        self.assertEqual(r["differences"][0]["total_difference"],D("2.4"))
        self.assertEqual(r["differences"][0]["extra_info"],["credit"])
    def test_unknown(self):
        self.assertEqual(len(classify([row("7","1","koli"),row("2","1")])["review_required"]),2)
    def test_samples(self):
        self.assertEqual(len(classify([row("0","1","adet"),row("2","1","adet",free_sample=True)])["excluded"]),2)
    def test_weight(self):
        r=classify([row("2","1","kg"),row(".002","1000","g")])
        self.assertEqual(len(r["reference_records"]),2)
    def test_volume(self):
        self.assertEqual(len(classify([row("2","1","l"),row(".002","1000","ml")])["reference_records"]),2)
    def test_family_mismatch(self):
        self.assertEqual(len(classify([row("2","1","adet",base_unit="kg")],family=True)["review_required"]),1)
    def test_units_do_not_mix(self):
        self.assertEqual(len(classify([row("2","1","kg"),row("3","1","l")])["differences"]),0)

if __name__=="__main__":
    unittest.main()
