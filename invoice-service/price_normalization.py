from decimal import Decimal
from dataclasses import dataclass
D=Decimal
@dataclass(frozen=True)
class Line:
    quantity: Decimal
    unit_price: Decimal
    unit: str
    pack_size: Decimal | None = None
    discount: Decimal = D('0')
    credit: Decimal = D('0')
    free_sample: bool = False
    invoice_id: str = ''
    branch: str = ''
    supplier: str = ''
    currency: str = 'EUR'

def normalize(line):
    if line.free_sample or line.quantity <= 0 or line.unit_price <= 0:
        return None
    units={'adet':('adet',D(1)), 'kg':('kg',D(1)), 'g':('kg',D('.001')), 'l':('l',D(1)), 'ml':('l',D('.001'))}
    if line.unit=='koli':
        if line.pack_size is None or line.pack_size <= 0: return None
        unit,factor='adet',line.pack_size
    elif line.unit in units: unit,factor=units[line.unit]
    else: return None
    return unit,line.unit_price/factor

def compare(a,b):
    x,y=normalize(a),normalize(b)
    if not x or not y or x[0]!=y[0] or a.currency!=b.currency:
        return {'status':'review_required'}
    delta=y[1]-x[1]
    return {'status':'difference' if abs(delta)>=D('.0001') else 'equal','unit':x[0], 'price_a':x[1],'price_b':y[1],'difference':delta,'percent':delta/x[1]*100,'invoice_a':a.invoice_id,'invoice_b':b.invoice_id,'discount_a':a.discount,'discount_b':b.discount,'credit_a':a.credit,'credit_b':b.credit}

if __name__=='__main__':
    a=Line(D(2),D('7.20'),'koli',D(12))
    b=Line(D(24),D('.60'),'adet')
    assert compare(a,b)['status']=='equal'
    assert compare(a,Line(D(24),D('.70'),'adet'))['difference']==D('.10')
    assert compare(a,Line(D(1),D(7),'koli'))['status']=='review_required'
    assert compare(a,Line(D(1),D(0),'adet',free_sample=True))['status']=='review_required'
    assert compare(Line(D(1),D(2),'kg'),Line(D(1000),D('.002'),'g'))['status']=='equal'
    assert compare(a,Line(D(1),D(2),'l'))['status']=='review_required'
    print('6 tests passed')
