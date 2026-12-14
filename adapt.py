"""Template-native OOXML assembly. Paths are relative to the current directory."""
import json, sys, hashlib, posixpath as pp, re
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from copy import deepcopy
from lxml import etree as E
from PIL import Image
N=dict(p='http://schemas.openxmlformats.org/presentationml/2006/main',
       a='http://schemas.openxmlformats.org/drawingml/2006/main',
       r='http://schemas.openxmlformats.org/officeDocument/2006/relationships',
       ct='http://schemas.openxmlformats.org/package/2006/content-types',
       rel='http://schemas.openxmlformats.org/package/2006/relationships')
def tag(s):
    k,v=s.split(':')
    return '{'+N[k]+'}'+v
def add(root,s,**attrs):
    return E.SubElement(root,tag(s),**attrs)
def xml(r):
    return E.tostring(r,encoding='UTF-8',xml_declaration=True,standalone=True)
def read(f):
    return json.loads(Path(f).read_text(encoding='utf-8-sig'))
def sha(f):
    return hashlib.sha256(Path(f).read_bytes()).hexdigest()
def relfile(s):
    return pp.join(pp.dirname(s),'_rels',pp.basename(s)+'.rels')
def links(d,s):
    return {a.get('Id'):(a.get('Type').split('/')[-1],pp.normpath(pp.join(pp.dirname(s),a.get('Target'))).lstrip('/'))
            for a in E.fromstring(d[relfile(s)]) if a.get('TargetMode')!='External'}
def target(d,s,t):
    return next((v for k,v in links(d,s).values() if k==t),None)
def package(f):
    with ZipFile(f) as z:
        return {k:z.read(k) for k in z.namelist()}
P='ppt/presentation.xml'
C='[Content_Types].xml'
def ordered(d):
    rel=links(d,P)
    return [rel[e.get(tag('r:id'))][1] for e in E.fromstring(d[P]).findall('p:sldIdLst/p:sldId',N)]
def shapes(root):
    return root.find('p:cSld/p:spTree',N).xpath('./p:sp|./p:pic|./p:graphicFrame|./p:grpSp',namespaces=N)
def ph(s):
    return s.find('./*/p:nvPr/p:ph',N)
def key(s):
    x=ph(s)
    return x.get('idx','0') if x is not None else '#'+s.find('./*/p:cNvPr',N).get('id')
def kind(s):
    return ph(s).get('type','obj') if ph(s) is not None else E.QName(s).localname
def geom(s):
    x=s.find('./p:spPr/a:xfrm',N)
    if x is None: x=s.find('./p:xfrm',N)
    if x is not None:
        a,b=x.find('a:off',N),x.find('a:ext',N)
        if a is not None and b is not None:
            return [int(a.get('x')),int(a.get('y')),int(b.get('cx')),int(b.get('cy'))]
def box(s,anc):
    g=geom(s)
    if g or ph(s) is None: return g
    typ={'ctrTitle':'title','obj':'body','subTitle':'body','pic':'body'}.get(kind(s),kind(s))
    for root in anc:
        for x in shapes(root):
            if ph(x) is None: continue
            if (key(x)==key(s) if root.tag==tag('p:sldLayout') else kind(x)==typ):
                if geom(x): return geom(x)
def txt(s):
    return ' '.join(s.xpath('.//a:t/text()',namespaces=N))
def inspect(d):
    print('canvas EMU',dict(E.fromstring(d[P]).find('p:sldSz',N).attrib))
    for f in sorted(k for k in d if re.fullmatch(r'ppt/slideLayouts/slideLayout\d+\.xml',k))+ordered(d):
        r=E.fromstring(d[f])
        layout=target(d,f,'slideLayout')
        master=target(d,layout or f,'slideMaster')
        anc=[E.fromstring(d[k]) for k in [layout,master] if k]
        print(f,r.find('p:cSld',N).get('name',''),layout or '',master)
        for s in shapes(r):
            print(key(s),kind(s),box(s,anc),txt(s)[:90])
def write(s,value,pt=None):
    body=s.find('p:txBody',N)
    if body is None: raise ValueError('Not a text shape '+key(s))
    old=body.findall('a:p',N)
    for p in old: body.remove(p)
    for i,line in enumerate(value.split('\n')):
        p=add(body,'a:p')
        if old:
            prev=old[min(i,len(old)-1)]
            prop=prev.find('a:pPr',N)
            if prop is not None: p.append(deepcopy(prop))
        r=add(p,'a:r')
        rp=add(r,'a:rPr')
        if ph(s) is None and old and prev.find('a:r/a:rPr',N) is not None:
            r.replace(rp,deepcopy(prev.find('a:r/a:rPr',N)))
            rp=r[0]
        if pt: rp.set('sz',str(round(pt*100)))
        add(r,'a:t').text=line
def tree(root):
    t=add(add(root,'p:cSld'),'p:spTree')
    nv=add(t,'p:nvGrpSpPr')
    add(nv,'p:cNvPr',id='1',name='')
    add(nv,'p:cNvGrpSpPr')
    add(nv,'p:nvPr')
    add(t,'p:grpSpPr')
    return t
def blank(t,slot,ident):
    s=add(t,'p:sp')
    nv=add(s,'p:nvSpPr')
    add(nv,'p:cNvPr',id=str(ident),name='Slot '+key(slot))
    add(add(nv,'p:cNvSpPr'),'a:spLocks',noGrp='1')
    add(nv,'p:nvPr').append(deepcopy(ph(slot)))
    add(s,'p:spPr')
    b=add(s,'p:txBody')
    add(b,'a:bodyPr')
    add(b,'a:lstStyle')
    return s
def relation(r,f,dest,t):
    rid='rId'+str(max([0]+[int(x.get('Id')[3:]) for x in r if x.get('Id','')[3:].isdigit()])+1)
    add(r,'rel:Relationship',Id=rid,Type=N['r']+'/'+t,Target=pp.relpath(dest,pp.dirname(f)))
    return rid
def picture(t,g,rid,ident,fig):
    if not g: raise ValueError('Specify box in EMU for '+fig['file'])
    x,y,w,h=g
    with Image.open(fig['file']) as im:
        iw,ih=im.size
    scale=min(w/iw,h/ih)
    a,b=round(iw*scale),round(ih*scale)
    q=add(t,'p:pic')
    n=add(q,'p:nvPicPr')
    add(n,'p:cNvPr',id=str(ident),name=fig['ref'],descr=fig.get('alt',fig['ref']))
    add(add(n,'p:cNvPicPr'),'a:picLocks',noChangeAspect='1')
    add(n,'p:nvPr')
    fill=add(q,'p:blipFill')
    add(fill,'a:blip').set(tag('r:embed'),rid)
    add(add(fill,'a:stretch'),'a:fillRect')
    sp=add(q,'p:spPr')
    tr=add(sp,'a:xfrm')
    add(tr,'a:off',x=str(x+(w-a)//2),y=str(y+(h-b)//2))
    add(tr,'a:ext',cx=str(a),cy=str(b))
    add(add(sp,'a:prstGeom',prst='rect'),'a:avLst')
def build(plan,out):
    d=package(plan['template'])
    orig=ordered(d)
    pres,rels,ct=map(lambda k:E.fromstring(d[k]),[P,relfile(P),C])
    ids=pres.find('p:sldIdLst',N)
    if ids is None:
        ids=E.Element(tag('p:sldIdLst'))
        pres.insert(pres.index(pres.find('p:sldSz',N)),ids)
    edit=plan.get('edit',False)
    if edit and len(orig)!=len(plan['pages']): raise ValueError('Edit requires one entry per existing slide')
    nm=target(d,P,'notesMaster')
    def save(f,r,rr,typ):
        d[f],d[relfile(f)]=xml(r),xml(rr)
        if not any(el.get('PartName')=='/'+f for el in ct):
            add(ct,'ct:Override',PartName='/'+f,ContentType='application/vnd.openxmlformats-officedocument.presentationml.'+typ+'+xml')
    if not nm:
        nm='ppt/notesMasters/notesMaster1.xml'
        nr=E.Element(tag('rel:Relationships'),nsmap={None:N['rel']})
        master=next(v for k,v in links(d,P).values() if k=='slideMaster')
        relation(nr,nm,target(d,master,'theme'),'theme')
        m=E.Element(tag('p:notesMaster'),nsmap={k:N[k] for k in 'par'})
        mt=tree(m)
        size=pres.find('p:notesSz',N)
        nw,nh=int(size.get('cx')),int(size.get('cy'))
        for j,typ in enumerate(['sldImg','body']):
            stub=E.Element(tag('p:sp'))
            add(add(add(stub,'p:nvSpPr'),'p:nvPr'),'p:ph',type=typ,idx=str(j))
            ms=blank(mt,stub,j+2)
            tr=add(ms.find('p:spPr',N),'a:xfrm')
            add(tr,'a:off',x=str(nw//10),y=str(nh*(1+9*j)//20))
            add(tr,'a:ext',cx=str(nw*8//10),cy=str(nh*2//5))
            add(ms.find('p:txBody',N),'a:p')
        m.append(deepcopy(E.fromstring(d[master]).find('p:clrMap',N)))
        save(nm,m,nr,'notesMaster')
        ml=E.Element(tag('p:notesMasterIdLst'))
        pres.insert(pres.index(pres.find('p:sldMasterIdLst',N))+1,ml)
        add(ml,'p:notesMasterId').set(tag('r:id'),relation(rels,P,nm,'notesMaster'))
    if not edit:
        for el in list(ids): ids.remove(el)
        for el in list(rels):
            if el.get('Type').endswith('/slide'): rels.remove(el)
        for el in pres.xpath('./p:custShowLst|.//*[local-name()="sectionLst"]',namespaces=N):
            el.getparent().remove(el)
        for k in list(d):
            if k.startswith(('ppt/slides/','ppt/notesSlides/')): del d[k]
        for el in list(ct):
            if el.get('PartName','').startswith(('/ppt/slides/','/ppt/notesSlides/')): ct.remove(el)
    for i,page in enumerate(plan['pages'],1):
        f=orig[i-1] if edit else 'ppt/slides/slide%d.xml'%i
        layout=target(d,f,'slideLayout') if edit else 'ppt/slideLayouts/slideLayout%s.xml'%page['layout']
        lr=E.fromstring(d[layout])
        master=E.fromstring(d[target(d,layout,'slideMaster')])
        slots={key(s):s for s in shapes(lr) if ph(s) is not None}
        if edit:
            root=E.fromstring(d[f])
            t=root.find('p:cSld/p:spTree',N)
            rr=E.fromstring(d[relfile(f)])
        else:
            root=E.Element(tag('p:sld'),nsmap={k:N[k] for k in 'par'})
            t=tree(root)
            add(add(root,'p:clrMapOvr'),'a:masterClrMapping')
            rr=E.Element(tag('rel:Relationships'),nsmap={None:N['rel']})
            relation(rr,f,layout,'slideLayout')
            add(ids,'p:sldId',id=str(255+i)).set(tag('r:id'),relation(rels,P,f,'slide'))
        existing={key(s):s for s in shapes(root)}
        ident=max(int(n.get('id')) for n in root.xpath('.//p:cNvPr',namespaces=N))
        for k,v in page['text'].items():
            ident+=1
            if k in existing: s=existing[k]
            elif k in slots: s=blank(t,slots[k],ident)
            else: raise ValueError(f'page {i}: unknown slot {k}, choose {list(slots)}')
            write(s,v,page.get('pt',{}).get(k))
        for fig in page.get('figures',[]):
            ident+=1
            g=fig.get('box') or box(slots[str(fig['slot'])],[master])
            path=Path(fig['file'])
            ext=path.suffix[1:].lower()
            if ext not in ('png','jpg','jpeg'): raise ValueError('Use PNG/JPEG')
            media='ppt/media/fit'+sha(path)[:20]+'.'+ext
            d[media]=path.read_bytes()
            if not any(el.get('Extension')==ext for el in ct):
                ct.insert(0,E.Element(tag('ct:Default'),Extension=ext,ContentType='image/'+('png' if ext=='png' else 'jpeg')))
            picture(t,g,relation(rr,f,media,'image'),ident,fig)
        nf=target(d,f,'notesSlide') if edit else None
        if nf:
            notes=E.fromstring(d[nf])
            nr=E.fromstring(d[relfile(nf)])
            body=next(s for s in shapes(notes) if kind(s)=='body')
        else:
            nf='ppt/notesSlides/notesSlide%d.xml'%i
            while nf in d: nf=nf.replace('.xml','0.xml')
            relation(rr,f,nf,'notesSlide')
            notes=E.Element(tag('p:notes'),nsmap={k:N[k] for k in 'par'})
            nt=tree(notes)
            nr=E.Element(tag('rel:Relationships'),nsmap={None:N['rel']})
            relation(nr,nf,f,'slide')
            if nm: relation(nr,nf,nm,'notesMaster')
            for j,typ in enumerate(['sldImg','body']):
                stub=E.Element(tag('p:sp'))
                add(add(add(stub,'p:nvSpPr'),'p:nvPr'),'p:ph',type=typ,idx=str(j))
                body=blank(nt,stub,j+2)
                if j==0: add(body.find('p:txBody',N),'a:p')
        write(body,page['notes']+'\n'+'\n'.join(page['sources']))
        save(nf,notes,nr,'notesSlide')
        save(f,root,rr,'slide')
    d[P],d[relfile(P)],d[C]=map(xml,[pres,rels,ct])
    if Path(out).resolve()==Path(plan['template']).resolve(): raise ValueError('Protect original')
    tmp=Path(str(out)+'.tmp')
    with ZipFile(tmp,'w',ZIP_DEFLATED) as z:
        for k,v in d.items(): z.writestr(k,v)
    tmp.replace(out)
if __name__=='__main__':
    if sys.argv[1]=='inspect': inspect(package(sys.argv[2]))
    else: build(read(sys.argv[2]),sys.argv[3])
