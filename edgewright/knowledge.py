"""Local, role-scoped high-speed PCB retrieval. No network, credentials or PDF dependency at runtime."""
import hashlib
import json
import math
import re
import sqlite3
import unicodedata
from collections import Counter
from contextlib import closing
from functools import lru_cache
from pathlib import Path

from .catalog import ROLES

TOPICS = {
    'architect':'叠层 回流 时序预算 接口 系统约束',
    'product':'接口需求 验证条件 连接器 交付',
    'components':'器件选型 引脚 额定值 ESD 寄生电容',
    'schematic':'原理图 接口 端接 电源 去耦 引脚',
    'library':'封装 焊盘 间距 反焊盘 BGA',
    'rf':'天线 射频 匹配 馈线 禁布',
    'analog':'ADC 接地 采样时钟 基准 噪声',
    'power':'电源完整性 去耦 回路 反馈 瞬态',
    'layout':'器件布局 功能分区 通道 去耦 连接器',
    'routing':'走线 回流 参考平面 差分 换层 过孔 串扰',
    'mechanical':'连接器 机械装配 间距 天线 净空',
    'assembly':'装配 连接器 针序 方向 高度',
    'flex':'排线 转接 连接器 针序 回程',
    'simulation':'阻抗 反射 时序仿真 串扰 电源完整性',
    'firmware':'固件 初始化 接口模式 频率 时序',
    'embedded':'SPI 时钟 引脚 接口模式 复位',
    'sourcing':'型号 替代料 连接器 器件选型',
    'manufacturing':'制造 叠层 阻抗测试条 过孔 线宽',
    'test':'测试 测量 阻抗 TDR 验证',
    'review':'独立复核 回流 约束 实测 交付',
}
# Focused bilingual expansion. Do not exchange constraints between protocols.
LEXICON = (
    '地铜 参考地 地平面 参考面 参考平面 groundplane',
    '回流 返回路径 回程 returnpath 回流路径 跨缝 跨分割',
    '换层 过孔 缝合孔 stitching via vias',
    '残桩 支节 背钻 stub backdrill',
    '阻抗 impedance 阻抗控制 控阻',
    '差分 差分对 differential skew 偏斜',
    '串扰 串音 crosstalk 耦合 邻线',
    '端接 终端匹配 termination 反射 reflection',
    '时钟 clk clock sclk 边沿 过冲',
    '时序 时延 等长 延迟 delay timing',
    '叠层 层叠 层数 stackup 压合',
    '电源完整性 pdn 去耦 旁路 decoupling bypass',
    '地分割 分地 agnd dgnd 接地 grounding',
    '热回路 开关电源 降压 buck switcher',
    '电磁兼容 emc 辐射 emi 干扰',
    '静电 esd tvs 防静电',
    '射频 天线 馈线 rf antenna ipex',
    '高速采样 adc 模数转换 converter',
    '布线 走线 routing trace',
    '摆件 放置 布局 placement layout',
    '连接器 排线 connector fpc ffc',
    '封装 焊盘 package footprint pad',
    '扇出 逃线 逃逸 bga escape breakout',
    '损耗 插损 loss insertion',
    '验证 测试 measurement test 测量',
    '驱动 强度 drive driver',
    '引脚 管脚 脚位 pin 引脚映射',
    '高速usb usb usb2 usb2.0 dpdm d+ d-',
    '电容 capacitance capacitor',
    '测试条 coupon',
    '天线无线 wifi wi-fi',
    '工艺 板厂 制造 dfm',
)
ALIASES = tuple(tuple(row.split()) for row in LEXICON)
# Words too unspecific to retrieve actionable engineering evidence by themselves.
STOP = set('如何 是否 什么 怎么 哪些 一个 设计 检查 的是 问题 需要 进行 复查 方案 完成 完整 电路 复核 修改 资料 工单 项目 研发 对应 确认 本次 依据 the of and a to for is can with on in pcb'.split())


def norm(text):
    text = unicodedata.normalize('NFKC', text).lower()
    text = re.sub(r'\b(esp32|i\.mx|usb)[\s-]+([pucm0-9])',r'\1\2',text)
    text = re.sub(r'\bi\.?mx\s*8m\s*plus\b','i.mx8mp',text)
    text = re.sub(r'([468])\s*层',lambda m:{'4':'四','6':'六','8':'八'}[m[1]]+'层',text)
    return re.sub(r'\s+', ' ', text).strip()


def tokens(text):
    """ASCII identifiers, Chinese bigrams and a few technical phrases."""
    s = norm(text)
    out = []
    for word in re.findall(r'[\u3400-\u9fff]+|[a-z0-9][a-z0-9_.+-]*',s):
        if '\u3400' <= word[0] <= '\u9fff':
            out.extend(word[i:i+2] for i in range(len(word)-1))
        else:
            w = word.strip('.') if word == 'd-' else word.strip('.-')
            out.append(w)
            out.extend(z for z in re.split(r'[._+-]',w) if z != w)
    return [t for t in out if (len(t)>1 or t in ('d+','d-')) and t not in STOP and not t.isdigit()]


def expand(words, q):
    extra = set()
    for group in ALIASES:
        if any(k in words or (k in q and not k.isascii()) for k in group):
            extra.update(t for k in group for t in tokens(k))
    return extra - words


def location(company):
    # Only inherit from the owning workbench, never from arbitrary parents.
    here = company.root / 'knowledge' / 'index.sqlite3'
    if here.is_file():
        return here
    parent = company.workspace.parent
    if parent.name == 'projects' and parent.parent.parts[-2:] == ('.edgewright','company'):
        return parent.parent / 'knowledge' / 'index.sqlite3'
    return here


def dbopen(path):
    db = sqlite3.connect(path.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA query_only=ON')
    db.execute('PRAGMA trusted_schema=OFF')
    return db


@lru_cache(maxsize=12)
def load(path, stamp, size, project):
    with closing(dbopen(path)) as db:
        meta = dict(db.execute('SELECT key,value FROM meta'))
        if meta['format']!='1':
            raise ValueError('知识库格式需升级')
        def available(table):
            for row in db.execute('SELECT body FROM '+table):
                item=json.loads(row['body'])
                if not item.get('projects') or project in item['projects']:
                    yield item
        docs={d['code']:d for d in available('documents')}
        cards=list(available('cards'))
    df=Counter()
    features=[]
    for card in cards:
        title=norm(' '.join([card['title'],*card['tags']]))
        body=norm(' '.join(card[k] for k in ('when','action','verify')))
        short,long=set(tokens(title)),set(tokens(body))
        df.update(short|long)
        features.append((card,short,long,title,body))
    weights={w:math.log((len(cards)+1)/(n+0.5))+.45 for w,n in df.items()}
    return meta,docs,features,weights


def base_role(role, roles):
    seen=set()
    while role in roles and role not in seen:
        seen.add(role)
        if role in ROLES:
            return role
        parent=roles[role].get('base')
        role=parent or next((d for d in roles[role].get('duties',[]) if d in TOPICS),None)
    return None


def task_query(t, inputs=None, conversation=None):
    parts=[t.get('title',''),t.get('feedback','')]
    # A project file or chat history can be very large. Only use technical hints.
    for src in (inputs or {}).values():
        if isinstance(src,dict):
            for key in ('focus','reason','interface','net','network','part','signal','topic','question','constraint'):
                if isinstance(src.get(key),str):
                    parts.append(src[key][:160])
    for row in (conversation or {}).get('history',[])[-4:]:
        if row.get('task')==t.get('id') and row.get('kind')=='message' and row.get('author')=='owner':
            parts.append(row.get('body','')[:150])
    return ' '.join(x for x in parts if x)[:600]


def excerpt(body,words):
    """Short local preview, near a matched phrase. Never put verbatim text into model packets."""
    low=body.lower()
    pos=next((low.find(w) for w in sorted(words,key=lambda t:(-len(t),t)) if w in low),0)
    begin=max(0,pos-46)
    return ('…' if begin else '')+body[begin:begin+148]+('…' if len(body)>begin+148 else '')


class Library:
    def __init__(self, company):
        self.company=company
        self.path=location(company)
        info=self.path.stat()
        self.meta,self.docs,self.features,self.idf=load(self.path,info.st_mtime_ns,info.st_size,company.workspace.name)
        self.routes=json.loads(self.meta.get('routes','{}')).get(company.workspace.name,{})

    def overview(self, status):
        roles=status['roles']
        profiles={}
        for key,role in roles.items():
            base=base_role(key,roles)
            pool=[f[0] for f in self.features if base in f[0]['roles']]
            if not pool:
                continue
            codes={s['code'] for c in pool for s in c['sources']}
            profiles[key]=dict(title=role['title'],base=base,count=len(pool),docs=len(codes),
                topics=TOPICS[base],members=[dict(id=a['id'],name=a['name']) for a in status['agents'] if a['role']==key])
        return dict(version=self.meta['version'],pages=int(self.meta['pages']),passages=int(self.meta['passages']),
                    sparse=int(self.meta['sparse']),pdfs=sum(int(v.get('indexed',False)) for v in self.docs.values()),
                    roles=profiles,cards=len(self.features),documents=list(self.docs.values()))

    def references(self,card):
        return [dict(s,title=self.docs[s['code']]['title'],url=self.docs[s['code']].get('url',''),
                 local=bool(self.docs[s['code']].get('sha256'))) for s in card['sources']]

    def ranked(self,role,q,auto=False):
        q=norm(q)
        words=set(tokens(q))
        terms=expand(words,q)
        focus=set(tokens(TOPICS.get(role,'')))
        ranked=[]
        # Curated role priorities only apply to board work, never to an arbitrary search.
        priorities=self.routes.get(role,[]) if auto or not q else []
        specific=re.fullmatch(r'[a-z]+-\d{2,4}',q)
        families=(
            ('esp32p4','p4'),('esp32c6','c6'),('tm4c129x','tiva'),('i.mx8mp','imx8','nxp','i.mx8m'),('am62x','am62lx'),
        )
        wanted={i for i,fam in enumerate(families) if words.intersection(fam)}
        # Generic project milestones need a checklist. A named net, part or
        # unrelated question should only pull directly relevant references.
        domain=any(w in q for w in ('工单分解','试配','系统架构','网表','控制板','实物待测','放行','叠装',
                    '双分路','配对','双板','逐针','贴片','对插','转接电路','全部器件','连通性','核心板','射频路径'))
        if wanted and not words.intersection({'esp32p4','esp32c6','c6','p4'}):
            priorities=[]
        for c,short,long,title,body in self.features:
            if role and role not in c['roles']:
                continue
            if specific:
                if q==norm(c['id']):return [(100.,c,[q])]
                continue
            if len(q)==1:continue
            family=set() if c.get('projects') else {i for i,fam in enumerate(families) if short.intersection(fam)}
            if family and (wanted or auto) and not family.intersection(wanted):
                if not (auto and not wanted and c['id'] in priorities):continue
            direct=words & (short|long)
            exact=[norm(k) for k in c['tags'] if len(k)>1 and norm(k) in q and
                   (not k.isascii() or re.search(r'(?<![a-z0-9_])'+re.escape(norm(k))+r'(?![a-z0-9_])',q))]
            synonyms=terms & short
            priority=priorities.index(c['id']) if c['id'] in priorities else None
            if q and not (direct or exact or synonyms or q in title or (domain and priority is not None)):
                continue
            score=sum(self.idf[t]*(2.4 if t in short else .75) for t in sorted(direct))
            score+=sum(min(16,1.5*len(t)) for t in exact)
            score+=min(3.2,sum(self.idf[t]*.19 for t in sorted(synonyms)))
            if q and q in title:score+=14
            if priority is not None and (domain or not q):score+=max(3,12-priority*2.3)
            if c.get('projects') and any(t.isascii() and re.search('[0-9_]',t) for t in exact):score+=28
            if role:
                score+=min(1.5,len(focus & short)*.24)+(1.0 if c['roles'][0]==role else .2)
            if c.get('projects') and direct:
                score+=3
            matched=sorted(direct,key=lambda w:(-len(w),w))[:6]
            ranked.append((score,c,matched))
        ranked.sort(key=lambda a:(-a[0],a[1]['id']))
        return ranked

    def excerpts(self,q,role,ranked):
        direct=set(tokens(q))
        if not direct:return []
        preferred={s['code'] for f in self.features if not role or role in f[0]['roles'] for s in f[0]['sources']}
        cited={(r['code'],page)for _,c,_ in ranked[:4] for r in c['sources'] for page in r['pages']}
        terms=sorted(direct,key=lambda x:(-len(x),x))[:28]
        added=sorted(expand(direct,norm(q)),key=lambda x:(-len(x),x))[:22]
        def expr(ts):
            return ' OR '.join('"'+w+'"' for w in ts if re.search(r'[\u3400-\u9fffa-z0-9]',w))
        hits={}
        lead=ranked[0][1] if ranked else None
        by_id=bool(lead and norm(q)==norm(lead['id']))
        named=[norm(k) for k in lead['tags'] if k.isascii() and norm(k) in direct and
               re.search(r'[0-9_]',k)] if lead and lead.get('projects') else []
        lead_pages={(r['code'],n) for r in lead['sources'] for n in r['pages']} if lead else set()
        with closing(dbopen(self.path))as db:
            identifiers=[w for w in terms if w.isascii() and len(w)>=3]
            for group,boost in ((terms,1.0),(identifiers,2.5),(added,.19)):
                if by_id or not expr(group):continue
                for row in db.execute('SELECT code,page,body,bm25(passages) AS rank FROM passages WHERE passages MATCH ? ORDER BY rank LIMIT 42',(expr(group),)):
                    key=row['code'],int(row['page'])
                    if row['code'] not in self.docs:continue
                    if named and key not in lead_pages and not any(t in row['body'].lower() for t in named):
                        continue
                    score=-row['rank']*boost
                    if key in cited:score*=2.3
                    if row['code'] in preferred:score*=1.28
                    if key not in hits or score>hits[key][0]:
                        hits[key]=(score,dict(code=key[0],page=key[1],title=self.docs[key[0]]['title'],
                             text=excerpt(row['body'],direct if boost==1 else set(group))))
            # For designators/net names absent in the manuals, show the card's
            # cited paragraphs as separate reading, never label them text matches.
            if ranked and (ranked[0][1].get('projects') or re.fullmatch(r'[A-Za-z]+-\d{2,4}',q)):
                for ref in ranked[0][1]['sources']:
                    if not self.docs[ref['code']].get('indexed'):continue
                    for n in ref['pages'][:2]:
                        key=(ref['code'],n)
                        if key in hits:
                            hits[key]=(hits[key][0]+20,hits[key][1])
                            continue
                        row=db.execute('SELECT body FROM passages WHERE code=? AND page=? LIMIT 1',key).fetchone()
                        if row:hits[key]=(1.,dict(code=key[0],page=n,title=self.docs[key[0]]['title'],
                                                  text=excerpt(row['body'],direct),via=ranked[0][1]['id']))
        return [x[1] for x in sorted(hits.values(),key=lambda h:(-h[0],h[1]['code'],h[1]['page']))[:5]]

    def search(self,q,role='',auto=False):
        if not isinstance(q,str) or len(q)>600 or '\0' in q:
            raise ValueError('检索内容应在 600 字内')
        if role and role not in TOPICS:raise ValueError('未配置该岗位的工程资料')
        q=q.strip()
        ranked=self.ranked(role,q,auto)
        passages=self.excerpts(q,role,ranked) if q and (ranked or not auto) else []
        # Bounded score bonus for independent lexical evidence on the cited physical page.
        pages={(p['code'],p['page']):2.4-.35*i for i,p in enumerate(passages) if not p.get('via')}
        def evidence(row):
            return max((pages.get((r['code'],n),0) for r in row[1]['sources'] for n in r['pages']),default=0)
        if pages:ranked.sort(key=lambda r:-(r[0]+evidence(r)))
        if auto and ranked:
            threshold=min(8 if self.routes and any(s in q for s in ('对插','逐针','布线','放行','设计包')) else 18,ranked[0][0]*.20)
            ranked=[r for r in ranked if r[0]>=threshold or not q]
        results=[]
        for score,c,hits in ranked[:4 if auto else 12 if q else len(ranked)]:
            results.append(dict(c,matched=hits,sources=self.references(c)))
        return dict(version=self.meta['version'],role=role,query=q,items=results,
                    total=len(ranked),passages=passages)

    def packet(self,role,t,inputs,conversation):
        if role not in TOPICS:return None
        result=self.search(task_query(t,inputs,conversation),role,auto=True)
        items=[]
        for c in result['items']:
            refs=[dict(code=r['code'],pages=r['pages'])for r in c['sources']]
            items.append(dict(id=c['id'],title=c['title'],when=c['when'],action=c['action'],verify=c['verify'],sources=refs))
        if not items:return None
        cited={(r['code'],n) for item in items for r in item['sources'] for n in r['pages']}
        pages=[dict(code=p['code'],page=p['page']) for p in result['passages'] if not p.get('via') and (p['code'],p['page']) in cited]
        return dict(version=result['version'],role=role,items=items,page_hits=pages,
            usage='仅供工程参考。先核实器件、版本、拓扑与工况，注明卡号、文档号和 PDF 页序；无页码的网页另核。引用不能代替检查或实测。')

    def pdf(self,code):
        if not isinstance(code,str) or code not in self.docs:raise ValueError('无此资料')
        sha=self.docs[code].get('sha256','')
        if not re.fullmatch('[a-f0-9]{64}',sha):raise ValueError('此资料只有在线入口')
        folder=self.path.parent/'sources'
        f=folder/(sha+'.pdf')
        if f.is_symlink() or not f.is_file() or f.resolve().parent!=folder.resolve():
            raise ValueError('文件缺失，请重建资料库')
        blob=f.read_bytes()
        if hashlib.sha256(blob).hexdigest()!=sha:raise ValueError('文档校验失败，请重建资料库')
        return blob


def attach(company, packet, role, roles):
    if not location(company).is_file():return
    role=base_role(role,roles)
    if role not in TOPICS:return
    try:
        found=Library(company).packet(role,packet['task'],packet['inputs'],packet.get('conversation'))
        if found:packet['knowledge']=found
    except (OSError,sqlite3.Error,ValueError,KeyError,TypeError):
        packet['knowledge']=dict(role=role,status='unavailable',items=[],reason='检索库不可读，请核对原始资料，禁止假设规则已满足。')


def dispatch(company,op,params):
    from .company import read_verified
    lib=Library(company)
    if op=='pdf':return lib.pdf(params.get('code'))
    status=company.status()
    if op=='index':return lib.overview(status)
    if op!='search':raise ValueError('未登记的知识操作')
    role=params.get('role','')
    query=params.get('query','')
    job=params.get('task')
    extra={}
    if job is not None:
        if type(job) is not int:raise ValueError('工单编号无效')
        t=next((t for t in status['tasks'] if t['id']==job),None)
        if not t:raise ValueError('找不到该项目的工单')
        agent=next(a for a in status['agents'] if a['id']==t['agent'])
        role=t.get('duty') or agent['role']
        attempt=params.get('attempt')
        if attempt is not None and (type(attempt)is not int or attempt<1):raise ValueError('运行编号无效')
        with company.db() as db:
            from .collab import context
            history=context(db,t)
            src=db.execute('SELECT body FROM inputs WHERE id=?',(t['source'],)).fetchone()
            run=db.execute('SELECT id,packet_sha FROM runs WHERE task=? AND attempt=?',(job,attempt or t['attempt'])).fetchone()
        inputs={t['source']:json.loads(src['body'])} if src else {}
        if attempt and not run:raise ValueError('指定运行不存在')
        if not query:query=task_query(t,inputs,history)
        captured=None
        if run and re.fullmatch('[0-9a-f]{32}',run['id']):
            fname=company.root/'runs'/run['id']/'packet.json'
            if fname.is_file():captured=read_verified(fname,run['packet_sha']).get('knowledge')
        base=base_role(role,status['roles'])
        extra=dict(task=job,agent=agent['name'],captured=captured,preview=lib.packet(base,t,inputs,history))
    elif params.get('agent'):
        a=next((a for a in status['agents'] if a['id']==params['agent']),None)
        if not a:raise ValueError('未找到该工程师')
        role=a['role']
    if role:
        role=base_role(role,status['roles'])
        if not role:raise ValueError('未找到该岗位')
    return dict(lib.search(query,role),**extra)
