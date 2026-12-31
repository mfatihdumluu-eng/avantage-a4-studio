'use strict';
const ZX_BASE='https://cdn.jsdelivr.net/npm/zxing-wasm@2.2.4';
let enginePromise=null;
async function engine(){
 if(!enginePromise)enginePromise=(async()=>{
   importScripts(ZX_BASE+'/dist/iife/reader/index.js');
   if(typeof self.ZXingWASM?.readBarcodes!=='function')throw Error('ZXing-WASM reader missing');
   await self.ZXingWASM.readBarcodes(new ImageData(16,16),{tryHarder:false,maxNumberOfSymbols:1});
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
  const h=hits.find(x=>x.text&&!x.error);
  let value=h?.text||null,si=h?.symbologyIdentifier||'';
  if(value&&/^\](C1|d2|Q3|e0)/.test(si)&&!value.startsWith(si))value=si+value;
  self.postMessage({id:d.id,ok:true,value});
 }catch(e){self.postMessage({id:d.id,ok:false,error:String(e?.message||e)})}
};
