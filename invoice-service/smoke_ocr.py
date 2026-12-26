"""Real model smoke test; never sends or prints real invoice contents by default."""
import sys,time
from pathlib import Path
from ocr_engine import recognize,extract_text,MODEL
from suggestions import propose
if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('Usage: python smoke_ocr.py path-to-test-document')
    start=time.monotonic();pages=recognize(Path(sys.argv[1]));text=extract_text(pages)
    print({'model':MODEL,'pages':len(pages),'text_characters':len(text),'suggested_rows':len(propose(pages)),'seconds':round(time.monotonic()-start,1)})
