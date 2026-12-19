"""Render local de un conjunto de evidencia. No consulta servicios externos."""
import argparse, json, csv, io, re, sys, html, hashlib, zipfile, textwrap, shutil, os
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit
from datetime import date

MODE="__MODE__"
FIELDS="id estudio publicacion tema desenlace contexto resultado limitacion calidad localizador".split()
REF="autores anio titulo fuente url referencia".split()
def require(ok,msg):
    if not ok: raise ValueError(msg)
def nonempty(d,keys):
    require(isinstance(d,dict),"Registro inválido")
    for key in keys:
        require(isinstance(d.get(key),str) and d[key].strip(), "Campo de texto requerido: "+key)
def ident(k):
    require(re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}',k),'Identificador inválido: '+k)
def valid(d):
    nonempty(d,['titulo','pregunta','alcance'])
    for k,t in [('fuentes',dict),('resultados',list),('secciones',list)]:
        require(isinstance(d.get(k),t) and d[k],k+' está vacío o falta')
    for k,r in d['fuentes'].items():
        ident(k);nonempty(r,REF)
        require(re.fullmatch(r'[0-9]{4}|s\. f\.',r['anio']),k+' año inválido')
        if r['url']!='NR':
            u=urlsplit(r['url'])
            require(u.scheme in ('http','https') and u.hostname and not u.username and not re.search(r'[\s<>"]',r['url']),k+' URL inválida')
    ids=set(); used=set()
    for r in d['resultados']:
        nonempty(r,FIELDS)
        for k in ['id','estudio','publicacion']:ident(r[k])
        require(r['id'] not in ids,'ID repetido '+r['id'])
        ids.add(r['id']); used.add(r['publicacion'])
        require(r['publicacion'] in d['fuentes'],'Fuente inexistente '+r['publicacion'])
    require(used==set(d['fuentes']),'Hay referencias sin vincular a resultados')
    for s in d['secciones']:
        nonempty(s,['titulo','texto'])
        require(isinstance(s.get('ids'),list) and set(s['ids'])<=ids,'Vínculos de sección inválidos')
    for k in ['busqueda','cribado','relaciones']:
        require(isinstance(d.get(k,[]),list) and all(isinstance(a,dict) and all(isinstance(y,str) for y in a.values()) for a in d.get(k,[])),k+' debe ser una lista de objetos con texto')
    return d
def counts(rows):
    return len({r['estudio'] for r in rows}),len({r['publicacion'] for r in rows}),len(rows)
def refs(d):
    return [dict(r,publicacion=k) for k,r in d['fuentes'].items()]
def grid(rows):
    m=defaultdict(set)
    for r in rows:m[r['tema'],r['desenlace']].add(r['estudio'])
    return sorted({r['tema'] for r in rows}),sorted({r['desenlace'] for r in rows}),m
def coverage(d,out):
    topics,ends,m=grid(d['resultados'])
    with (out/'cobertura.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['Tema','Desenlace','Estudios únicos','IDs'])
        for y in topics:
            for x in ends:w.writerow([safe(y),safe(x),len(m[y,x]),', '.join(sorted(m[y,x]))])
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap
    pal=LinearSegmentedColormap.from_list('agua',['#f0f4f4','#78c9ba','#075958'])
    mx=max(len(a) for a in m.values())
    def wrap(x):return '\n'.join(textwrap.wrap(x,19))
    for i in range(0,len(topics),10):
        for j in range(0,len(ends),6):
            row,col=topics[i:i+10],ends[j:j+6]
            values=[[len(m[y,x]) for x in col] for y in row]
            width=max(7,len(col)*1.8)
            rh=max(0.66,0.21*max(len(wrap(y).splitlines()) for y in row)+.2)
            fig,ax=plt.subplots(figsize=(width,max(1.5,len(row)*rh)))
            ax.imshow(values,cmap=pal,vmin=0,vmax=mx,aspect='auto')
            ax.set_xticks(range(len(col)),[wrap(x) for x in col],fontsize=9)
            ax.set_yticks(range(len(row)),[wrap(y) for y in row],fontsize=9)
            ax.tick_params(length=0,pad=9)
            for a,nums in enumerate(values):
                for b,n in enumerate(nums):
                    ax.text(b,a,str(n),ha='center',va='center',weight='bold',color='#ffffff' if n/mx>.68 else '#163539',fontsize=13)
            for s in ax.spines.values():s.set_visible(False)
            ax.set_title(('EJEMPLO SIMULADO   /   ' if d.get('simulado') else '')+'Estudios únicos por tema y desenlace',loc='left',pad=16,fontsize=13,color='#113844')
            ax.set_xlabel('Cobertura del conjunto revisado. Las celdas pueden compartir estudios.',fontsize=9,labelpad=14)
            for ext in ['png','svg']:
                fig.savefig(out/('mapa-%02d-%02d.'%(1+i//10,1+j//6)+ext),dpi=220,bbox_inches='tight',pad_inches=.25)
            plt.close(fig)
def safe(v):
    return "'"+v if v.lstrip().startswith(('=','+','-','@')) else v
def dashboard(d,out):
    source=json.dumps(d,ensure_ascii=False).replace('<',r'\u003c').replace('>',r'\u003e').replace('&',r'\u0026')
    page=r"""<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Einstein · Explorador de evidencia</title><style>
*{box-sizing:border-box}body{margin:0;font:15px/1.5 system-ui;color:#173443;background:#f4f7f6}header{background:#0f3341;color:white;padding:32px 5% 26px}h1{font:normal clamp(26px,3vw,43px)/1.1 Georgia;max-width:1000px;margin:14px 0}small{letter-spacing:2px;color:#83dfc9;font-weight:bold}main{margin:22px 5% 40px}#metrics{display:flex;gap:30px;flex-wrap:wrap}b{font-size:26px;color:#076960;margin-right:6px}h2{font-size:19px;margin:24px 0 8px}#filters{display:flex;gap:9px;flex-wrap:wrap;align-items:end;margin:18px 0}label{font-size:12px;flex:1;min-width:135px}select,input,button{padding:9px;border:1px solid #b3c9ca;border-radius:5px;background:white;color:inherit;font:inherit;max-width:100%}select,input{width:100%;display:block;height:40px;font-size:14px}button{background:#116c65;color:#fff;cursor:pointer}details,.matrix{background:white;border:1px solid #d4e3e2;margin:8px 0;border-radius:7px}summary{cursor:pointer;padding:15px}article{padding:0 16px 16px;overflow-wrap:anywhere}article p{margin:7px 0}a{color:#06665e}.matrix{overflow:auto;max-height:440px}table{border-collapse:collapse;width:100%;font-size:14px}td,th{padding:10px;border:2px solid white;text-align:center}th{background:#edf2f2}th:first-child{text-align:left}td{font-weight:700}#note{font-size:13px}#warn{color:#fcd6ac;font-weight:bold}footer{margin:22px 0;color:#3e6269}
</style><header><small>LESTARK EINSTEIN &nbsp; / &nbsp; EVIDENCIA</small><div id="warn"></div><h1 id="title"></h1><div id="scope"></div></header><main><div id="metrics" aria-live="polite"></div><div id="filters"></div><h2>Cobertura por desenlace</h2><div id="note">Cada celda cuenta estudios únicos. Un estudio puede aparecer en varias celdas. El color indica cantidad, no eficacia.</div><div class="matrix" id="matrix"></div><h2>Resultados y fuentes</h2><div id="records"></div><footer>Abre un resultado para consultar el diseño, las limitaciones y la referencia. La valoración de calidad proviene de la revisión.</footer></main>
<script type="application/json" id="data">@@</script><script>
const d=JSON.parse(document.getElementById('data').textContent),rows=d.resultados,src=d.fuentes,el=k=>document.getElementById(k),uniq=x=>Array.from(new Set(x)),keys={tema:'Tema',desenlace:'Desenlace',anio:'Año',calidad:'Calidad',contexto:'Contexto'},sel={};
function add(p,k,t){let x=document.createElement(k);x.textContent=t||'';p.append(x);return x}
function val(r,k){return k==='anio'?src[r.publicacion].anio:r[k]}
el('title').textContent=d.titulo;el('scope').textContent=d.alcance;if(d.simulado)el('warn').textContent='DATOS SIMULADOS · SOLO DEMOSTRACIÓN';
let q=add(add(el('filters'),'label','Texto libre'),'input');q.type='search';q.placeholder='Autor, ID…';q.oninput=draw;
for(const [k,t] of Object.entries(keys)){let s=sel[k]=add(add(el('filters'),'label',t),'select');add(s,'option','Todos').value='';for(let a of uniq(rows.map(r=>val(r,k))).sort())add(s,'option',a).value=a;s.onchange=draw}
add(el('filters'),'button','Limpiar').onclick=()=>{q.value='';Object.values(sel).forEach(s=>s.value='');draw()};
function norm(t){return t.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase()}
function draw(){let a=rows.filter(r=>Object.keys(sel).every(k=>!sel[k].value||sel[k].value===val(r,k))&&norm([...Object.values(r),...Object.values(src[r.publicacion])].join(' ')).includes(norm(q.value.trim())));
for(let k of ['metrics','matrix','records'])el(k).replaceChildren();for(let [n,t] of [[uniq(a.map(r=>r.estudio)).length,'estudios'],[uniq(a.map(r=>r.publicacion)).length,'publicaciones'],[a.length,'resultados']]){let x=add(el('metrics'),'div');add(x,'b',String(n));x.append(n===1?t.slice(0,-1):t)}
if(!a.length){add(el('records'),'p','No se encontraron resultados. Prueba otros filtros.');return}
let table=add(el('matrix'),'table'),head=add(table,'tr'),cols=uniq(a.map(r=>r.desenlace)).sort();add(head,'th','Tema');for(let x of cols)add(head,'th',x);
let by=new Map();for(let r of a){let k=JSON.stringify([r.tema,r.desenlace]);if(!by.has(k))by.set(k,new Set());by.get(k).add(r.estudio)}
let mx=Math.max(...Array.from(by.values(),v=>v.size));for(let y of uniq(a.map(r=>r.tema)).sort()){let tr=add(table,'tr');add(tr,'th',y);for(let x of cols){let ids=by.get(JSON.stringify([y,x]))||new Set(),n=ids.size,cell=add(tr,'td',String(n));cell.style.background='rgba(36,177,149,'+(0.055+n/mx*.52)+')';cell.title=Array.from(ids).join(', ')}}
for(let r of a){let s=src[r.publicacion],box=add(el('records'),'details');add(box,'summary',r.id+' · '+r.tema+' / '+r.desenlace+' — '+r.resultado);let p=add(box,'article');for(let [k,v] of [['Estudio',r.estudio],['Contexto',r.contexto],['Limitación',r.limitacion],['Calidad',r.calidad],['Fuente',r.publicacion+' · '+s.referencia],['Ubicación',r.localizador]]){let line=add(p,'p');add(line,'strong',k+' · ');line.append(v)}
if(/^https?:\/\//i.test(s.url)){let link=add(p,'a','Consultar original ↗');link.href=s.url;link.rel='noopener noreferrer';link.target='_blank'}}}draw()
</script></html>"""
    (out/'explorador.html').write_text(page.replace('@@',source),encoding='utf-8')


def tables(d,out):
    from openpyxl import Workbook
    from openpyxl.styles import Font,PatternFill,Alignment
    from openpyxl.utils import get_column_letter
    wb=Workbook();wb.remove(wb.active)
    for label,rows in [('Evidencia',d['resultados']),('Fuentes',refs(d)),('Busqueda',d.get('busqueda')),('Cribado',d.get('cribado')),('Relaciones',d.get('relaciones'))]:
        if not rows: continue
        ws=wb.create_sheet(label);cols=list(dict.fromkeys(k for r in rows for k in r));ws.append(cols)
        for row in rows:ws.append([row.get(k,'') for k in cols])
        ws.freeze_panes='B2';ws.sheet_view.showGridLines=False;ws.auto_filter.ref=ws.dimensions
        widths=[min(65,max(15,max(len(str(v.value)) for v in col)+2)) for col in ws.columns]
        for j,w in enumerate(widths,1):ws.column_dimensions[get_column_letter(j)].width=w
        for i,row in enumerate(ws,1):
            n=1
            for c,w in zip(row,widths):
                c.data_type='s'
                c.font=Font(name='Calibri',size=11,bold=i==1,color='FFFFFF' if i==1 else '123B42')
                c.fill=PatternFill('solid',fgColor='103E4C' if i==1 else ('EAF5F2' if i%2==0 else 'FFFFFF'))
                c.alignment=Alignment(wrap_text=True,vertical='center')
                n=max(n,len(textwrap.wrap(str(c.value),max(7,int(w*.77)))))
            ws.row_dimensions[i].height=min(408,16*n+13)
    wb.save(out/'evidencia.xlsx')
    def bib(s):
        return ''.join('\\'+c if c in '#%&_{}$' else c if c!='\\' else r'\textbackslash{}' for c in s.replace('\n',' '))
    entries=[]
    for k,r in d['fuentes'].items():
        tags={'author':r['autores'],'title':r['titulo'],'year':r['anio'],'journal':r['fuente'],'url':r['url']}
        for key in ['doi','volume','number','pages','publisher']:
            if r.get(key):tags[key]=r[key]
        kind='article' if r['fuente']!='NR' else 'misc'
        entries.append('@'+kind+'{'+k+',\n'+',\n'.join('  '+a+' = {'+bib(str(v))+'}' for a,v in tags.items() if v not in ('NR','s. f.'))+'\n}')
    (out/'referencias.bib').write_text('\n\n'.join(entries)+'\n',encoding='utf-8')
def report(d,out):
    from docx import Document
    from docx.shared import Pt,Cm,RGBColor
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.colors import HexColor
    from reportlab.platypus import SimpleDocTemplate,Paragraph,Image,PageBreak
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from matplotlib import font_manager as fm
    from PIL import Image as PImage
    for name,weight in [('NormalDS','normal'),('BoldDS','bold')]:
        path=fm.findfont(fm.FontProperties(family='DejaVu Sans',weight=weight))
        pdfmetrics.registerFont(TTFont(name,path))
    doc=Document();sec=doc.sections[0]
    sec.page_height=Cm(29.7);sec.page_width=Cm(21);sec.left_margin=sec.right_margin=Cm(2.3)
    sec.top_margin=sec.bottom_margin=Cm(2.4)
    badge='EINSTEIN   /   '+('DEMOSTRACIÓN CON DATOS SIMULADOS' if d.get('simulado') else 'SÍNTESIS DE EVIDENCIA')
    hdr=sec.header.paragraphs[0].add_run(badge);hdr.font.size=Pt(9);hdr.bold=True;hdr.font.color.rgb=RGBColor.from_string('08766B')
    pdf=SimpleDocTemplate(str(out/'informe.pdf'),pagesize=A4,leftMargin=64,rightMargin=64,topMargin=72,bottomMargin=62,title=d['titulo'])
    story=[]
    props={'title':('Title',21,'133C4B'),'h':('Heading 1',14,'096D64'),'text':('Normal',10,'233F4D'),'note':('Caption',9,'42626B')}
    for style,size,color in props.values():
        f=doc.styles[style].font;f.name='Calibri';f.size=Pt(size+1);f.color.rgb=RGBColor.from_string(color)
        doc.styles[style].paragraph_format.space_after=Pt(7)
    def add(t,key='text'):
        style,size,color=props[key];bold=key in ('title','h')
        doc.add_paragraph(t,style)
        ps=ParagraphStyle(key,fontName='BoldDS' if bold else 'NormalDS',fontSize=size,leading=size*1.42,textColor=HexColor('#'+color),spaceBefore=8 if key=='h' else 0,spaceAfter=8,keepWithNext=bold)
        story.append(Paragraph(html.escape(t).replace('\n','<br/>'),ps))
    def trim(c,_):
        c.saveState();c.setFont('BoldDS',8);c.setFillColor(HexColor('#08766B'));c.drawString(64,799,badge)
        c.setStrokeColor(HexColor('#BDDAD7'));c.line(64,788,A4[0]-64,788)
        c.setFont('NormalDS',8);c.drawRightString(A4[0]-64,34,'Lestark Einstein    /    '+str(c.getPageNumber()));c.restoreState()
    add(d['titulo'],'title');add(d['pregunta']);add(d['alcance'],'note')
    add('%s estudios    /    %s publicaciones    /    %s resultados'%counts(d['resultados']),'note')
    idx={r['id']:r for r in d['resultados']}
    for s in d['secciones']:
        add(s['titulo'],'h');add(s['texto'])
        if s['ids']:add('Evidencia    '+', '.join(k+' · '+idx[k]['publicacion'] for k in s['ids']),'note')
    add('Mapa de evidencia','h')
    for i,p in enumerate(sorted(out.glob('mapa-*.png')),1):
        with PImage.open(p) as im:w,h=im.size
        scale=min(444/w,460/h)
        doc.add_picture(str(p),width=Pt(w*scale));story.append(Image(str(p),width=w*scale,height=h*scale))
        add('Figura %d. Un estudio puede contribuir a varias celdas. El cero indica ausencia de estudios en esta selección.'%i,'note')
    doc.add_page_break();story.append(PageBreak());add('Resultados y límites','title')
    for r in d['resultados']:
        add(r['id']+'   /   '+r['tema']+' · '+r['desenlace'],'h')
        add(r['contexto']+'  '+r['resultado']);add('Limitación. '+r['limitacion'])
        add('Estudio '+r['estudio']+'    /    '+r['publicacion']+' · '+r['localizador']+'    /    '+r['calidad'],'note')
    add('Referencias','h')
    for k,r in sorted(d['fuentes'].items(),key=lambda pair:pair[1]['autores']):add('['+k+']  '+r['referencia'])
    doc.save(out/'informe.docx');pdf.build(story,onFirstPage=trim,onLaterPages=trim)
def slides(d,out):
    from pptx import Presentation
    from pptx.util import Inches,Pt
    from pptx.dml.color import RGBColor
    from PIL import Image
    prs=Presentation();prs.slide_width=Inches(13.33);prs.slide_height=Inches(7.5)
    def box(slide,s,x,y,w,h,size,color):
        t=slide.shapes.add_textbox(Inches(x),Inches(y),Inches(w),Inches(h)).text_frame
        t.word_wrap=True;t.text=s
        for p in t.paragraphs:
            p.font.name='Calibri';p.font.size=Pt(size);p.font.color.rgb=RGBColor.from_string(color);p.font.bold=size>26
    def frame(title):
        a=prs.slides.add_slide(prs.slide_layouts[6])
        box(a,'EINSTEIN   /   '+('SIMULACIÓN' if d.get('simulado') else 'SÍNTESIS')+'     ·     %02d'%len(prs.slides),.7,.37,12,.42,13,'08766B')
        box(a,title,.7,1.1,11.9,1.42,29 if len(title)<93 else 22,'103B4B')
        return a
    for s in [dict(titulo=d['titulo'],texto=d['pregunta']+'\n'+d['alcance'],ids=[])]+d['secciones']:
        for chunk in textwrap.wrap(s['texto'],315):
            a=frame(s['titulo']);box(a,chunk,.7,2.75,11.85,3.2,21,'28424C')
            box(a,('Evidencia   /   '+', '.join(s['ids'])) if s['ids'] else 'Lestark Einstein',.7,6.45,11.85,.8,12,'08766B')
    for p in sorted(out.glob('mapa-*.png')):
        with Image.open(p) as im:w,h=im.size
        f=min(11.7/w,4.9/h)
        a=frame('Cobertura del conjunto revisado');a.shapes.add_picture(str(p),Inches((13.33-w*f)/2),Inches(2.1),width=Inches(w*f))
    prs.save(out/'sintesis.pptx')
def run():
    p=argparse.ArgumentParser(description='Lestark Einstein V4 · '+MODE)
    p.add_argument('entrada',type=Path);p.add_argument('salida',type=Path)
    p.add_argument('--pptx',action='store_true')
    args=p.parse_args()
    d=valid(json.loads(args.entrada.read_text('utf-8-sig')))
    out=args.salida
    require(not out.exists() or (out.is_dir() and not any(out.iterdir())),'Elige una carpeta de salida nueva o vacía.')
    out.mkdir(parents=True,exist_ok=True)
    if MODE in ('report','dashboard'):dashboard(d,out)
    if MODE in ('report','mapping'):coverage(d,out)
    if MODE=='report':
        tables(d,out);report(d,out)
        (out/'revision.json').write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
        if args.pptx:slides(d,out)
        shutil.copyfile(__file__,out/'crear.py')
        from importlib.metadata import version
        deps=['matplotlib','reportlab','python-docx','openpyxl','pillow']+(['python-pptx'] if args.pptx else [])
        (out/'requirements.txt').write_text('\n'.join(k+'=='+version(k) for k in deps)+'\n',encoding='utf-8')
        (out/'reproducir.txt').write_text('Python '+sys.version.split()[0]+'\npython -m pip install -r requirements.txt\npython crear.py revision.json nueva_salida'+(' --pptx' if args.pptx else '')+'\n',encoding='utf-8')
        files=sorted(out.iterdir())
        (out/'SHA256.txt').write_text(''.join(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+f.name+'\n' for f in files),encoding='utf-8')
        with zipfile.ZipFile(out/'reproducibilidad.zip','w',zipfile.ZIP_DEFLATED) as z:
            for f in files+[out/'SHA256.txt']:z.write(f,f.name)
    print('Resultados en',out.resolve())
if __name__=='__main__': run()

