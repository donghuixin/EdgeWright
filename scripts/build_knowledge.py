"""Build a self-contained per-workbench SQLite retrieval library from verified local PDFs."""
import argparse
from collections import Counter
from pathlib import Path
import hashlib
import json
import os
import re
import sqlite3
import sys
import tempfile

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from edgewright.catalog import digest, encode
from edgewright.knowledge import TOPICS, tokens

def read(path):
    return json.loads(path.read_text('utf-8-sig'))

def windows(page):
    # Split at page boundaries, retain overlap around formulas and captions.
    text=page.get_text('text',sort=True)
    text=re.sub(r'(?<=\w)-\n(?=[a-z])','',text)
    text=re.sub(r'微信搜索.*?获取更多技术资料|Submit Document Feedback|\.{4,}',' ',text)
    text=re.sub(r'\s+',' ',text).strip()
    text=re.sub(r'(?<=[\u3400-\u9fff]) (?=[\u3400-\u9fff])','',text)
    start=0
    while start<len(text):
        end=min(start+650,len(text))
        if end<len(text):
            stop=max(text.rfind(c,start+425,end) for c in ['。','. ','；','！','? '])
            if stop>start:end=stop+1
        snippet=text[start:end]
        words=' '.join(tokens(snippet))
        if words:yield snippet,words
        if end==len(text):break
        start=end-88

def check_card(card, docs):
    if not re.fullmatch(r'[A-Z]+-[0-9]{2,4}',card['id']):raise ValueError('知识编号无效')
    for k in ('action','verify','title','when'):
        if not 0<len(card[k].strip())<=420:raise ValueError((card['id'],k))
    if not card['tags'] or not card['sources'] or not card['roles'] or not set(card['roles'])<=set(TOPICS):
        raise ValueError(card['id']+' 岗位或标签缺失')
    for ref in card['sources']:
        doc=docs[ref['code']]
        if doc.get('projects') and not (card.get('projects') and set(card['projects'])<=set(doc['projects'])):
            raise ValueError(card['id']+' 跨项目引用')
        if doc.get('sha256') and not ref['pages']:raise ValueError('本地资料必须给出物理页')
        if any(type(n)is not int or not 1<=n<=doc.get('pages',0) for n in ref['pages']):
            raise ValueError((card['id'],ref))

def project_sources(manifest, docs, paths):
    """Read optional project-scoped cards and sources from operator-owned paths."""
    settings = read(manifest)

    def relative_path(value):
        path = Path(value)
        if not path.parts or path.anchor:
            raise ValueError('项目清单使用相对路径')
        return (manifest.parent / path).resolve()

    def scoped(projects):
        return isinstance(projects, list) and projects and all(
            isinstance(project, str) and project.strip() for project in projects
        )

    for entry in settings.get('documents', []):
        code = entry['code']
        if not scoped(entry.get('projects')):
            raise ValueError(f'{code} 缺少适用项目')
        if code in docs:
            raise ValueError(f'文档编号重复 {code}')
        doc = {key: entry[key] for key in ('code', 'title', 'projects', 'theme', 'pages', 'sha256')
               if key in entry}
        doc.update(url=entry.get('url', ''), indexed=False)
        if doc['url'] and not doc['url'].startswith('https://'):
            raise ValueError(f'{code} 的来源须使用 HTTPS')
        if 'path' in entry:
            path = relative_path(entry['path'])
            if path.suffix.lower() != '.pdf' or not re.fullmatch('[0-9a-f]{64}', doc.get('sha256', '')):
                raise ValueError(f'{code} 须提供 PDF 路径和 SHA-256')
            paths[code] = path
        elif not doc['url'] or 'sha256' in doc:
            raise ValueError(f'{code} 须提供本地 PDF 或 HTTPS 来源')
        docs[code] = doc

    cards = read(relative_path(settings['cards']))
    if not isinstance(cards, list) or any(not scoped(card.get('projects')) for card in cards):
        raise ValueError('项目卡须填写适用项目')
    routes = read(relative_path(settings['routes'])) if 'routes' in settings else {}
    return cards, routes


def build(shelf,work,project_manifest=None):
    company=work/'.edgewright/company'
    if not (company/'team.sqlite').is_file():raise ValueError('请指定已有工作台根目录')
    root=company/'knowledge'
    dest=root/'sources'
    dest.mkdir(parents=True,exist_ok=True)
    docs={};paths={}
    for b in read(shelf/'catalog.json'):
        rec={k:b[k] for k in ('code','title','url','lang','theme','pages','sha256','sections','desc') if k in b}
        if not rec['url'].startswith('https://'):raise ValueError('仅登记 https 来源')
        rec['indexed']='path' in b
        k=b['code']
        if k in docs:raise ValueError(k)
        if rec['indexed']:
            path=(shelf/b['path']).resolve()
            if not path.is_relative_to((shelf/'pdf').resolve()) or path.suffix!='.pdf':raise ValueError('非法文档路径')
            paths[k]=path
        docs[k]=rec
    cards = [c for name in ('signal', 'chips', 'power') for c in read(shelf/'rag'/(name+'.json'))]
    routes = {}
    if project_manifest is not None:
        project_cards, routes = project_sources(project_manifest, docs, paths)
        cards.extend(project_cards)
    fd,tmp=tempfile.mkstemp(dir=root,suffix='.building')
    os.close(fd)
    try:
        db=sqlite3.connect(tmp)
        try:
            db.executescript("""
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE cards(id TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE documents(code TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE VIRTUAL TABLE passages USING fts5(code UNINDEXED, page UNINDEXED, body UNINDEXED, terms, tokenize='unicode61');
""")
            pages=sparse=count=0
            for key,path in paths.items():
                b=docs[key];raw=path.read_bytes()
                if hashlib.sha256(raw).hexdigest()!=b['sha256']:raise ValueError(key+' 摘要不匹配')
                target=dest/(b['sha256']+'.pdf')
                if not target.exists():
                    with target.open('xb') as f:f.write(raw)
                if target.is_symlink() or hashlib.sha256(target.read_bytes()).hexdigest()!=b['sha256']:
                    raise ValueError('已发布副本损坏 '+key)
                with pymupdf.open(path) as pdf:
                    if pdf.is_repaired or pdf.needs_pass or b.get('pages',len(pdf))!=len(pdf):
                        raise ValueError(key+' 无法核对页码')
                    b['pages']=len(pdf)
                    if not b['indexed']:continue
                    pages+=len(pdf)
                    for i,page in enumerate(pdf,1):
                        parts=list(windows(page))
                        if not parts:sparse+=1
                        count+=len(parts)
                        db.executemany('INSERT INTO passages VALUES (?,?,?,?)',[(key,i,s,w)for s,w in parts])
                print(key,b['pages'],flush=True)
            for c in cards:
                check_card(c,docs)
                db.execute('INSERT INTO cards VALUES(?,?)',(c['id'],encode(c)))
            for k,b in docs.items():
                db.execute('INSERT INTO documents VALUES(?,?)',(k,encode(b)))
            seen={r['code']for c in cards for r in c['sources']}
            missing={k for k,b in docs.items() if b['indexed']}-seen
            if missing:raise ValueError('缺少蒸馏依据 '+str(missing))
            roles=Counter(k for c in cards if not c.get('projects') for k in c['roles'])
            if set(roles)!=set(TOPICS):raise ValueError('通用岗位未覆盖')
            by_id={c['id']:c for c in cards}
            for project,group in routes.items():
                for role,ids in group.items():
                    for cid in ids:
                        card=by_id[cid]
                        if role not in card['roles'] or project not in card.get('projects',[project]):
                            raise ValueError((project,role,cid))
            engine=Path(__file__).resolve().parents[1]/'edgewright/knowledge.py'
            ver=digest([docs,cards,routes,'v1',count,hashlib.sha256(engine.read_bytes()).hexdigest(),
                        hashlib.sha256(Path(__file__).read_bytes()).hexdigest()])[:16]
            meta=dict(format=1,version=ver,pages=pages,sparse=sparse,passages=count,routes=encode(routes))
            db.executemany('INSERT INTO meta VALUES (?,?)',list(meta.items()))
            db.execute("INSERT INTO passages(passages) VALUES ('optimize')")
            db.commit()
            if db.execute("PRAGMA integrity_check").fetchone()[0]!='ok':raise ValueError('数据库损坏')
        finally:
            db.close()
        Path(tmp).replace(root/'index.sqlite3')
        print(dict({k:v for k,v in meta.items() if k!='routes'},cards=len(cards),profiles=len(roles)))
    finally:
        Path(tmp).unlink(missing_ok=True)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--shelf',type=Path,required=True)
    ap.add_argument('-w','--workspace',type=Path,required=True)
    ap.add_argument('--project-manifest', type=Path, help='可选的本地项目卡和资料清单')
    args=ap.parse_args()
    manifest = args.project_manifest.resolve() if args.project_manifest else None
    build(args.shelf.resolve(), args.workspace.resolve(), manifest)
