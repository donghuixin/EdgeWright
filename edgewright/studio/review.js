import {ReviewCanvas} from './review_canvas.js';
const h=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const $=id=>document.getElementById('rv-'+id);
const button=(op,text,id='',cls='',tip='')=>`<button type="button" data-rv="${op}" data-id="${h(id)}" class="${cls}" title="${h(tip||text)}">${h(text)}</button>`;
const opt=(id,name,sel)=>`<option value="${h(id)}" ${sel?'selected':''}>${h(name)}</option>`;
const st=(label,v)=>`<span>${h(label)}<b>${h(v)}</b></span>`;
const at=t=>new Date(t*1000).toLocaleString('zh-CN',{hour12:false});
const kind={image:'图纸',text:'文档',table:'数据'};
const STAGES=['schematic','placement','routing','pour'];
const PCB=['placement','routing','pour'];
const opts=new Map();
const fetchCache=new Map();
let ctx,cfg,u,viewer,seq=0,renderId=0,localUrl='',timer;
const board=()=>cfg.variants[u.code];
const ask=(op,p={})=>ctx.api('review.'+op,p,true,ctx.project);
const fork=()=>cfg.branches.find(b=>b.id===u.branch);
const snap=()=>fork()?.snapshots[u.version];
const step=()=>cfg.steps[u.stage];
const stageOf=t=>STAGES.includes(t)?t:t==='mechanical'?'placement':t==='requirements'?'schematic':'pour';
const value=v=>Number.isFinite(v)?v.toFixed(3):'—';
const projectTitle=k=>ctx.group?.boards.find(b=>b.id===k)?.name||k;
const filename=p=>p.split('/').pop();
const liveTask=()=>ctx.state.tasks.find(t=>t.id===u.task);
function taskIssue(task){
  if(!task||task.active===false)return '';
  if(task.verdict==='block')return '检查未通过';
  if(task.state==='failed')return '运行失败';
  return task.waiting||'';
}
function guarded(p){Promise.resolve(p).catch(err=>ctx.notify(err.message,true))}
async function asset(id){
  const key=ctx.project+':'+id;
  if(fetchCache.has(key))return fetchCache.get(key);
  const data=await ask('asset',{id});
  if(fetchCache.size>10)fetchCache.delete(fetchCache.keys().next().value);
  fetchCache.set(key,data);
  return data;
}
async function json(id){return JSON.parse(await (await asset(id)).text())}
async function download(id,name){
  const a=document.createElement('a');
  a.href=URL.createObjectURL(await asset(id));a.download=filename(name);a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),3000)
}
function files(list){
  return list.map(x=>button('save',filename(x.path),JSON.stringify([x.id,x.path]),'rv-file','下载 '+x.path)).join('')
}
function stop(){clearInterval(timer);timer=null;if($('play'))$('play').textContent='播放'}
function release(){
 stop();viewer?.destroy();viewer=null;
 if(localUrl){URL.revokeObjectURL(localUrl);localUrl=''}
}
export function leaveReview(){seq++;renderId++;release()}
export async function showReview(context,desired){
  const n=++seq;ctx=context;const c=ctx.project;
  if(!$('root'))ctx.el.innerHTML='<div class="room">正在读取设计产物…</div>';
  const data=await ask('index');
  if(n!==seq||!context.active())return;
  cfg=data;
  if(!opts.has(c))opts.set(c,{stage:'schematic',code:cfg.default,focus:'',page:'',layer:0,portion:100,labels:false,compare:'',branch:'',version:0,task:0,panel:'summary'});
  u=opts.get(c);
  if(desired){
    const stage=desired.stage||cfg.taskStage[desired.task]||u.stage;
    const variant=cfg.taskVariant?.[desired.task];
    reset(stage,cfg.variants[variant]?variant:u.code);
    if(desired.task){
      u.task=Number(desired.task);
      const branch=cfg.branches.find(b=>b.task===u.task||b.review===u.task);
      if(branch){
        reset(branch.stage,branch.variant);
        u.task=Number(desired.task);u.branch=branch.id;u.focus=branch.focus;
        u.version=branch.snapshots.length-1;
        if(desired.attempt){
          const record=await ctx.api('show',{task:desired.task,attempt:desired.attempt},true,c);
          if(n!==seq||!context.active())return;
          const when=record.history.find(r=>r.attempt===desired.attempt)?.started;
          const which=branch.snapshots.findLastIndex(s=>s.at<=when);
          if(which>=0)u.version=which;
          u.refRun={task:desired.task,attempt:desired.attempt,dated:which>=0};
        }
        if(u.version&&snap()?.geometry)u.compare='prior';
      }else if(desired.attempt||!cfg.taskStage[desired.task]||taskIssue(liveTask())){
        const old=cfg.attempts?.find(a=>a.task===u.task&&a.attempt===desired.attempt);
        if(old)u.page='run-'+old.attempt;
        else {
          const r=await ctx.api('show',{task:desired.task,attempt:desired.attempt||undefined},true,c);
          if(n!==seq||!context.active())return;
          u.extra={id:'latest',title:'#'+desired.task+' · '+r.task.title,kind:'report',tasks:[desired.task],
           caption:desired.attempt?'所选运行的工单交付。':'所选工单的交付与检查结果。',body:r.evidence?.result||r.task.summary||taskIssue(r.task)||'本工单还没有交付。'};
          u.page='latest';
        }
      }else if(!PCB.includes(u.stage)){
        const related=pages().filter(p=>p.tasks.includes(u.task));
        const showFirst=related.find(p=>p.id===cfg.taskPreview?.[u.task])||
          related.find(p=>p.stage===u.stage&&p.id.startsWith('schematic-'))||
          related.find(p=>p.stage===u.stage)||related[0];
        if(showFirst)u.page=showFirst.id;
      }
    }
    if(desired.item){
      const page=cfg.pages.find(x=>x.artifact===desired.item&&x.variants?.includes(board().name))||cfg.pages.find(x=>x.artifact===desired.item);
      if(page){
        if(!page.variants?.includes(board().name))u.code=Object.keys(cfg.variants).find(k=>page.variants?.includes(cfg.variants[k].name))||u.code;
        u.page=page.id;u.stage=page.stage;
      }else {
        const match=Object.keys(cfg.variants).find(k=>desired.item.endsWith(cfg.variants[k].name));
        if(match){u.code=match;u.stage='pour'}else u.panel='files';
      }
    }
  }
  if(u.branch&&!fork())reset(u.stage);
  render();
}
function reset(stage,code=u.code){
  Object.assign(u,{code,stage,branch:'',page:'',task:0,layer:0,focus:'',portion:100,compare:'',version:0,extra:null,refRun:null,labels:stage==='placement',panel:'summary'});
}
function pages(){
  const items=cfg.pages.filter(p=>p.stage===u.stage&&(p.variants?.includes(board().name)||!p.variants?.length));
  const linked=u.task?items.filter(p=>p.tasks.includes(u.task)):[];
  return linked.length?linked:items;
}
function sources(){
 const a=[];
 if(PCB.includes(u.stage)&&(!fork()||snap()?.geometry))a.push({id:'',title:(fork()?'副本快照 · ':'归档预览 · ')+step().title,kind:'board'});
 if(fork())return a.length?a:[{id:'saved',title:'副本 · 原理图文件',kind:'archive'}];
 if(u.extra)a.push(u.extra);
 if(u.task)for (const run of cfg.attempts||[]) if(run.task===u.task)
   a.push({id:'run-'+run.attempt,title:'#'+u.task+' · 第 '+run.attempt+' 次运行记录',file:run.file,kind:'attempt',caption:'按实际运行记录展示。工程快照与运行输出按各自来源标注。'});
 if(cfg.comparison&&['pour','routing','checks'].includes(u.stage))a.push({id:'gaps',file:cfg.comparison,title:'4 / 6 / 8 层 · 参考地对照',kind:'image',caption:'嘉立创重铺铜实测几何。橙色表示投影落在相邻地铜以外。'});
 if(cfg.trial&&['routing','checks','pour'].includes(u.stage))a.push({id:'experiment',file:cfg.trial.image,title:'四层时钟线 · 返工前后',kind:'image',caption:'独立的 KiCad 四层试改。原始设计保留，不能与嘉立创重铺铜结果混算。'});
 return a.concat(pages().sort((a,b)=>Number(b.id.startsWith('schematic-'))-Number(a.id.startsWith('schematic-'))));
}
function render(){
  release();
  const selected=board(),stepName=step().title;
  const all=sources(),p=all.find(x=>x.id===u.page)||all[0];
  u.page=p?.id||'';
  if(u.task&&p?.stage&&p.stage!==u.stage){
    const stage=p.stage;
    Object.assign(u,{stage,focus:'',layer:0,portion:100,compare:'',labels:stage==='placement'});
    return render();
  }
  const isBoard=p?.kind==='board',canZoom=isBoard||p?.kind==='image';
  const config=selected.report,fo=fork();
  const issue=taskIssue(liveTask());
  const source=fo?'工作副本快照':p?.reviewOnly?'原理图待复核':p?.kind==='report'?'工单记录':p?.kind==='attempt'?'历史运行记录':'工程归档';
  const reviewNote=!fo && (p?.reviewOnly || isBoard || u.stage==='checks') ? selected.reviewNote : '';
  const view=`<section id="rv-root">
    <div class="rv-heading">
      <strong>${h(cfg.title)}</strong>
      <div class="rv-board-choices">${(ctx.group?.boards||[]).map(b=>button('board',b.name,b.id,ctx.project===b.id?'on':'')).join('')}</div>
      <select id="rv-variant" aria-label="板卡版本">${Object.entries(cfg.variants).map(([k,v])=>opt(k,v.label,k===u.code)).join('')}</select>
      <span class="rv-meta">${p?.reviewOnly ? h(p.schematicParts)+' 个原理图位号' : selected.size.join(' × ')+' mm　·　'+config.geometry.Component+' 个器件'}</span>
      <div class="spacer"></div>
      ${cfg.native?button('native','四层改线 · 前后对比','',u.compare==='prior'&&snap()?.file===cfg.native.candidate?'on':'outline'):''}
      ${button('branches','回退记录 '+cfg.branches.length,'',u.panel==='branches'?'on':'outline')}
      ${button('revert','回退与返工','','primary')}
    </div>
    <div class="rv-context${issue?' rv-context-issue':''}">
      <strong>${h(source)}</strong>
      <span>${issue?h('工单 #'+u.task+' 当前状态 · '+issue):h(reviewNote || '实时进度请查看「工单与记录」。')}</span>
    </div>
    <div class="rv-main">
     <aside class="rv-steps"><div class="rv-kicker">阶段快照</div>
     ${cfg.order.map((id,i)=>`<button data-rv="stage" data-id="${id}" class="${id===u.stage?'on':''}"><i>${String(i+1).padStart(2,'0')}</i><span>${h(cfg.steps[id].title)}</span></button>`).join('')}
     <div class="rv-help">${h(step().info)}</div>
     <div class="rv-switch">${button('list','全部阶段文件','','outline')}</div>
     </aside>
     <section class="rv-view">
       <div class="rv-control">
        ${u.task?button('clearTask','#'+u.task+' ×','','on'):''}
        ${button('prev','‹','','','上一个产物')}
        <select aria-label="本阶段产物" id="rv-doc">${all.map((a,i)=>opt(a.id,(i+1)+' · '+a.title,a.id===u.page)).join('')}</select>
        ${button('next','›','','','下一个产物')}
        <span class="rv-count">${p?.reviewOnly ? h(p.page)+' / '+h(p.pages) : (all.indexOf(p)+1)+' / '+all.length}</span>
        <div class="spacer"></div>
        ${!fo&&all.some(q=>q.id.startsWith('history-'))?button('history','历史试错','',u.panel==='history'?'on':'outline'):''}
        ${canZoom?button('zoom','−','0.8','','缩小')+button('zoom','＋','1.25','','放大')+button('fit','适应'):''}
        ${p?.original?button('save','原件',JSON.stringify([p.original.id,p.original.path]),'outline','下载源文件'):''}
       </div>
       ${isBoard?`<div class="rv-control rv-filters">
        <select id="rv-layer" aria-label="选择铜层或器件面">${opt(0,'全部层',u.layer===0)}${Array.from({length:config.layers},(_,i)=>i+1).filter(l=>u.stage!=='placement'||l===1||l===config.layers).map(l=>opt(l,'L'+l+(l===1?' 顶面':l===config.layers?' 底面':''),u.layer===l)).join('')}</select>
        <input id="rv-net" type="search" placeholder="位号 / 网络" aria-label="位号或网络" list="rv-nets" value="${h(u.focus)}"><datalist id="rv-nets"></datalist>
        ${button('locate','定位')}${button('labels','位号','',u.labels?'on':'')}
        ${cfg.board==='hub'&&u.stage!=='placement'?button('clock','CLK_50M','',u.focus==='CLK_50M'?'on':''):''}
        <div class="spacer"></div>
        <select aria-label="左右对比" id="rv-compare">${opt('','左右对比',!u.compare)}${Object.entries(cfg.variants).filter(([k])=>k!==u.code||fo).map(([k,v])=>opt(k,v.label,k===u.compare)).join('')}${fo&&u.version?opt('prior','上个快照',u.compare==='prior'):''}</select>
       </div>`:''}
       <div id="rv-viewport">${canZoom?'<canvas id="rv-canvas"></canvas>':''}<div id="rv-loading">读取产物…</div></div>
       ${isBoard?`<div class="rv-replay">${button('play','播放')}<input type="range" id="rv-progress" min="0" max="100" value="${u.portion}" aria-label="按图元顺序逐步显示"><small id="rv-shown"></small></div>`:''}
       <div class="rv-caption">${h(isBoard?(fo?'工作副本的已存快照。修改后请保存并采集新版。':'按所选版本的归档数据回放图元。滚轮缩放，拖动平移，点击定位。'):p?.caption||p?.source||'请在右侧查看关联文件。')}</div>
     </section>
     <aside class="rv-side">
       <div class="rv-tabs">${[['summary','详情'],['files','资料'],['branches','返工']].map(([k,t])=>button('panel',t,k,u.panel===k?'on':'')).join('')}</div>
       <div id="rv-panel"></div>
     </aside>
    </div>
  </section>`;
  ctx.el.innerHTML=view;
  $('root').onclick=e=>{const a=e.target.closest('button[data-rv]');if(a)guarded(action(a.dataset.rv,a.dataset.id))};
  $('variant').onchange=e=>{reset(u.stage,e.target.value);render()};
  $('doc').onchange=e=>{u.page=e.target.value;u.panel='summary';render()};
  if(isBoard){
    $('root').querySelector('[data-rv=play]').id='rv-play';
    $('layer').onchange=e=>{u.layer=Number(e.target.value);viewer?.paint()};
    $('compare').onchange=e=>{u.compare=e.target.value;u.layer=0;render()};
    $('net').onchange=()=>guarded(action('locate'));
    $('net').onkeydown=e=>{if(e.key==='Enter')guarded(action('locate'))};
    $('progress').oninput=e=>{stop();updatePortion(Number(e.target.value))};
  }
  details();
  const n=++renderId;
  show(p,n).catch(e=>{if(n===renderId&&$('loading'))$('loading').textContent='读取失败 · '+e.message})
}
function updatePortion(v){
  u.portion=v;
  if(!$('progress'))return;
  $('progress').value=v;
  const g=viewer?.items?.[0]?.board;
  const total=g?(u.stage==='placement'?g.components.length:g.tracks.length):0;
  $('shown').textContent=Math.ceil(total*v/100)+' / '+total+(u.stage==='placement'?' 器件':' 线段');
  viewer?.paint()
}
function current(){const a=sources();return a.find(p=>p.id===u.page)||a[0]}
function pick(key){
  stop();u.focus=key;u.panel='summary';
  if($('net'))$('net').value=key;
  details();viewer?.paint()
}
async function show(p,n){
 if(!p||p.kind==='archive'){
   $('loading').textContent=p?'此快照保留可编辑原理图。请在右侧下载副本，在嘉立创中核对改动。':'请在右侧查看资料。';return;
 }
 const isBoard=p.kind==='board';
 if(isBoard||p.kind==='image'){
   viewer=new ReviewCanvas($('canvas'),pick);
   if(isBoard){
     const list=[{id:snap()?.geometry||board().geometry,label:fork()?'副本 · V'+(u.version+1):board().label}];
     if(u.compare){
       const prev=u.compare==='prior';
       list.push({id:prev?fork().snapshots[u.version-1].geometry:cfg.variants[u.compare].geometry,label:prev?'副本 · V'+u.version:cfg.variants[u.compare].label});
     }
     const items=await Promise.all(list.map(async r=>({label:r.label,board:await json(r.id)})));
     if(n!==renderId)return;
     viewer.set(items,u);
     const g=items[0].board;
     $('nets').innerHTML=[...g.components.map(r=>r[0]),...g.nets].map(t=>opt(t,t,false)).join('');
     updatePortion(u.portion);details();
     if(u.focus&&u.compare)requestAnimationFrame(()=>{if(n===renderId)viewer?.locate()})
   } else {
     const file=await asset(p.file);
     if(n!==renderId)return;
     const im=new Image();
     localUrl=URL.createObjectURL(file);im.src=localUrl;await im.decode();
     if(n!==renderId)return;
     viewer.set([{img:im}],u);
   }
   $('loading').hidden=true;
 } else {
   const r=p.kind==='report'?{text:typeof p.body==='string'?p.body:JSON.stringify(p.body,null,2)}:await json(p.file);
   if(n!==renderId)return;
   const table=p.kind==='table'||p.kind==='attempt';
   const intro=p.kind==='attempt'? `<div class="rv-run"><h3>${h(r.title)} · 第 ${r.attempt} 次</h3><p>${h(r.start_time)}　${h(r.agent_name)}</p><p>${h(r.change)}</p><p>${h(r.summary)}</p><p>${h(r.note)}</p><strong>${h((r.errors||[]).join(' · '))}</strong><details><summary>运行凭据</summary><code>${h(r.result_sha)}</code></details></div>` : '';
   $('viewport').innerHTML=table?`<div class="rv-table">${intro}<table><thead><tr>${r.columns.map(x=>'<th>'+h(x)+'</th>').join('')}</tr></thead><tbody>${r.rows.map(row=>'<tr>'+row.map(x=>'<td>'+h(x)+'</td>').join('')+'</tr>').join('')}</tbody></table></div>`:`<pre class="rv-text">${h(r.text)}</pre>`;
 }
}
function jobs(ids){
  return [...new Set(ids)].map(id=>{
    const t=ctx.state.tasks.find(t=>t.id===id);
    return t?button('task','#'+id+'  '+t.title,id,'rv-job',t.title):''
  }).join('')
}
function selection(g){
 if(!g||!u.focus)return '';
 const key=u.focus, part=g.components.find(x=>x[0]===key);
 const nets=g.pads.filter(a=>a[2]===key&&a[1]).map(a=>a[1]);
 if(part)return `<div class="rv-focus"><b>${h(key)}　${h(part[5])}</b>
 <p>${part[1]===1?'顶面':'底面'}　${part[4]}°　${g.dnp.includes(key)?'空装':''}</p>
 <p>X ${part[2]}　Y ${part[3]} mm</p>${[...new Set(nets)].map(n=>button('pick',n,n,'rv-chip')).join('')}</div>`;
 const lines=g.tracks.filter(t=>t[1]===key),pads=g.pads.filter(p=>p[1]===key);
 if(!g.nets.includes(key))return '<p>该版未找到此网络或位号。</p>';
 const len=lines.reduce((n,[,,x,y,a,b])=>n+Math.hypot(a-x,b-y),0);
 const gap=g.gapSummary?.[key];
 return `<div class="rv-focus"><b>${h(key)}</b>
 <p>${pads.length} 个焊盘　${g.vias.filter(v=>v[0]===key).length} 个过孔</p>
 <p>线段总长 ${value(len)} mm</p>
 ${gap?`<p class="rv-warn">邻层缺地铜 ${value(gap.uncovered_mm)} mm</p><p>橙色含过孔避让，仅为几何投影。</p>`:''}
 ${viewer.items.length>1?viewer.items.map(it=>'<p>'+h(it.label)+' · 缺口 '+value(it.board.gapSummary?.[key]?.uncovered_mm)+' mm</p>').join(''):''}
 ${[...new Set(pads.map(p=>p[2]))].map(r=>button('pick',r,r,'rv-chip')).join('')}</div>`;
}

function branches(){
 const data=cfg.branches;
 return `<h3>工作副本 · ${data.length}</h3><p>回退会从指定检查点新建可编辑工程。保存修改后，采集副本即可对比前后版本。</p>
 ${button('revert','新建返工副本','','primary rv-wide')}
 ${data.map(b=>`<section class="rv-branch"><strong>${h(cfg.variants[b.variant].label)} · ${h(cfg.steps[b.stage].title)}</strong>
 <small>${at(b.created)}　${h(b.id)}</small><p>${h(b.reason)}</p>
 ${jobs([b.task,b.review].filter(Boolean))}
 ${b.snapshots.map((s,i)=>`<div>${button('snapshot','V'+(i+1)+' · '+s.reason,b.id+':'+i,'rv-job '+(b.id===u.branch&&u.version===i?'on':''))}
 ${s.delta?`<p>位移或换面 ${s.delta.moved.length} 个 · 增 ${s.delta.added_segments} / 减 ${s.delta.removed_segments} 段与孔 · ${h(s.delta.nets.slice(0,8).join('、'))}</p>`:''}</div>`).join('')}
 ${button('copy','复制工程路径',b.path,'outline')} ${button('capture','采集新版本',b.id,'outline')}
 </section>`).join('')}`
}
function details(){
 if(!$('panel'))return;
 for(const b of document.querySelectorAll('#rv-root [data-rv="panel"]'))b.classList.toggle('on',b.dataset.id===u.panel);
 const p=current(),v=board(),g=viewer?.items?.[0]?.board,fo=fork(),s=snap();
 const isBoard=p?.kind==='board';
 const isTaskEvidence=p?.kind==='report'||p?.kind==='attempt';
 let val='';
 if(u.panel==='history'){
   val='<h3>历史试错与修订</h3><p>按保存的坐标、线段或检查记录回看。可点击条目，再查看原件。</p>'+pages().filter(q=>q.id.startsWith('history-')).map(q=>button('doc',q.title,q.id,'rv-job')).join('');
 }else if(u.panel==='branches')val=branches();
 else if(u.panel==='files'){
  val='<h3>阶段文件</h3><p>展开可直接下载。嘉立创工程请下载完整压缩包。</p>';
  const priority=r=>Number(r.stage===u.stage)+Number(u.task&&r.tasks.includes(u.task))*3+Number(r.id===p?.artifact)*4;
  val+=cfg.artifacts.slice().sort((a,b)=>priority(b)-priority(a)).map(r=>
    `<details class="rv-pack" ${p?.artifact===r.id?'open':''}><summary>${h(r.title)}　${r.files.length}</summary>
    <p>${h(r.body)}</p>${button('record','查看图表',r.id,'outline')}${files(r.files)}</details>`).join('');
 }else{
  const code=stageOf(u.stage),ck=v.checkpoints[code];
  val=`<h3>${h(fo?'工作副本 · V'+(u.version+1):p?.title||step().title)}</h3>`;
  if(fo){
    if(u.refRun)val+='<div class="rv-alert">#'+u.refRun.task+' · 第 '+u.refRun.attempt+' 次运行。'+(u.refRun.dated?'按该次启动时间定位已保存版本。':'无法按时间匹配，显示最新快照。')+'</div>';
    if(cfg.native?.candidate===s?.file){
      val+='<div class="rv-alert">嘉立创实测几何 · 改线前后</div><p>走线 14.615 → 12.277 mm<br>邻层缺地铜 6.862 → 5.385 mm<br>原生 DRC 0 · 飞线 0 · 667 脚一致</p>'+files(cfg.native.files)
    }
    val+=`<p>${h(fo.reason)}</p>${u.version?'<p>'+h(s.reason)+'</p>':''}<div class="rv-alert">独立副本 · 待复核${u.version!==fo.snapshots.length-1?'<br>正在看旧版。工程路径和采集指向当前工作目录，恢复旧版请点回退与返工。':''}</div>${button('copy','复制工程路径',fo.path,'outline')}
    ${button('capture','采集新版本',fo.id,'outline')}<p>采集读取磁盘上的已保存工程。</p>`;
    if(s?.delta){
      const a=s.delta;
      val+=`<h4>相对上一版</h4><p>位置或方向变化 ${h(a.moved.join('、')||'无')}<br>线段与孔 +${a.added_segments} / −${a.removed_segments}<br>受影响网络 ${h(a.nets.join('、')||'无')}<br>引脚网络${a.pin_net_change?'有变动':'一致'} · 覆铜${a.zones_changed?'有变动':'未变'}</p>
      <p>新增位号 ${h(a.added.join('、')||'无')} · 移除 ${h(a.removed.join('、')||'无')} · 中心越界 ${h(a.outside.join('、')||'无')}</p>`;
      val+=button('prior',u.compare==='prior'?'退出对比':'对比上版','',s.geometry?'outline':'rv-hide')
    }
    val+=button('save','下载 V'+(u.version+1)+' 快照',JSON.stringify([s.file,fo.id+'-V'+(u.version+1)+'.zip']),'outline rv-wide')+button('original','返回评审基线','','rv-wide')
  }
  if(isBoard){
    const metrics=v.report.geometry;
    val+=`<div class="rv-metrics">${st('器件',g?.components.length??metrics.Component)}${st('焊盘',g?.pads.length??v.report.numbered_pads)}
     ${u.stage==='placement'?st('顶面',g?.components.filter(r=>r[1]===1).length??'…')+st('底面',g?.components.filter(r=>r[1]!==1).length??'…'):st('线段',g?.tracks.length??metrics.Line)+st('过孔',g?.vias.length??metrics.Via)}</div>`;
    val+=selection(g);
    if(!fo){
      if(u.stage==='placement')val+='<p>按成板位置还原。浅绿为顶面，淡蓝为底面，橙色标出空装件。</p>';
      if(u.stage==='routing')val+='<p>走线和过孔按层着色，隐藏了铺铜。选中网络后橙色标出成板的邻层地铜缺口。</p>';
      if(cfg.board==='hub'&&u.stage!=='placement'){
        val+=`<div class="rv-alert">50 MHz · 邻层缺地铜 ${value(v.gaps['CLK_50M']?.uncovered_mm)} mm</div>
        ${button('clock','定位 CLK_50M','','outline rv-wide')}
        ${button('doc','4 / 6 / 8 层回流对比','gaps','rv-wide')}
        ${cfg.trial?button('doc','KiCad 四层改线对照','experiment','rv-wide'):''}`
      }
      if(cfg.board==='fpc')val+=`<div class="rv-alert">${u.code==='X'?'Hub p → J2 的 25−p':'Hub p → J2 的 p'} · 断电逐芯核线</div><p>两版仅按实测针序选用。R1–R5 保持空装。</p>`;
    }
  } else if(p?.id==='experiment'){
    const r=cfg.trial.report;
    val+=`<p>${h(r.summary)}</p><div class="rv-alert">改线后仍有 ${value(r.after.gap_mm)} mm 未覆盖，保持待复核。</div><p>两版 ERC、DRC、未连接和图板差异均为 0。仅对比 KiCad 同一铜面算法。</p>${files(cfg.trial.files)}`;
  } else if(p?.source){
    val+=`<p>${h(p.caption||p.title)}</p><code>${h(p.source)}</code>${p.original?files([p.original]):''}`
  }
  if(!fo&&p?.id.startsWith('history-')){
    val+='<div class="rv-alert">八层历史档案 · 可回看坐标和检查结果。当前回退目标是 '+h(v.label)+' 的检查点。</div>'
  }
  if(!fo&&!isTaskEvidence&&u.stage==='checks'){
   val+=`<h4>已保存成板 · 嘉立创复核</h4><div class="rv-metrics">${st('原理图',v.report.schematic_errors)}${st('PCB DRC',v.report.pcb_errors)}${st('飞线',v.report.rats)}${st('引脚差异',v.report.pin_mismatches)}</div>`;
   val+=cfg.issues.map(x=>`<details class="rv-pack"><summary>${h(x.title)}</summary><p>${h(x.body)}</p>${jobs(x.tasks)}</details>`).join('')
  }
  if(!fo&&p?.reviewOnly){
    const bundle = cfg.artifacts.find(r=>r.id===p.artifact)?.files?.filter(x=>x.path.endsWith('.zip')) || [];
    val+='<div class="rv-alert">'+h(v.reviewNote)+'</div>'+files(bundle);
  }
  if(!fo&&!isTaskEvidence&&!p?.reviewOnly)val+=`<h4>可编辑检查点 · ${cfg.steps[code].title}</h4>
    <p>${code==='pour'?'完整嘉立创评审版的归档。':'从完整工程分离的阶段快照，可用于审阅或新建返工副本。'}</p>
    ${button('save','下载 '+ck.name+'.zip',JSON.stringify([ck.file,ck.name+'.zip']),'rv-file')}`;

  if(!fo&&['routing','placement'].includes(u.stage)){
    const history=pages().filter(q=>q.id.startsWith('history-'));
    if(history.length)val+='<h4>历史试错与修订</h4>'+history.map(q=>button('doc',q.title,q.id,'rv-job')).join('');
  }
  const ids=fo?[fo.task,fo.review].filter(Boolean):u.task?[u.task]:p?.tasks?.length?p.tasks:step().tasks;
  if(u.task){
    const runs=(cfg.attempts||[]).filter(a=>a.task===u.task);
    if(runs.length)val+='<h4>本工单运行记录</h4>'+runs.map(a=>button('doc','第 '+a.attempt+' 次','run-'+a.attempt,'rv-chip')).join('');
  }
  val+=ids.length?'<h4>关联工单</h4>'+jobs(ids):'';
 }
 $('panel').innerHTML=val;
 $('panel').scrollTop=0;
 $('root').querySelector('[data-rv=history]')?.classList.toggle('on',u.panel==='history');
}
function sheet(title,content,submit,fn){
 const d=document.createElement('dialog');d.className='rv-dialog';
 d.innerHTML=`<form><h2>${h(title)}</h2>${content}<div role="alert"></div><footer><button type="button" class="outline" id="rv-cancel">取消</button><button type="submit" class="primary">${h(submit)}</button></footer></form>`;
 document.body.append(d);d.showModal();$('cancel').onclick=()=>d.close();d.onclose=()=>d.remove();
 d.querySelector('form').onsubmit=async e=>{
   e.preventDefault();if(d.dataset.busy)return;
   d.dataset.busy=1;d.querySelectorAll('button').forEach(b=>b.disabled=true);
   try{await fn(new FormData(e.target));d.close()}catch(err){d.querySelector('[role=alert]').textContent=err.message}
   finally{delete d.dataset.busy;d.querySelectorAll('button').forEach(b=>b.disabled=false)}
 };
 d.oncancel=e=>{if(d.dataset.busy)e.preventDefault()};
 return d;
}
async function reloadBranch(b){
 cfg=await ask('index');
 reset(b.stage,b.variant);u.branch=b.id;u.version=b.snapshots.length-1;u.focus=b.focus||'';
 render();ctx.notify('工作副本已保存 · '+b.id);
 await ctx.refresh()
}
function revert(){
 const v=board(),cur=fork(),target=cur?.stage||stageOf(u.stage);
 const isPart=viewer?.items?.[0]?.board?.components.some(r=>r[0]===u.focus);
 const reason=u.focus?'复查 '+u.focus+(isPart?' 的位置、朝向、装配间距和引出空间。':' 的参考地、回流与换层。'):'';
 const d=sheet('回退与返工',`<p>${h(v.name)}　只新建工作副本，原始交付和已有修改均保留。</p>
   <label>恢复到<select id="rv-target" name="target">${cur?opt('copy','当前副本 V'+(u.version+1),true):''}${STAGES.map(s=>opt(s,cfg.steps[s].title+' · '+({schematic:'清空后续板图',placement:'保留摆件，移除走线及铜区',routing:'保留走线和过孔，移除铜区',pour:'保留完整成板'})[s],!cur&&target===s)).join('')}</select></label>
   <div id="rv-impact" class="rv-alert"></div>
   <label>问题位置或位号<input name="focus" maxlength="128" value="${h(u.focus)}" placeholder="如 J3、CLK_50M 或右侧连接器"></label>
   <label>问题、原因与优化目标<textarea name="reason" required rows="3" maxlength="1000" placeholder="记录现象和修改后需要复核的内容">${h(reason)}</textarea></label>
   <label class="rv-assign"><input name="assign" type="checkbox" checked>同时派发返工单和独立复核单</label>
   <p>新工单单独排队，复核等待前一张交付。不会启动付费模型或签收。</p>`,'创建返工副本',async data=>{
     const copy=data.get('target')==='copy',stage=copy?cur.stage:data.get('target');
     const result=await ask('restore',{variant:u.code,stage,parent:copy?cur.id:null,expected:copy?snap().file:v.checkpoints[stage].file,focus:data.get('focus').trim(),reason:data.get('reason').trim(),assign:data.has('assign')});
     await reloadBranch(result);
   });
 const update=()=>{
   const target=$('target').value,sel=target==='copy'?cur.stage:target;
   $('impact').textContent='需重新核对　'+cfg.steps[sel].downstream.join(' → ')
 };
 $('target').onchange=update;update()
}
function capture(id){
 const b=cfg.branches.find(x=>x.id===id);
 sheet('采集工作副本',`<p>先在嘉立创 EDA 中保存这个副本。只读取下列目录的工程。</p><code>${h(b.path)}</code>
   <label>修改记录<textarea name="reason" required maxlength="1000" rows="3" placeholder="改了什么，为何修改，还需验证什么"></textarea></label>
   <p>与 V${b.snapshots.length} 对比。采集后仍需重新检查，已有返工单和复核单将按新版本重排。</p>`,'采集并对比',async d=>{
   const result=await ask('capture',{branch:id,expected:b.snapshots.at(-1).file,reason:d.get('reason').trim()});await reloadBranch(result)
 })
}
async function action(op,id){
 const a=sources();
 if(op==='stage'){reset(id);render()}
 else if(op==='board'){if(ctx.project!==id)await ctx.switchProject(id)}
 else if(op==='task')await ctx.task(Number(id));
 else if(op==='history'){u.panel=u.panel==='history'?'summary':'history';details()}
 else if(op==='revert'){stop();revert()}
 else if(op==='capture')capture(id);
 else if(op==='panel'||op==='list'||op==='branches'){u.panel=op==='panel'?id:op==='list'?'files':'branches';details()}
 else if(op==='save')await download(...JSON.parse(id));
 else if(op==='copy'){await navigator.clipboard.writeText(id);ctx.notify('已复制工作副本路径')}
 else if(op==='clearTask'){reset(u.stage);render()}
 else if(op==='prev'||op==='next'||op==='doc'){
    if(!a.length)return;
    const here=a.find(t=>t.id===u.page);
    const range=here?.reviewOnly?a.filter(t=>t.artifact===here.artifact):a;
    u.page=op==='doc'?id:range[(range.findIndex(t=>t.id===u.page)+range.length+(op==='prev'?-1:1))%range.length].id;u.panel='summary';render()
 }else if(op==='record')await showReview(ctx,{item:id});
 else if(op==='original'){reset(u.stage);render()}
 else if(op==='snapshot'){
   const [key,v]=id.split(':'),b=cfg.branches.find(r=>r.id===key);
   reset(b.stage,b.variant);u.branch=key;u.version=Number(v);u.focus=b.focus;render()
 }else if(op==='prior'){u.compare=u.compare==='prior'?'':'prior';render()}
 else if(op==='native'){
   reset('pour','4');u.branch=cfg.native.branch;u.version=cfg.native.version;u.compare='prior';u.focus='CLK_50M';render()
 }
 else if(op==='zoom')viewer?.zoom(Number(id));
 else if(op==='fit')viewer?.fit();
 else if(op==='labels'){u.labels=!u.labels;$('root').querySelector('[data-rv=labels]').classList.toggle('on',u.labels);viewer?.paint()}
 else if(op==='clock'||op==='locate'||op==='pick'){
    const g=viewer?.items?.[0]?.board;if(!g)return;
    const v=op==='clock'?'CLK_50M':op==='pick'?id:$('net').value.trim();
    const f=[...g.components.map(r=>r[0]),...g.nets].find(n=>n.toLowerCase()===v.toLowerCase());
    if(!f&&v){ctx.notify('未找到该位号或网络',true);return}
    u.layer=0;$('layer').value='0';updatePortion(100);pick(f||'');
    if(f)requestAnimationFrame(()=>viewer?.locate());else viewer.fit()
 }else if(op==='play'){
    if(timer){stop();return}
    if(u.portion>=100)updatePortion(0);
    $('play').textContent='暂停';timer=setInterval(()=>{updatePortion(Math.min(100,u.portion+1));if(u.portion>=100)stop()},85)
 }
}
