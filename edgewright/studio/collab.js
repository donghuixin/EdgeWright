// Independent dialog. All operations are scoped to the active project and run through the local owner API.
(() => {
  const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
  const cut = (v,n=75) => String(v||'').length>n ? v.slice(0,n)+'…' : v;
  const when = n => new Date(n*1000).toLocaleString('zh-CN',{hour12:false});
  const blank = s => '<p class="ch-muted">'+esc(s)+'</p>';
  const label=(s,field)=>'<label><span>'+esc(s)+'</span>'+field+'</label>';
  const option=(id,text,active)=>'<option value="'+esc(id)+'" '+(active?'selected':'')+'>'+esc(text)+'</option>';
  const select=(id,options,multi=false)=>'<select id="ch-'+id+'" '+(multi?'multiple':'')+'>'+options+'</select>';
  const input=(id,hint='',type='text',v='')=>'<input id="ch-'+id+'" placeholder="'+esc(hint)+'" type="'+type+'" value="'+esc(v)+'">';
  const area=(id,hint)=>'<textarea id="ch-'+id+'" rows="3" placeholder="'+esc(hint)+'"></textarea>';
  const btn=(action,label,id='',primary=false)=>'<button type="button" class="'+(primary?'primary':'outline')+'" data-ch="'+esc(action)+'" data-id="'+esc(id)+'">'+esc(label)+'</button>';
  const box=(heading,body)=>'<section class="ch-box"><h3>'+esc(heading)+'</h3>'+body+'</section>';
  const row=s=>'<div class="ch-row">'+s+'</div>';
  const feed=(items,empty)=>items.length?items.join(''):blank(empty);
  const item=(heading,body,extra='')=>'<div class="ch-item"><small>'+esc(heading)+'</small><p>'+esc(body)+'</p>'+extra+'</div>';
  const tabs=['会话与协商','派工与会签','设计记忆','后台唤醒','用量与额度'];
  let root, ctx, S, hub, use, tab=0, room='team', search='', job='', busy=false, page=0;
  const $=id=>root.querySelector('#ch-'+id);
  const val=id=>$(id)?.value||'';
  const agentName=id=>id==='owner'?'项目负责人':id==='team'?'研发群组':(S.agents.find(a=>a.id===id)?.name||id);
  const staff=(id,selected='',multi=false,extra='')=>select(id,extra+S.agents.filter(a=>!a.paused||id==='room').map(a=>option(a.id,a.name+' · '+a.id,a.id===selected)).join(''),multi);
  const active=()=>S.tasks.filter(t=>t.active!==false&&t.state!=='superseded');
  function chats(){
    const chat=feed(hub.messages.map(m=>item(agentName(m.author)+' → '+agentName(m.room)+' · '+when(m.at)+(m.task?' · #'+m.task:''),m.body)),'暂无消息。选择一名工程师建立持续会话，选择研发群组分享项目情况。');
    const qs=feed(hub.questions.map(q=>item('#'+q.task+' · '+agentName(q.author)+' → '+agentName(q.target),q.body,
      (q.child?blank('已派协商工单 #'+q.child+'，负责人也可以直接答复。'):'')+
      input('reply'+q.id,'补充工况或结论')+btn('reply','答复并继续',q.id))),'没有等待答复的问题。');
    return box('沟通记录',row(staff('room',room,false,option('team','研发群组',room==='team'))+btn('space','导出个人工作区'))+
      '<div id="ch-log">'+chat+'</div>'+area('body','写一条项目记录，或向指定工程师发起研判')+
      row(btn('post','保存消息')+(room==='team'?'':btn('send','发送并派研判','',true)))+
      (room==='team'?'<details><summary>邀请工程师讨论</summary>'+blank('选择 2 至 8 人，按列表顺序接力研判。答复对项目组可见，派单后需领取或授权运行。')+
        '<div class="ch-review">'+S.agents.filter(a=>!a.paused).map(a=>'<label><input type="checkbox" name="vote" value="'+esc(a.id)+'">'+esc(a.name)+'</label>').join('')+'</div>'+btn('discuss','发起群组讨论','',true)+'</details>':'')+
      blank('私聊在该项目中持续保存。授权模型接单时会附带相关消息、群组近况与有效决策。'))+box('等待协商 · '+hub.questions.length,qs);
  }
  function jobs(){
    const list=active();
    if(!list.length)return box('派工',blank('先使用总架构师规划，或为团队创建工单。'));
    const t=list.find(t=>String(t.id)===String(job))||list[0];
    job=t.id;
    const head=select('job',list.map(a=>option(a.id,'#'+a.id+' '+cut(a.title,42)+' · '+agentName(a.agent),t.id===a.id)).join(''));
    let body=blank(t.waiting||t.summary||t.state);
    if(t.state==='done'){
      const ballots=hub.votes.filter(v=>v.subject===t.id&&!v.stale);
      body+=feed(ballots.map(v=>item('会签 #'+v.task+' · '+agentName(v.reviewer),({approve:'赞同',revise:'要求修改'})[v.vote]||'待提交明确意见')),'此版本尚未发起联合评审。');
      if(!ballots.length&&t.decision!=='accepted')body+=blank('选择 2 至 8 位交付人以外的成员。全部赞同后仍由负责人验收。')+
        '<div class="ch-review">'+S.agents.filter(a=>a.id!==t.agent&&!a.paused).map(a=>'<label><input type="checkbox" name="vote" value="'+esc(a.id)+'">'+esc(a.name)+'</label>').join('')+'</div>'+btn('panel','发起联合评审','',true);
    }else{
      body+=row(staff('agent')+btn('transfer','改派'))+blank('原工单号与历史保留。改派进行中的研判会立即撤销旧凭据，已经发出的 API 请求仍可能计费。');
      if(t.action==='consult'){
        body+=area('body','向同事询问所需信息，或填写接管后的人工结论')+
          row(staff('target','',false,option('owner','项目负责人',true))+btn('ask','等待答复'))+
          row(t.hold?.kind==='human'?btn('human','提交人工结论','',true):btn('takeover','人工接管'))+
          (t.hold&&t.hold.kind!=='question'?btn('resume_task','恢复自动领取'):'');
      }
    }
    return box('选择工单',head+body)+box('协作记录',feed(hub.messages.filter(m=>m.task===t.id).map(m=>item(agentName(m.author)+' · '+when(m.at),m.body)),'暂无讨论记录。')+
      blank('研判执行者可用 checkpoint 保存断点，提交问询后释放执行权。答案会进入下次领取的工作包。'));
  }
  function memory(){
    const cards=hub.memory.map(m=>item((m.stale?'已失效 · ':'')+(m.kind==='lesson'?'经验':'决策')+' · '+when(m.at)+(m.source?' · '+m.source:'')+(m.task?' · #'+m.task:''),m.body));
    return box('记录一条决策或经验',select('kind',option('decision','设计决策')+option('lesson','复盘经验'))+area('body','选了什么，为什么，依据和失效条件是什么？')+
      label('关联工程输入',select('source',option('','项目通用')+Object.keys(S.inputs).filter(k=>!k.startsWith('rd-spec-')).map(k=>option(k,k)).join('')))+
      label('关联已交付工单',select('baseline',option('','不指定')+active().filter(t=>t.state==='done').map(t=>option(t.id,'#'+t.id+' '+t.title)).join('')))+
      btn('remember','写入经验库','',true)+blank('关联版本失效后，记录仍可检索，但不会作为有效依据传给后续研判。'))+
      box('检索记录',row(input('search','关键词','search',search)+btn('search','搜索'))+feed(cards,'暂无匹配记录。'));
  }
  function wake(){
    const runner=hub.runner[0];
    return box('定时唤醒',blank('在仓库根目录启动监听器，保持进程运行。默认只执行本地工具。')+
      '<pre>python -m edgewright watch -w "项目目录"</pre>'+
      blank(runner?'上次心跳 '+when(runner.at)+'，事件游标 '+runner.cursor:'尚无监听心跳。')+
      label('到时执行',staff('alarmagent','',false,option('','提醒群组并运行就绪工单',true)))+area('body','提醒事项，或指定成员的研判任务')+
      row(label('首次延时（秒）',input('delay','','number',60))+label('重复间隔（秒）',input('period','','number',0)))+
      blank('间隔为 0 时只执行一次。循环间隔至少 60 秒。指定成员会创建研判单。')+btn('alarm','添加定时任务','',true))+
      box('待执行 · '+hub.alarms.length,feed(hub.alarms.map(a=>item(when(a.due)+' · '+(a.period?'每 '+a.period+' 秒':'单次')+' · '+agentName(a.agent||'team'),a.body,btn('cancel_alarm','取消',a.id))),'暂无定时任务。')+
      '<h3>等待恢复</h3>'+feed(hub.holds.map(h=>item('#'+h.task,h.reason+(h.until?' · '+when(h.until):''))),'当前没有异常等待。'));
  }
  function quota(){
    const total=use.total;
    const amounts=a=>Object.entries(a.costs||{}).map(([k,v])=>k+' '+v).join(' · ')||'—';
    const render=(name,arr)=>'<h4>'+name+'</h4>'+feed(Object.entries(arr).map(([k,v])=>item(k+' · '+v.calls+' 次 · '+v.unknown_tokens+' 次未知','输入 '+(v.input_tokens??'—')+' / 输出 '+(v.output_tokens??'—')+' · '+amounts(v))),'暂无记录');
    return box('项目用量',row('<strong>'+esc(total.calls)+' 次研判</strong><strong>'+esc(total.total_tokens??'未知')+' Token</strong>')+blank('已知费用 '+amounts(total)+' · '+total.unknown_cost+' 次费用未知。估算取自手填单价，非服务商账单。')+
      render('按工程师',use.agents)+render('按模型配置',use.profiles))+
      box('限制后续调用',row(select('scope',option('project','整个项目')+option('agent','单个工程师')+option('profile','单个模型'))+'<div id="ch-targetwrap"></div>')+
      row(label('次数',input('calls','不限','number'))+label('Token',input('tokens','不限','number')))+
      row(label('费用',input('cost','不限','number'))+label('币种',input('currency','USD','text','USD')))+
      blank('保存会替换该范围的全部限额。费用或 Token 未知时按相应限额暂停准入，单次用量以服务商事后回传为准。')+
      btn('limit','保存额度','',true)+feed(use.limits.map((l,i)=>item(l.target||'项目','次数 '+(l.max_calls??'—')+' · Token '+(l.max_tokens??'—')+' · '+l.currency+' '+(l.max_cost??'—'),btn('clear','清除此条',i))),'未设置项目额度。'));
  }
  function draw(){
    root.innerHTML='<div class="ch-head"><div><small>EdgeWright　/　'+esc(S.name)+'</small><h2>协作中心</h2></div>'+row(btn('refresh','刷新')+btn('close','关闭'))+'</div><div class="ch-tabs">'+tabs.map((s,i)=>btn('tab',s,i,i===tab)).join('')+'</div><div id="ch-error" role="status"></div><div class="ch-grid">'+[chats,jobs,memory,wake,quota][tab]()+'</div>';
    if($('log'))$('log').scrollTop=$('log').scrollHeight;
  }
  async function load(){
    const seq=++page;
    const result=await Promise.all([ctx.api('status',{},true),ctx.api('hub',tab===2?{q:search}:tab===0?{room}:tab===1&&job?{task:Number(job)}:{},true),ctx.api('usage',{},true)]);
    if(page!==seq)return;
    [S,hub,use]=result;
    if(S.project!==ctx.project)throw Error('项目已切换，请重新打开。');
    draw();
  }
  async function go(op,id){
    if(op==='close'){root.close();return;}
    if(op==='tab'){tab=Number(id);return load();}
    if(op==='refresh')return load();
    if(op==='search'){search=val('search');return load();}
    const p={};
    if(['post','send'].includes(op))Object.assign(p,{body:val('body'),room,send:op==='send'});
    if(op==='space'){
      if(room==='team')throw Error('请先选择要导出的工程师。');
      const r=await ctx.api('space',{agent:room});$('error').textContent='导出目录 '+r.workspace;return;
    }
    if(op==='reply')Object.assign(p,{question:+id,body:val('reply'+id)});
    if(['transfer','takeover','ask','human','resume_task','panel'].includes(op))p.task=+job;
    if(op==='transfer')p.agent=val('agent');
    if(op==='ask'||op==='human')Object.assign(p,{body:val('body'),target:val('target')});
    if(op==='discuss')p.body=val('body');
    if(op==='panel'||op==='discuss')p.reviewers=Array.from(root.querySelectorAll('input[name=vote]:checked'),x=>x.value);
    if(op==='remember')Object.assign(p,{body:val('body'),kind:val('kind'),source:val('source'),task:+val('baseline')||null});
    if(op==='alarm')Object.assign(p,{body:val('body'),delay:+val('delay'),period:+val('period'),agent:val('alarmagent')});
    if(op==='cancel_alarm')p.id=+id;
    if(op==='clear'){const r=use.limits[+id];Object.assign(p,{scope:r.scope,target:r.target});}
    if(op==='limit'){
      const num=k=>val(k)===''?null:Number(val(k));
      Object.assign(p,{scope:val('scope'),target:val('target'),max_calls:num('calls'),max_tokens:num('tokens'),max_cost:num('cost'),currency:val('currency')});
      if([p.max_calls,p.max_tokens,p.max_cost].every(v=>v===null))throw Error('请至少设置一项额度。');
    }
    if(['transfer','takeover','clear'].includes(op)&&!window.confirm('确定继续？该操作会立即生效。'))return;
    await ctx.api(op==='send'?'post':op==='clear'?'limit':op,p);
    await ctx.refresh();await load();$('error').textContent='已保存';
  }
  async function guard(fn){
    if(busy)return;busy=true;
    try{await fn();}catch(e){if($('error'))$('error').textContent=e.message;else ctx.notify(e.message);}finally{busy=false;}
  }
  window.ewCollab={open:async state=>{
    ctx=state;tab=0;room='team';search='';job='';
    if(!root){
      root=document.createElement('dialog');root.id='ew-hub';document.body.appendChild(root);
      root.onclick=e=>{const b=e.target.closest('[data-ch]');if(b)guard(()=>go(b.dataset.ch,b.dataset.id));};
      root.onchange=e=>{
        if(e.target===$('job')){job=e.target.value;guard(load);}
        if(e.target===$('room')){room=e.target.value;guard(load);}
        if(e.target===$('scope'))$('targetwrap').innerHTML=val('scope')==='agent'?staff('target'):val('scope')==='profile'?select('target',S.models.map(m=>option(m.id,m.id)).join('')):'';
      };
    }
    await load();root.showModal();
  }};
})();
