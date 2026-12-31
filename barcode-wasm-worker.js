'use strict';
const ZX_BASE='https://cdn.jsdelivr.net/npm/zxing-wasm@2.2.4';
let enginePromise=null;
function testEAN13(){
 const text='5901234123457',L=['0001101','0011001','0010011','0111101','0100011','0110001','0101111','0111011','0110111','0001011'],G=['0100111','0110011','0011011','0100001','0011101','0111001','0000101','0010001','0001001','0010111'],parity=['LLLLLL','LLGLGG','LLGGLG','LLGGGL','LGLLGG','LGGLLG','LGGGLL','LGLGLG','LGLGGL','LGGLGL'];
 let bits='0'.repeat(12)+'101';for(let i=1;i<=6;i++)bits+=(parity[Number(text[0])][i-1]==='L'?L:G)[Number(text[i])];bits+='01010';for(let i=7;i<=12;i++)bits+=L[Number(text[i])].replace(/[01]/g,c=>c==='0'?'1':'0');bits+='101'+'0'.repeat(12);
 const width=bits.length*3,height=100,data=new Uint8ClampedArray(width*height*4);data.fill(255);for(let y=10;y<90;y++)for(let x=0;x<width;x++)if(bits[Math.floor(x/3)]==='1'){let n=(y*width+x)*4;data[n]=data[n+1]=data[n+2]=0}
 return {text,image:new ImageData(data,width,height)}
}

async function engine(){
 if(!enginePromise)enginePromise=(async()=>{
   importScripts(ZX_BASE+'/dist/iife/reader/index.js');
   if(typeof self.ZXingWASM?.readBarcodes!=='function')throw Error('ZXing-WASM reader missing');
   const sample=testEAN13();const check=await self.ZXingWASM.readBarcodes(sample.image,{tryHarder:true,maxNumberOfSymbols:1});if(!check.some(x=>x.text===sample.text))throw Error('ZXing-WASM barcode self-test failed');
   return self.ZXingWASM;
 })();
 return enginePromise;
}
self.onmessage=async({data:d})=>{
 try{
  const zx=await engine();
  if(d.action==='init'){self.postMessage({id:d.id,ok:true,version:zx.ZXING_WASM_VERSION||'2.2.4'});return}
  if(d.action!=='decode')throw Error('Unknown action');
  const src=new ImageData(new Uint8ClampedArray(d.pixels),d.width,d.height);
  const hits=await zx.readBarcodes(src,{tryHarder:!!d.harder,maxNumberOfSymbols:1});
  const h=hits.find(x=>x.text);
  let value=h?.text||null,si=h?.symbologyIdentifier||'';
  if(value&&/^\](C1|d2|Q3|e0)/.test(si)&&!value.startsWith(si))value=si+value;
  self.postMessage({id:d.id,ok:true,value});
 }catch(e){self.postMessage({id:d.id,ok:false,error:String(e?.message||e)})}
};
