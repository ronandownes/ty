"""Download NCCA-owned TY documents for attributed, faster local access.

Externally developed modules remain linked to their source unless permission is obtained.
Source policy: https://ncca.ie/en/open-data-and-the-re-use-of-public-sector-information/
"""
import concurrent.futures
import json
import pathlib
import re
import urllib.request
import zipfile
import hashlib
import html as markup
import fitz

root=pathlib.Path(__file__).resolve().parent
page=(root/"index.html").read_text(encoding="utf-8")
catalogue=json.loads(re.search(r'<script type="application/json" id="catalogue">(.*?)</script>',page,re.S).group(1))
allowed=set(["programme","student-voice","curriculum-negotiation","competencies","competencies-posters","financial","portfolio","micro-guidance","micro-template","curriculum","curriculum-exemplar","curriculum-word","experiences","experiences-exemplar","experiences-word","components","components-exemplar","components-word","sustainability","work-experience","career-foundations","journalism","podcasting","news-literacy","project-management","sphe-personal-development","sphe-communication","sphe-screen"])
folder=root/"documents"
folder.mkdir(exist_ok=True)
policy="https://ncca.ie/en/open-data-and-the-re-use-of-public-sector-information/"
def validate(path,ext):
    if ext==".pdf":
        with fitz.open(path) as f:
            if not f.is_pdf or f.page_count<1: raise ValueError("Invalid PDF")
    else:
        with zipfile.ZipFile(path) as z:
            if "word/document.xml" not in z.namelist(): raise ValueError("Invalid Word file")
def fetch(item):
    ext=".docx" if item["url"].lower().endswith(".docx") else ".pdf"
    path=folder/(item["id"]+ext)
    if path.exists():
        validate(path,ext)
    else:
        tmp=path.with_suffix(".part"+ext)
        try:
            req=urllib.request.Request(item["url"],headers={"User-Agent":"Mozilla/5.0","Accept":"application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,*/*"})
            with urllib.request.urlopen(req,timeout=45) as r:
                body=r.read(49*1024*1024+1)
            if len(body)>49*1024*1024: raise ValueError("File exceeds mirror size limit")
            tmp.write_bytes(body)
            validate(tmp,ext)
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
    record=dict(id=item["id"],title=item["title"],path=path.relative_to(root).as_posix(),source=item["url"],rights="Copyright NCCA; reproduced unchanged with attribution under NCCA reuse terms, subject to third-party rights.",sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    if item["id"] == "portfolio":
        # Derive the reading links from the annotated PDF. A fresh publisher
        # download has no highlights and must retain the original attribution.
        with fitz.open(path) as pdf:
            pages = [p.number + 1 for p in pdf if any(p.annots(types=[fitz.PDF_ANNOT_HIGHLIGHT]))]
            if pages and pdf.metadata["title"].startswith("TY Portfolio Development | Yellow highlights "):
                version = pdf.metadata["title"].split()[-1]
                quick = {}
                for level, label, page in pdf.get_toc()[1:]:
                    if level == 1:
                        break
                    if page in pages:
                        quick[page] = re.sub(r"^p[.] [0-9]+ +", "", label)
                record["highlights"] = dict(version=version, start=next(iter(quick), pages[0]), pages=pages, quick=quick)
                record["rights"] = f"Copyright NCCA. Well Connected added yellow highlights and navigation ({version}). Original text unchanged. NCCA reuse terms apply, subject to third-party rights."
    return record
def safe(item):
    try:
        data=fetch(item)
        print(item["id"]+": available locally",flush=True)
        return data
    except Exception as e:
        print(item["id"]+": NOT MIRRORED: "+str(e),flush=True)
        return None
with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
    entries=[x for x in pool.map(safe,[d for d in catalogue if d["id"] in allowed]) if x]
(folder/"manifest.json").write_text(json.dumps({x["id"]:x for x in entries},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
escape=markup.escape
def source_row(x):
    note = escape(x["rights"]) if "highlights" in x else "Copyright NCCA; original document reproduced unchanged."
    return '<li><a href="'+escape(x["source"],quote=True)+'">'+escape(x["title"])+'</a> — '+note+' </li>'
rows="".join(source_row(x) for x in entries)
(folder/"sources.html").write_text('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>TY document sources</title><style>body{font:16px/1.6 system-ui;max-width:850px;margin:2rem auto;padding:0 1rem}li{margin:.5rem 0}</style><h1>Document sources and copyright</h1><p>Local copies are attributed to the National Council for Curriculum and Assessment (NCCA), with original source URLs below. Any added highlights and navigation are identified below. Reuse is subject to <a href="'+policy+'">NCCA reuse terms</a> and any third-party rights in individual documents. External modules remain linked to their publishers.</p><ol>'+rows+'</ol><p><a href="../">Return to TY library</a></p></html>',encoding="utf-8")
print(f"{len(entries)}/{len(allowed)} eligible documents mirrored; third-party modules retain publisher links.")
