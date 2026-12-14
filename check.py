"""Run after rendering. Flags candidates for review, never certifies scientific accuracy."""
from adapt import *
import subprocess, shutil, unicodedata, platform
from io import BytesIO
def norm(s):
    return ''.join(unicodedata.normalize('NFKC',s).split()).replace('\u00ad','')
def pdf_pages(pdf,folder):
    try:
        import fitz
    except ImportError:
        info=subprocess.check_output(['pdfinfo',pdf]).decode(errors='replace')
        n=int(re.search(r'Pages:\s*(\d+)',info).group(1))
        subprocess.run(['pdftoppm','-scale-to','1500','-png',pdf,str(folder/'page')],check=True)
        if shutil.which('pdftotext'):
            return [{'text':subprocess.check_output(['pdftotext','-f',str(j),'-l',str(j),pdf,'-']).decode(errors='replace')} for j in range(1,n+1)]
        try:
            import pdfplumber
        except ImportError:
            return [{} for j in range(n)]
        with pdfplumber.open(pdf) as doc:
            return [dict(text=p.extract_text() or '',images=len(p.images),
                         fonts=sorted({c['fontname'] for c in p.chars})) for p in doc.pages]
    with fitz.open(pdf) as doc:
        pages=[]
        for i,p in enumerate(doc):
            p.get_pixmap(matrix=fitz.Matrix(2,2)).save(str(folder/f'page-{i+1}.png'))
            pages.append(dict(text=p.get_text(),fonts=sorted(set(x[3] for x in p.get_fonts())),images=len(p.get_image_info())))
        return pages
def audit(plan,deck,pdf,folder):
    folder.mkdir(parents=True,exist_ok=True)
    d=package(deck)
    base=package(plan['template'])
    slides=ordered(d)
    report=dict(python=platform.python_version(),files={str(k):sha(k) for k in [plan['template'],deck]+plan.get('inputs',[]) if Path(k).is_file()},issues=[],pages=[])
    issues=report['issues']
    try:
        preview=pdf_pages(pdf,folder)
        report['files'][pdf]=sha(pdf)
        if Path(pdf).stat().st_mtime<Path(deck).stat().st_mtime: issues.append('PDF predates deck')
    except Exception as ex:
        issues.append('render unavailable '+str(ex))
        preview=[]
    report['counts']=[len(plan['pages']),len(slides),len(preview)]
    if len(set(report['counts']))!=1: issues.append('plan/deck/pdf page mismatch')
    for k in base:
        if k.startswith(('ppt/slideMasters/','ppt/slideLayouts/','ppt/theme/')) and d.get(k)!=base[k]:
            issues.append('template part changed '+k)
    size=E.fromstring(d[P]).find('p:sldSz',N)
    W,H=[int(size.get(a)) for a in ['cx','cy']]
    for i,f in enumerate(slides):
        row=plan['pages'][i] if i<len(plan['pages']) else {}
        view=preview[i] if i<len(preview) else {}
        flags=[]
        p=dict(page=i+1,slide=f,issues=flags,evidence=row.get('sources'),claim=row.get('claim'),changes=row.get('changes'),uncertainty=row.get('uncertainty'),objects=[],fonts=view.get('fonts'))
        report['pages'].append(p)
        try:
            lr=p['layout']=target(d,f,'slideLayout')
            mr=p['master']=target(d,lr,'slideMaster')
            p['theme']=target(d,mr,'theme')
            if row.get('layout') and lr!=f"ppt/slideLayouts/slideLayout{row['layout']}.xml": flags.append('wrong layout')
            anc=[E.fromstring(d[k]) for k in [lr,mr]]
            r=E.fromstring(d[f])
            text=txt(r)
            notes=target(d,f,'notesSlide')
            nt=txt(E.fromstring(d[notes])) if notes else ''
            if not row.get('sources') or not row.get('notes'): flags.append('missing evidence or cue')
            for s in [row.get('notes','')]+row.get('sources',[]):
                if norm(s) not in norm(nt): flags.append('missing from notes '+s[:60])
            if 'text' not in view: flags.append('PDF text unchecked')
            for k,v in row.get('text',{}).items():
                if norm(v) not in norm(text): flags.append('deck text mismatch '+k)
                if 'text' in view and norm(v) not in norm(view['text']): flags.append('inspect PDF text '+k)
            for part in [f,lr,mr,notes]:
                if part:
                    for typ,path in links(d,part).values():
                        if path not in d: flags.append('broken '+path)
            images=[]
            for s in shapes(r):
                g=box(s,anc)
                k=key(s)
                obj=dict(key=k,kind=kind(s),box=g)
                if ph(s) is not None and not any(key(a)==k for a in shapes(anc[0])): flags.append('check placeholder '+k)
                if g:
                    x,y,w,h=g
                    if min(x,y)<-12700 or x+w>W+12700 or y+h>H+12700: flags.append('outside '+k)
                    for a in p['objects']:
                        if not a['box']: continue
                        u,v,m,n=a['box']
                        area=max(0,min(x+w,u+m)-max(x,u))*max(0,min(y+h,v+n)-max(y,v))
                        if area>0.05*min(w*h,m*n): flags.append('review overlap '+a['key']+'/'+k)
                else: flags.append('unknown geometry '+k)
                p['objects'].append(obj)
                if kind(s)=='pic':
                    rid=s.find('.//a:blip',N).get(tag('r:embed'))
                    blob=d[links(d,f)[rid][1]]
                    images.append(hashlib.sha256(blob).hexdigest())
                    if g and not s.xpath('.//a:srcRect',namespaces=N):
                        with Image.open(BytesIO(blob)) as im:
                            if abs(w*im.height/max(1,h*im.width)-1)>.01: flags.append('aspect '+k)
                            obj['ppi']=round(im.width*914400/max(1,w))
            for a in row.get('figures',[]):
                if sha(a['file']) not in images: flags.append('missing image '+a['file'])
                if norm(a['ref']) not in norm(text): flags.append('no visible reference '+a['ref'])
            if view.get('images',len(images))<len(images): flags.append('check rendered pictures')
        except Exception as ex: flags.append('incomplete inspection '+repr(ex))
    (folder/'audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print('plan/deck/pdf',report['counts'],issues)
    for p in report['pages']:
        if p['issues']: print(p['page'],p['issues'])
    return int(bool(issues or any(p['issues'] for p in report['pages'])))
if __name__=='__main__':
    sys.exit(audit(read(sys.argv[1]),sys.argv[2],sys.argv[3],Path(sys.argv[4])))
