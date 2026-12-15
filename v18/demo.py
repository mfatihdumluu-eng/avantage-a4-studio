import build,re
out=build.root.parent/'demo'
out.mkdir(exist_ok=True)
for path in build.out.glob('*.html'):
    s=re.sub('https://cdn.jsdelivr.net/npm/@supabase/[^"]+','demo.js',path.read_text())
    s=s.replace(' http://127.0.0.1:54321;',';').replace("https://mfatihdumluu-eng.github.io/avantage-a4-studio/","./")
    (out/path.name).write_text(s)
(out/'demo.js').write_text((build.root/'demo.js').read_text())
(out/'index.html').write_text('<meta charset="utf-8"><meta http-equiv="refresh" content="0;url=merkez.html"><a href="merkez.html">V18 Test</a>')
