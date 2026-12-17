"""Render the static, searchable manual after a successful screenshot run."""
import argparse
import json
from html import escape
from pathlib import Path

HERE=Path(__file__).resolve().parent
def render(fig_dir, destination):
    topics=json.loads((HERE/"topics.json").read_text(encoding="utf8"))
    figures=json.loads((fig_dir/"figures.json").read_text(encoding="utf8"))
    index={}
    for n,figure in enumerate(figures,1):
        file=fig_dir/figure["file"]
        if file.read_bytes()[:8]!=b"\x89PNG\r\n\x1a\n" or not file.name.startswith(f"fig-{n:02d}-"):
            raise ValueError("Invalid figure: "+str(file))
        index.setdefault(figure["section"],[]).append((n,figure))
    back='<a class="back" href="#toc-top">↑ Back to Table of Contents</a>'
    toc=[]
    sections=[]
    sequence=[]
    for major,(heading,children) in enumerate(topics,1):
        chapter_id=f"chapter-{major}"
        entries=[]
        blocks=[]
        for minor,(anchor,title,*parts) in enumerate(children,1):
            number=f"{major}.{minor}"
            entries.append(f'<li><a href="#{anchor}">{number} {escape(title)}</a></li>')
            prose=[]
            for part in parts:
                if part.startswith("1|"):
                    prose.append('<ol class="steps">'+''.join('<li>'+escape(s)+'</li>' for s in part.split('|')[1:])+'</ol>')
                else:
                    prose.append('<p>'+escape(part)+'</p>')
            gallery=[]
            for n,fig in index.pop(anchor):
                sequence.append(n)
                url="/assets/manual/"+fig["file"]
                label=escape(fig["title"])
                gallery.append(f'<figure><a href="{url}" aria-label="Enlarge Figure 1.{n}. {label}"><img loading="lazy" decoding="async" src="{url}" alt="{label} in the Italus application"></a><figcaption><strong>Figure 1.{n}: {label}</strong> {escape(fig["caption"])}</figcaption></figure>')
            blocks.append(f'<section class="topic" aria-labelledby="{anchor}"><h3 tabindex="-1" id="{anchor}">{number} {escape(title)}</h3>'+''.join(prose)+'<div class="gallery">'+''.join(gallery)+'</div>'+back+'</section>')
        toc.append(f'<li><strong><a href="#{chapter_id}">{major}. {escape(heading)}</a></strong><ul>'+''.join(entries)+'</ul></li>')
        sections.append(f'<section class="chapter" aria-labelledby="{chapter_id}"><h2 tabindex="-1" id="{chapter_id}">{major}. {escape(heading)}</h2>'+''.join(blocks)+back+'</section>')
    if index or sequence!=list(range(1,len(figures)+1)):
        raise ValueError("Figures do not match the manual's reading order")
    destination.parent.mkdir(parents=True,exist_ok=True)
    destination.write_text('''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Help &amp; User Manual | Italus Studio</title>
<script>try{const t=localStorage.getItem('italus.theme');document.documentElement.dataset.theme=['sci-fi','mystery','fantasy'].includes(t)?t:'original'}catch{}</script>
<link rel="stylesheet" href="/assets/themes/themes.css"><link rel="stylesheet" href="/assets/manual.css?v=1">
<script defer src="/js/theme_manager.js"></script><script defer src="/js/manual.js?v=1"></script></head>
<body class="manual"><header><a href="/"><img alt="" src="/assets/italus-tree-circle.png"> Italus Studio</a>
<a id="workspace-return" href="/" hidden>Return to workspace</a></header><main>
<h1>Help &amp; User Manual</h1>
<p>Follow a chapter from its first plan to an accepted draft, or look up the control you’re using now.</p>
<nav id="toc-top" tabindex="-1" class="index" aria-labelledby="toc-title"><h2 id="toc-title">Table of Contents</h2>
<div class="search"><label for="topic-search">Find a topic</label><input id="topic-search" type="search" placeholder="Try chapter plans, Ollama or ledger"><span id="search-status" role="status"></span></div>
<ul class="topics">'''+''.join(toc)+'</ul></nav>'+''.join(sections)+'''</main>
<dialog id="figure-viewer" aria-labelledby="figure-heading"><form method="dialog"><strong id="figure-heading"></strong><button autofocus>Close</button></form><img alt=""></dialog>
</body></html>''',encoding="utf8")

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("figures",type=Path)
    parser.add_argument("html",type=Path)
    args=parser.parse_args()
    render(args.figures,args.html)

