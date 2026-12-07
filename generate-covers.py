"""Generate first-page cover images from official TY documents."""
import concurrent.futures
import json
import pathlib
import re
import subprocess
import tempfile
import urllib.request
import fitz

root=pathlib.Path(__file__).resolve().parent
html=(root/"index.html").read_text(encoding="utf-8")
catalogue=json.loads(re.search(r'<script type="application/json" id="catalogue">(.*?)</script>',html,re.S).group(1))
out=root/"covers"
out.mkdir(exist_ok=True)

def render(item):
    dst=out/(item["id"]+".webp")
    if dst.exists():
        return item["id"]+": cached"
    url=item["url"]
    ext=".docx" if url.lower().endswith(".docx") else ".pdf"
    with tempfile.TemporaryDirectory() as t:
        temp=pathlib.Path(t)
        source=temp/("document"+ext)
        req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 TY educational resource library"})
        with urllib.request.urlopen(req,timeout=45) as r:
            source.write_bytes(r.read(50*1024*1024))
        pdf=source
        if ext==".docx":
            subprocess.run(["libreoffice","-env:UserInstallation=file://"+str(temp/"profile"),"--headless","--convert-to","pdf","--outdir",str(temp),str(source)],check=True,timeout=60,capture_output=True)
            pdf=temp/"document.pdf"
        with fitz.open(pdf) as doc:
            p=doc[0]
            scale=min(640/p.rect.width,820/p.rect.height)
            pix=p.get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False)
            from PIL import Image
            Image.frombytes("RGB",(pix.width,pix.height),pix.samples).save(dst,"WEBP",quality=86)
    return item["id"]+": rendered"

def safe_render(item):
    try:
        return render(item)
    except Exception as exc:
        return item["id"]+": FAILED: "+str(exc)

if __name__=="__main__":
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        for msg in pool.map(safe_render,catalogue):
            print(msg,flush=True)
    count=sum((out/(x["id"]+".webp")).exists() for x in catalogue)
    print(f"{count}/{len(catalogue)} cover images")
    if count!=len(catalogue):
        print("Some source previews could not be generated; the official links remain available.")
