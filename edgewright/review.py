"""Local engineering deliverables and immutable checkpoints. Only registered IDs cross the API."""
import hashlib
import io
import json
import re
import time
import uuid
import zipfile
from collections import Counter
from pathlib import Path, PurePosixPath

from .catalog import clean, encode
from .company import Company, event

STAGES = ("schematic", "placement", "routing", "pour")
ROLES = {"schematic": "schematic", "placement": "layout", "routing": "routing", "pour": "routing"}
LABELS = dict(zip(STAGES, ["原理图", "布局", "布线", "铺铜"]))
EXT = {".eprj3", ".ecfg", ".esch2", ".epcb2"}
LIMIT = 96 * 1024 * 1024


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check_child(root, path):
    if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("工程路径已改变")
    return path


def members(data):
    """Only reconstruct editable native documents, never scripts or arbitrary archive paths."""
    result = {}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if len(z.infolist()) > 200 or sum(i.file_size for i in z.infolist()) > LIMIT:
            raise ValueError("工程过大")
        for item in z.infolist():
            p = PurePosixPath(item.filename)
            if (p.is_absolute() or str(p) != item.filename or ".." in p.parts
                    or p.suffix not in EXT or not re.fullmatch(r'[\w .\-/]+', item.filename)
                    or any(a.endswith((".", " ")) or Path(a).is_reserved() for a in p.parts)
                    or str(p).lower() in result):
                raise ValueError("工程包含未登记的文件")
            result[str(p).lower()] = (str(p), z.read(item))
    files = dict(result.values())
    if len([f for f in files if f.endswith('.eprj3') and '/' not in f]) != 1:
        raise ValueError("缺少工程入口")
    return files


def changes(before, after):
    refs = lambda g: {r[0]:r[1:5] for r in g['components']}
    a,b = refs(before),refs(after)
    moved = sorted(k for k in a.keys() & b.keys() if a[k] != b[k])
    def by_net(g):
        nets = Counter(tuple(row) for row in g['tracks'])
        nets.update(('via',n,*via) for n,*via in g['vias'])
        return nets
    old,new = by_net(before),by_net(after)
    minus,plus = old-new,new-old
    def pins(g):
        return Counter((p[2],p[3],p[1]) for p in g['pads'])
    def bounds(g):
        return sorted(r[0] for r in g['components'] if not (0<=r[2]<=g['width'] and 0<=r[3]<=g['height']))
    return dict(moved=moved, removed=sorted(a.keys()-b.keys()), added=sorted(b.keys()-a.keys()),
                removed_segments=sum(minus.values()), added_segments=sum(plus.values()),
                nets=sorted({str(k[1]) for k in (*minus,*plus)}), outside=bounds(after),
                pin_net_change=pins(before)!=pins(after), zones_changed=before['zones']!=after['zones'],
                layers_changed=before['layers']!=after['layers'])


class Review:
    def __init__(self, c):
        self.c = c
        self.dir = check_child(c.root, c.root/'design')
        self.manifest = self.dir/'catalog.json'

    def config(self):
        if not self.manifest.is_file():
            raise ValueError("此项目没有发布阶段产物")
        return json.loads(check_child(self.dir,self.manifest).read_text("utf8"))

    def store(self, data):
        key=digest(data)
        p=check_child(self.dir,self.dir/'objects'/key)
        p.parent.mkdir(exist_ok=True,parents=True)
        if not p.exists():
            with p.open('xb') as out:
                out.write(data)
        if digest(p.read_bytes())!=key:
            raise ValueError("文件摘要有变化，请重新核对")
        return key

    def asset(self, key):
        if not isinstance(key,str) or not re.fullmatch('[0-9a-f]{64}',key):
            raise ValueError("无效产物编号")
        p=check_child(self.dir,self.dir/'objects'/key)
        if not p.is_file():raise ValueError("未找到本项目的产物")
        data=p.read_bytes()
        if digest(data)!=key:raise ValueError("阶段产物已损坏")
        return data

    def branches(self, db):
        db.execute('CREATE TABLE IF NOT EXISTS design_forks(id TEXT PRIMARY KEY,body TEXT NOT NULL)')
        return [json.loads(r['body']) for r in db.execute('SELECT body FROM design_forks ORDER BY rowid DESC')]

    def snapshot(self,branch):
        base = self.asset(branch['snapshots'][0]['file'])
        expected = members(base)
        p = check_child(self.dir, self.dir/'work'/branch['id'])
        actual = {}
        for f in p.rglob('*'):
            if f.suffix not in EXT or not f.is_file():continue
            check_child(p,f)
            if f.stat().st_size > LIMIT:raise ValueError("文件过大")
            actual[f.relative_to(p).as_posix()] = f
        if set(actual)!=set(expected) or sum(q.stat().st_size for q in actual.values())>LIMIT:
            raise ValueError("图页或工程文件增删，请先核对工作副本，保留原存档")
        stream=io.BytesIO()
        with zipfile.ZipFile(stream,'w',zipfile.ZIP_DEFLATED) as z:
            for name,p in sorted(actual.items()):
                buf=p.read_bytes()
                if not buf:raise ValueError("保存尚未完成")
                t=zipfile.ZipInfo(name);t.compress_type=zipfile.ZIP_DEFLATED
                z.writestr(t,buf)
        return stream.getvalue()

    def capture(self, db, data, branches):
        b=next(x for x in branches if x['id']==data['branch'])
        prev=b['snapshots'][-1]
        if data.get('expected')!=prev['file']:raise ValueError('快照已更新，请刷新')
        buf=self.snapshot(b)
        old=members(self.asset(prev['file'])); new=members(buf)
        edited=[k for k in new if old[k]!=new[k]]
        if not edited:raise ValueError("没有文件变化。请先在嘉立创中保存该副本。")
        geom=prev.get('geometry'); delta={}
        for path in edited:
            if path.endswith('.epcb2'):
                from .epcb import parse_epcb
                g=parse_epcb(new[path],name=b['variant'],source=path)
                if not g['components']: raise ValueError("无法读取 PCB 器件")
                before = parse_epcb(old[path],name=b['variant'],source=path)
                delta=changes(before,g)
                geom=self.store(encode(g).encode())
            if path.endswith('.eprj3'):json.loads(new[path])
            if path.endswith('.esch2') and b'"SCH_PAGE"' not in new[path]:
                raise ValueError("原理图文件不完整")
        if members(self.snapshot(b)) != new:raise ValueError("文件仍在保存，请稍后重试")
        snap=dict(file=self.store(buf),at=time.time(),geometry=geom,delta=delta,edited=edited,
                  reason=clean(data['reason'],1000),check='需重跑 ERC、DRC 和图板一致性')
        b['snapshots'].append(snap)
        if b.get('task'):
            key='fork-'+b['id']
            row=db.execute('SELECT body FROM inputs WHERE id=?',(key,)).fetchone()
            context=json.loads(row['body'])
            context.update(expected=snap['file'],delta=delta,reason=snap['reason'],version=len(b['snapshots']))
            self.c._put(db,key,context)
        db.execute('UPDATE design_forks SET body=? WHERE id=?',(encode(b),b['id']))
        event(db,'checkpoint',f"工作副本 {b['id']} · 版本 {len(b['snapshots'])} · {snap['reason']}",b['task'])
        return b

    def restore(self, db, data, config, branches):
        stage=data['stage'];variant=data['variant']
        if stage not in STAGES:raise ValueError("无效工序")
        v=config['variants'][variant]
        source=v['checkpoints'][stage]
        parent=data.get('parent')
        if parent:
            old=next(x for x in branches if x['id']==parent)
            if old['stage']!=stage or old['variant']!=variant:raise ValueError('快照不属于此版工程')
            source=next(r for r in old['snapshots'] if r['file']==data['expected'])
        if not data.get('expected') or source['file']!=data.get('expected'):
            raise ValueError("基线已改变，请刷新页面")
        reason=clean(data['reason'],1000)
        focus=clean(data['focus'],128) if data.get('focus') else ''
        buf=self.asset(source['file']); files=members(buf)
        bid=uuid.uuid4().hex[:12]; folder=check_child(self.dir,self.dir/'work'/bid)
        entry=next(k for k in files if k.endswith('.eprj3'))
        b=dict(id=bid,stage=stage,variant=variant,reason=reason,focus=focus,parent=parent,
               created=time.time(),path=str(folder/entry),task=None,review=None,
               snapshots=[dict(file=source['file'],geometry=source.get('geometry'),at=time.time(),reason='由快照恢复')])
        text=f"{v['label']} · 回到{LABELS[stage]} · {focus} {reason}"
        if data.get('assign') is True:
            role=ROLES[stage]
            def agent(name):
                row=db.execute('SELECT id FROM agents WHERE role=? AND NOT paused ORDER BY rowid LIMIT 1',(name,)).fetchone()
                if row is None: raise ValueError("项目缺少可用岗位 "+name)
                return row['id']
            context=dict(branch=bid,path=b['path'],variant=variant,stage=stage,reason=reason,focus=focus,
                         expected=source['file'],needs_review=config['steps'][stage]['downstream'])
            self.c._put(db,'fork-'+bid,context)
            b['task']=self.c._assign(db,agent(role),'consult',text,source='fork-'+bid)
            b['review']=self.c._assign(db,agent('review'),'consult','独立复核 · '+text,
                                          source='fork-'+bid,after=[b['task']])
        db.execute('INSERT INTO design_forks VALUES(?,?)',(bid,encode(b)))
        event(db,'rollback',f"{text} · 工作副本 {bid} · 原工程不变",b['task'])
        folder.mkdir(parents=True,exist_ok=False)
        for filename,content in files.items():
            dest=check_child(folder,folder/filename)
            dest.parent.mkdir(exist_ok=True,parents=True)
            with dest.open('xb') as out:out.write(content)
        if members(self.snapshot(b))!=files:raise ValueError("写入后校验失败")
        return b

    def dispatch(self, op, params):
        if op=='asset':return self.asset(params['id'])
        config=self.config()
        try:
            with self.c.db() as db:
                forks=self.branches(db)
                if op=='index':return dict(config,branches=forks)
                if op=='capture':return self.capture(db,params,forks)
                if op=='restore':return self.restore(db,params,config,forks)
                raise ValueError("未知的产物操作")
        except (StopIteration, IndexError, KeyError, zipfile.BadZipFile) as exc:
            raise ValueError('快照无效或已变更，请刷新核对') from exc
