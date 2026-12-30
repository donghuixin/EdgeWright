"""Read a single JLCEDA Pro v3 .epcb2 document into board-local mm.

The parser accepts bytes, never a path, and makes no file or network calls.
Scope: single outline, rect/oval/ellipse pads, through vias, straight
tracks and SOLID copper regions. Render geometry is for viewing only. A missing
fill has no assumed copper. Recheck native DRC and refill after editing.
"""
from collections import defaultdict
import hashlib
import json
import math

MM = .0254
_MAX_BYTES = 48 * 1024 * 1024

def _round(x, places=4):
    if not math.isfinite(x) or abs(x) > 100000:
        raise ValueError('超出预览坐标范围')
    return round(x, places) or 0

def _read(raw):
    docs = defaultdict(lambda: defaultdict(dict))
    active = None
    wanted = {'META','LAYER','LAYER_PHYS','COMPONENT','PAD_NET','ATTR',
              'PAD','LINE','VIA','FILL','POLY','POUR','POURED','ARC'}
    for i, line in enumerate(raw.decode('utf-8-sig').splitlines()):
        if not line.strip():
            continue
        if i > 220000:
            raise ValueError('工程记录过多')
        h, val = line.split('||', 1)
        val = val.removesuffix('|')
        header = json.loads(h)
        t = header['type']
        if t == 'DOCHEAD':
            d = json.loads(val)
            active = (d['docType'], d['uuid'])
        elif active and active[0] in ('PCB','FOOTPRINT') and t in wanted:
            if active[0]=='FOOTPRINT' and t not in ('PAD','POLY'):
                continue
            k = header['id']
            if val:
                docs[active][t][k] = json.loads(val)
            else:
                docs[active][t].pop(k, None)
    board, = [d for (kind, _),d in docs.items() if kind == 'PCB']
    footprints = {key: d for (kind, key),d in docs.items() if kind == 'FOOTPRINT'}
    return board, footprints

def _path(a,scale,step=11):
    if a[0]=='CIRCLE':
        _, x, y, r = a
        return [(scale*(x+r*math.cos(j*math.pi/24)), -scale*(y+r*math.sin(j*math.pi/24)))
                for j in range(49)]
    x,y = a[:2]
    pts=[(x * scale, -y * scale)]
    i=2
    while i<len(a):
        if a[i]=='L':
            i+=1
        if a[i]=='ARC':
            angle,X,Y = a[i+1:i+4]
            i+=4
            if not 0.00001 < abs(angle) < 360:
                raise ValueError('无效圆弧角')
            theta=math.radians(angle)
            k=.5/math.tan(theta*.5)
            cx,cy=.5*(x+X)-(Y-y)*k,.5*(y+Y)+(X-x)*k
            count=math.ceil(abs(angle)/step)
            for j in range(1,count):
                arg=theta*j/count
                co,si=math.cos(arg),math.sin(arg)
                pts.append((scale*(cx+co*(x-cx)-si*(y-cy)),
                           -scale*(cy+si*(x-cx)+co*(y-cy))))
        else:
            X,Y=a[i:i+2]
            i+=2
        pts.append((X * scale, -Y * scale))
        x,y=X,Y
    return pts

def _dimensions(w,h,angle):
    if not math.isclose(angle%90,0,abs_tol=1e-5):
        raise ValueError('此版本仅支持正交封装与焊盘')
    return (_round(h*MM),_round(w*MM)) if round(angle/90)%2 else (_round(w*MM),_round(h*MM))


_CRITICAL = {'CLK_50M','PB_SCLK','PB_SCLK_F','P4_PCLK','P4_USB_DM',
             'P4_USB_DP','PA_SCLK','PA_SCLK_F','FSPI_SCLK'}


def _missing(s, t, fills):
    """Intervals of [s,t] outside the union of polygons. Even-odd per fill."""
    x,y=s
    dx,dy=t[0]-x,t[1]-y
    d2=dx*dx+dy*dy
    if d2 < 1e-16:
        return
    x0,x1=sorted((x,t[0]))
    y0,y1=sorted((y,t[1]))
    covered=[]
    for fill in fills:
        hits=[]
        for (left,top,right,bottom),pts in fill:
            if x1<left or x0>right or y1<top or y0>bottom:
                continue
            u,v=pts[-1]
            p=(u-x)*dx+(v-y)*dy
            h=(v-y)*dx-(u-x)*dy
            for u,v in pts:
                q=(u-x)*dx+(v-y)*dy
                k=(v-y)*dx-(u-x)*dy
                if (h>0)!=(k>0):
                    hits.append((p+(q-p)*h/(h-k))/d2)
                if abs(h)<1e-13 and abs(k)<1e-13:
                    covered.append((min(p,q)/d2,max(p,q)/d2))
                p,h=q,k
        hits.sort()
        covered.extend(zip(hits[::2],hits[1::2]))
    pos=0.
    for start,end in sorted(covered):
        if end<=pos:
            continue
        if start>pos:
            yield pos,min(start,1.)
        pos=max(pos,end)
        if pos>=1.:
            return
    if pos<1.:
        yield pos,1.


def _ground_check(pcb,layers,n,copper,x0,y0,warnings):
    """A drawing-level projection, not a field simulation or electrical sign-off."""
    routes=[]
    for row in pcb['LINE'].values():
        net=row.get('netName')
        if net in _CRITICAL:
            ly=layers[row['layerId']]
            if ly not in (1,3,n-2,n) or n not in (4,6,8):
                warnings.append('参考层分配已变化，未计算地铜投影')
                return [],{}
            s=(row['startX']*MM,-row['startY']*MM)
            t=(row['endX']*MM,-row['endY']*MM)
            routes.append((net,ly,2 if ly in (1,3) else n-1,s,t))
    if not routes:
        return [],{}
    gnd=defaultdict(list)
    complexity=0
    for key,z in pcb['POUR'].items():
        ly=layers[z['layerId']]
        if z.get('netName')!='GND' or ly not in (2,n-1):
            continue
        for info in copper.get(key,{}).get('pourFill',[]):
            rings=[]
            for a in info['path']:
                pts=_path(a,.254,1)
                complexity+=len(pts)
                if complexity>1000000 or complexity*len(routes)>125000000:
                    warnings.append('几何规模超出在线投影预算')
                    return [],{}
                xs,ys=zip(*pts)
                rings.append(((min(xs),min(ys),max(xs),max(ys)),pts))
            gnd[ly].append(rings)
    if any(ref not in gnd for _,_,ref,_,_ in routes):
        warnings.append('地铜区域未填充，未计算地铜投影')
        return [],{}
    gaps=[]
    summary={}
    for net,ly,ref,s,t in routes:
        stat=summary.setdefault(net,dict(total_mm=0.,uncovered_mm=0.))
        length=math.dist(s,t)
        stat['total_mm']+=length
        for a,b in _missing(s,t,gnd[ref]):
            missing=(b-a)*length
            stat['uncovered_mm']+=missing
            if missing>.00005:
                seg=[_round(u+(v-u)*k-start,5)for k in (a,b)for u,v,start in zip(s,t,(x0,y0))]
                gaps.append([net,ly,ref,*seg])
    return gaps,{k:{field:_round(v,6)for field,v in values.items()}for k,values in summary.items()}

def _board(raw,name,source):
    pcb, footprints=_read(raw)
    warnings=[]
    base=pcb['META'].get('META',{})
    layer_ids=[json.loads(k)[1] for k,b in pcb['LAYER'].items()
               if b.get('use') and b['layerType'] in ('TOP','BOTTOM','SIGNAL','PLANE','INNER_PLANE')]
    n=len(layer_ids)
    if n<2 or n>32 or min(layer_ids)!=1 or 2 not in layer_ids:
        raise ValueError('无法识别铜层结构')
    layers={1:1,2:n}
    for index,key in enumerate(sorted(set(layer_ids)-{1,2}),2):
        layers[key]=index
    edge, = [_path(b['path'],MM) for b in pcb['POLY'].values() if b['layerId']==11]
    x0,y0=(_round(min(row))for row in zip(*edge))
    wide,high=(_round(max(row)-off) for row,off in zip(zip(*edge),(x0,y0)))
    def xy(x,y):
        return [_round(x-x0),_round(y-y0)]
    outline=[xy(x,y)for x,y in edge]
    if wide<=0 or high<=0 or len(outline)<4 or outline[0]!=outline[-1]:
        raise ValueError('预览需要有效的闭合板框')
    if pcb['ARC'] or pcb['PAD']:
        raise ValueError('当前预览不支持独立圆弧走线或板级自由焊盘')
    holes=[]
    for b in pcb['FILL'].values():
        if b['layerId']==12:
            (code,x,y,r),=b['path']
            if code!='CIRCLE':
                raise ValueError('不支持的机械孔')
            holes.append([*xy(x*MM,-y*MM),_round(2*r*MM),_round(2*r*MM)])
    attrs=defaultdict(dict)
    for b in pcb['ATTR'].values():
        attrs[b['parentId']][b['key']]=b.get('value')
    by_pad, by_number={},{}
    for key,b in pcb['PAD_NET'].items():
        _,comp,num,pad=json.loads(key)
        net=str(b.get('padNet') or '').strip()
        if isinstance(pad,str):
            by_pad[comp,pad]=net
        by_number[comp,str(num)]=net
    components=[];pads=[];dnp=[];boxes=[];placed=set()
    for key,c in pcb['COMPONENT'].items():
        spec=attrs[key]
        ref=spec['Designator']
        if not isinstance(ref,str) or not ref or ref in placed:
            raise ValueError('缺少有效位号或位号重复')
        placed.add(ref)
        top=c['layerId']==1
        lyr=layers[c['layerId']]
        if lyr not in (1,n):
            raise ValueError('器件必须在外层')
        a=c['angle']%360
        _dimensions(1,1,a)
        X,Y=c['x']*MM,-c['y']*MM
        co,si=math.cos(math.radians(a)),math.sin(math.radians(a))
        def put(u,v):
            if not top:
                v=-v
            return xy(X+co*u+si*v,Y-si*u+co*v)
        fp=footprints[spec['Footprint']]
        bounds=[]
        for shape in fp['POLY'].values():
            if shape['layerId'] in (9,10):
                bounds.extend(put(u,v) for u,v in _path(shape['path'],MM))
        extents=[]
        for aid,p in fp['PAD'].items():
            num=str(p.get('num') or '')
            x,y=put(p['centerX']*MM,-p['centerY']*MM)
            turn=a+p.get('padAngle',0)
            pad=p['defaultPad']
            w,h=_dimensions(pad['width'],pad['height'],turn)
            hole=p.get('hole') or {}
            dw,dh=_dimensions(hole.get('width',0),hole.get('height',0),turn+(p.get('relativeAngle') or 0))
            if not num and not p.get('plated') and dw and dh:
                holes.append([x,y,dw,dh])
                continue
            net=by_pad.get((key,aid),by_number.get((key,num),''))
            style={'RECT':'rect','OVAL':'oval','ELLIPSE':'round'}[pad['padType']]
            face=0 if p['layerId']==12 else lyr
            pads.append([face,net,ref,num,x,y,w,h,style,dw,dh])
            extents.extend([(x-w/2,y-h/2),(x+w/2,y+h/2)])
        if not bounds:
            bounds=extents
            boxes.append(ref)
        if not bounds:
            raise ValueError('封装无可识别的轮廓或焊盘')
        xs,ys=zip(*bounds)
        box=[_round(k)for k in (min(xs),min(ys),max(xs),max(ys))]
        if str(spec.get('DNP','')).upper()=='YES':
            dnp.append(ref)
        components.append([ref,lyr,*xy(X,Y),a,str(spec.get('Value') or ''),*box])
    tracks=[];vias=[];zones=[]
    for row in pcb['LINE'].values():
        start,end=sorted([(row['startX']*MM,-row['startY']*MM),
                          (row['endX']*MM,-row['endY']*MM)])
        start,end=xy(*start),xy(*end)
        tracks.append([layers[row['layerId']],row.get('netName') or '',*start,*end,_round(row['width']*MM)])
    for row in pcb['VIA'].values():
        vias.append([row.get('netName') or '',*xy(row['centerX']*MM,-row['centerY']*MM),
                    _round(row['viaDiameter']*MM),_round(row['holeDiameter']*MM)])
    copper={json.loads(k)[1]:row for k,row in pcb['POURED'].items()}
    vertices=0
    for key,z in pcb['POUR'].items():
        paths=[]
        if key not in copper:
            warnings.append('未保存铺铜填充：'+str(z.get('name') or key))
        for fill in copper.get(key,{}).get('pourFill',[]):
            if fill['strokeWidth'] or not fill['fill']:
                raise ValueError('本预览只支持实心铺铜')
            for segments in fill['path']:
                ring=_path(segments,.254)
                vertices+=len(ring)
                if vertices>1200000:
                    raise ValueError('铺铜数据过大')
                paths.append([_round(c,3)for x,y in ring for c in (x-x0,y-y0)])
        zones.append([layers[z['layerId']],z.get('netName') or '',paths])
    nets=sorted(({p[1] for p in pads+tracks+zones}|{v[0] for v in vias})-{''})
    gaps,summary=_ground_check(pcb,layers,n,copper,x0,y0,warnings)
    return dict(name=name or base.get('title','PCB'),sha256=hashlib.sha256(raw).hexdigest(),
                source=source,width=wide,height=high,layers=n,outline=outline,components=sorted(components),
                pads=sorted(pads),tracks=sorted(tracks),vias=sorted(vias),holes=sorted(holes),zones=zones,
                nets=nets,dnp=sorted(dnp),origin=[x0,y0],padBoundRefs=sorted(boxes),
                thickness=_round(sum(p['thickness']for p in pcb['LAYER_PHYS'].values())),
                gapSegments=gaps,gapSummary=summary,warnings=warnings)

def parse_epcb(blob:bytes, name:str='', source:str='')->dict:
    """Decode one native PCB snapshot, no extrusion or electrical simulation."""
    if not isinstance(blob,bytes) or not 1<=len(blob)<=_MAX_BYTES:
        raise ValueError('请提供 48 MiB 以内的单个 epcb2 文件')
    try:
        return _board(blob,name,source)
    except (ValueError,KeyError,TypeError,AttributeError,IndexError,ArithmeticError,RecursionError) as exc:
        raise ValueError('无法预览该版本的嘉立创 PCB。'+str(exc)[:150]) from exc
