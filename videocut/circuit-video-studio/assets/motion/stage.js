'use strict';
const {board:B,config:C}=window.MOTION,el=s=>document.querySelector(s),cv=el('canvas'),g=cv.getContext('2d',{willReadFrequently:true});
const {layers:L,summary:S,parts:F,tracks:T,routing:R}=B,[x0,y0,x1,y1]=B.bounds,W=x1-x0,H=y1-y0;
const K=Math.min(1304/W,820.8/H),bw=W*K,bh=H*K,cols=['#ff7964','#f9b864','#e3af40','#66bcab','#f673af','#ad85f6','#4de7e2','#94a9ff','#ed9f59','#71d987','#ffc080','#ce92ff','#68ddbc','#6ea7ff'];
const gold='#ffb556',ink='#0c1220',white='#f2f6ff',soft='#9baec6',mint='#6ff5d4',cl=x=>Math.min(1,Math.max(0,x)),ease=x=>cl(x)**2*(3-2*cl(x));
const at=([x,y])=>[(x-x0)*K+4,(y-y0)*K+4],set=(c,k,v)=>c[k]=v;
function path(c,v){c.beginPath();for(let j=0;j<v.length;j++)c[j?'lineTo':'moveTo'](...at(v[j]))}
function tx(s,x,y,n,color=white,align='left',font='"Microsoft YaHei",sans-serif',weight=600){
 g.font=weight+' '+n+'px '+font;g.textAlign=align;g.fillStyle=color;g.textBaseline='middle';g.fillText(s,x,y)
}
function rect(x,y,w,h,c,r=0){g.fillStyle=c;g.beginPath();g.roundRect(x,y,w,h,r);g.fill()}
function circle(c,x,y,r,co){c.fillStyle=co;c.beginPath();c.arc(x,y,r,0,7);c.fill()}
function layer(){let a=document.createElement('canvas');a.width=Math.ceil(bw)+8;a.height=Math.ceil(bh)+8;let h=a.getContext('2d',{willReadFrequently:true});h.lineCap='round';h.lineJoin='round';return h}
function blend(a,alpha=1){if(alpha<=0)return;g.save();g.globalAlpha*=cl(alpha);g.drawImage(a.canvas,0,0);g.restore()}
const outline=layer(),vias=layer(),traces=L.map(layer),fills=L.map(layer),pads=layer(),fan=layer();
for(const v of B.edges){path(outline,v);outline.lineWidth=2;outline.strokeStyle='#9ac3df';outline.stroke()}
for(const [l,n,pts,holes=[]]of B.fills){
 const c=fills[l];c.fillStyle=cols[l%cols.length];c.beginPath();
 for(const ring of [pts,...holes]){for(let j=0;j<ring.length;j+=2)c[j?'lineTo':'moveTo']((ring[j]-x0)*K+4,(ring[j+1]-y0)*K+4);c.closePath()}
 c.fill('evenodd')
}
for(const v of B.vias){let [x,y]=at(v);circle(vias,x,y,v[2]*K/2,'#ffcb88');circle(vias,x,y,Math.max(.95,v[3]*K/2),'#0b1326')}
function part(c,p){
 for(const a of p.pads){
   let [x,y]=at(a);c.save();c.translate(x,y);c.rotate(-a[4]*Math.PI/180);c.fillStyle=p.side==='F.Cu'?'#ec896d':'#6389e0';
   let w=Math.max(1,a[2]*K),h=Math.max(1,a[3]*K);
   if(a[5]==='circle')circle(c,0,0,w/2,c.fillStyle);
   else{c.beginPath();c.roundRect(-w/2,-h/2,w,h,Math.min(w,h)*(a[5]==='oval'?.48:a[5]==='roundrect'?.21:.04));c.fill()}
   c.restore()
 }
}
for(const p of F)part(pads,p);
function stroke(c,i,u,hot){
 const [l,n,w,pts,m,id,d,len]=T[i],co=cols[l%cols.length];if(u<=0)return;
 let rem=len*u,[x,y]=at(pts[0]);c.beginPath();c.moveTo(x,y);
 for(let j=1;j<pts.length;j++){
    let [a,b]=at(pts[j]),dd=Math.hypot(x-a,y-b)/K,k=u>=1?1:cl(rem/(dd||1));
    x+=k*(a-x);y+=k*(b-y);c.lineTo(x,y);rem-=dd;if(k<1)break
 }
 let sw=Math.max(1.45,w*K);c.lineWidth=sw;c.strokeStyle=co;c.stroke();
 if(hot&&u<1){c.lineWidth=sw+5;c.strokeStyle=co+'3a';c.stroke();circle(c,x,y,7,co+'40');circle(c,x,y,3.4,white)}
}
for(let i=0;i<T.length;i++)stroke(traces[T[i][0]],i,1,false);
for(let i of B.fan)stroke(fan,i,1,false);
const routes=R.map(([l,arr])=>{
 let ids=[],sum=0;
 for(let list of arr){
    const v=list.map(i=>T[i][6]).filter(x=>x!=null),base=v.length?Math.min(...v):0;
    const longest=Math.max(.01,...list.map(i=>(T[i][6]??base)-base+T[i][7]));
    for(let i of list){let t=T[i],pos=t[6]==null?0:(t[6]-base)/longest;ids.push([i,sum,pos,t[6]==null?1:t[7]/longest])}
    sum+=Math.sqrt(list.length)
 }
 return ids.map(([i,x,p,d])=>[i,x/(sum||1)*.64+p*.26,Math.max(.016,d*.26)])
});
let phases=[['开场',0],['摆件',4],['扇出',10],['逐层走线',12],['过孔',C.via],['叠层',C.via+2],['成品',C.via+8]];
const imgs=[],poses=[],extraImages=C.shots.map(s=>(s.urls||[]).map(getImage));
function getImage(url){const a=new Image();a.src=url;return a}
for(let i=1;i<=C.models;i++)imgs.push(getImage('../model/'+String(i).padStart(4,'0')+'.png'));
for(let u of C.poses)poses.push(getImage(u));
const music=new Audio(C.audio);music.preload='auto';
function card(n,x,y,a,co){rect(x,y,243,43,a?'#213347':'#121d30',7);rect(x+13,y+12,7,19,co,2);tx(n,x+32,y+22,22,a?white:soft,'left','Consolas')}
function render(t){
 let pos=C.grid.findIndex(s=>s>t)-1;if(pos===-2)pos=C.grid.length-2;
 let j=Math.max(0,pos),f=cl((t-C.grid[j])/(C.grid[j+1]-C.grid[j])),u=pos<0?0:j+f;
 const now=u,ev=C.events[j],extra=ev.insert>=0,chapter=C.chapters.reduce((a,q,k)=>now>=q[1]?k:a,0);u=ev.sourceBeat+f;
 let idx=phases.reduce((a,q,k)=>u>=q[1]?k:a,0),v=C.via,bb=idx===3?Math.min(R.length-1,Math.floor((u-12)/2)):-1;
 let active=bb>=0?R[bb][0]:-1,p=bb>=0?(u-12)/2-bb:0,stack=u>=v+2&&u<v+8;
 let r=cl((u-v-8)/4),intro=u<4,fin=u>=v+8,fade=intro?1-ease(u-3):fin?ease((u-v-8)*2):0;
 let model=!extra&&imgs.length&&(intro||fin),phase=C.events[j],meter=Math.min(100,Math.round(cl(now/(C.count-1))*100));
 let bg=g.createRadialGradient(930,510,40,960,540,1120);bg.addColorStop(0,'#152640');bg.addColorStop(1,'#070c16');rect(0,0,1920,1080,bg);
 for(let y=100;y<990;y+=32)for(let x=0;x<1920;x+=32)circle(g,x,y,1.1,'#29405b');
 g.save();
 if(extra)drawInsert(ev,f);else if(!model||fade<1){
   let k=stack?Math.sin(Math.PI*cl((u-v-2)/6)):0,mid=cl((u-v-2.7)/4.6)*(L.length-1),gap=Math.min(154,510/Math.max(1,L.length-1))*k;
   g.translate(960,540);
   if(stack){
      g.rotate(-.095*k);g.scale(1-.145*k,1-.145*k);
      for(let l=L.length-1;l>=0;l--){
        g.save();g.translate((l-(L.length-1)/2)*gap*.29,(l-(L.length-1)/2)*gap);g.transform(1,.1*k,-.27*k,1-.73*k,0,0);
        g.translate(-bw/2-4,-bh/2-4);let base=L.length<=4?.48:.17,a=base+(1-base)*cl(1-Math.abs(l-mid));
        if(L.length<=4){
          g.save();g.globalAlpha=a*.115;g.fillStyle=cols[l];g.beginPath();
          for(const v of B.edges)for(let j=0;j<v.length;j++)g[j?'lineTo':'moveTo'](...at(v[j]));g.fill('evenodd');g.restore()
        }
        blend(fills[l],a*.87);blend(traces[l],a);blend(outline,L.length<=4?.68+.32*a:a*.95);
        if(L.length<=4)blend(vias,a*.38);
        if(l===0)blend(pads,a*.34);g.restore()
      }
   }else{
     g.translate(-bw/2-4,-bh/2-4);
     if(intro||fin){for(const [l] of R)blend(traces[l],.41);blend(pads,.81);blend(vias,.59);blend(fills[0],.14)}
     else if(u<10){
        for(let [ix,ids] of B.place.entries())for(let [q,i] of ids.entries()){
            let st=ix<3?4+ix:7+Math.floor(3*q/ids.length);
            let a=ease((u-st-.16*(q%7)/7)*3);if(!a)continue;
            g.save();g.globalAlpha=a;g.translate(0,-43*(1-a));part(g,F[i]);g.restore()
        }
     }else{
        blend(pads,u<12?.89:.46);
        if(u<12){B.fan.forEach((i,k)=>stroke(g,i,cl((u-10-(k%11)*.021)*.91),true))}
        else{
         blend(fan,.45);
         for(let z=0;z<R.length;z++){
            let l=R[z][0];if(z<bb||u>=v)blend(traces[l],u>=v?.56:.19);
            if(z===bb){
              if(B.fills.length){g.save();g.beginPath();g.rect(0,0,(bw+8)*ease(p*1.18),bh+8);g.clip();blend(fills[l],routes[z].length<12?.72:.24);g.restore()}
              for(const [i,delay,d]of routes[z])stroke(g,i,cl((p-delay)/d),true);
              if(p>.86){const a=bw*(p-.86)/.14;let grad=g.createLinearGradient(a-108,0,a,0);grad.addColorStop(0,'#64f7ff00');grad.addColorStop(1,'#9bffff66');rect(a-108,0,108,bh,grad);rect(a-2,0,2,bh,mint)}
            }
         }
         if(u>=v){g.save();g.beginPath();g.rect(0,0,bw+8,(bh+8)*ease(u-v));g.clip();blend(vias,.99);g.restore()}
        }
     }
     blend(outline,.92)
   }
 }
 g.restore();
 if(model){g.save();g.globalAlpha=fade;const im=imgs[intro?imgs.length-1:Math.round(r*(imgs.length-1))];
    if(C.modelInset){
      const h=Math.round(1080*C.modelInset),w=Math.round(1920*C.modelInset);
      g.drawImage(im,0,0,1,im.height,0,h,w,1080-2*h);
      g.drawImage(im,im.width-1,0,1,im.height,1920-w,h,w,1080-2*h);
      g.drawImage(im,w,h,1920-2*w,1080-2*h)
    }else g.drawImage(im,0,0,1920,1080);g.restore()}
 let bars=fin&&!extra?ease((u-v-9)*.6):0;
 rect(0,0,1920,85+bars*16,'#070e1af5');rect(0,978-bars*14,1920,102+bars*14,'#070e1af7');
 const first=Math.max(0,Math.min(chapter-5,C.chapters.length-12));
 C.chapters.slice(first,first+12).forEach(([n,a],z)=>{let x=45+z*1420/Math.min(12,C.chapters.length),on=z+first===chapter;tx(n,x,43,25,on?gold:soft);if(on)rect(x,76,98,4,gold)});
 rect(0,83,1920,2,'#2b3b52');rect(0,83,1920*cl(now/C.count),3,gold);
 const scale=1+(C.heavy.includes(j)?.06:.03)*Math.exp(-f*7);
 g.save();g.translate(1685,45);g.scale(scale,scale);rect(-167,-31,333,62,'#edf1fa',10);tx('回放进度',-148,-6,21,ink);tx(meter+'%',142,-6,25,ink,'right','Consolas');rect(-145,13,290,6,'#bcc4d2',3);rect(-145,13,2.9*meter,6,meter>=80?'#cb573e':meter>=50?'#ea9c2b':'#148c77',3);g.restore();
 if(!extra&&!intro&&!fin){
    let tag=stack?'铜层':bb>=0?'走线层':'板图';
    tx(tag,50,171,25,soft);tx(stack?String(1+Math.round(cl((u-v-2.7)/4.6)*(L.length-1))).padStart(2,'0')+' / '+L.length:bb>=0?String(bb+1).padStart(2,'0')+' / '+R.length:idx===1?'PCB':B.main,48,226,45,white,'left','Consolas');
    if(!stack){
      tx('COPPER  /  '+L.length,1633,142,23,soft,'left','Consolas');
      for(let i=0;i<L.length&&i<16;i++){let done=R.some(([l],z)=>l===i&&(z<bb||z===bb&&p>.92||u>=v));card(L[i]+(done?'  ✓':''),1630,179+48*i,i===active,cols[i%cols.length])}
    }
    if(stack&&L.length<=4){
      let k=Math.sin(Math.PI*cl((u-v-2)/6)),mid=cl((u-v-2.7)/4.6)*(L.length-1);
      if(k>.42)for(let l=0;l<L.length;l++){
        const y=540+(l-(L.length-1)/2)*154*k*(1-.145*k);
        g.save();g.globalAlpha=ease((k-.42)/.28);circle(g,1702,y,5,cols[l]);tx(L[l],1724,y,24,Math.round(mid)===l?white:soft,'left','Consolas');g.restore()
      }
    }
    if(poses.length&&!stack){const y=894-(1-f)**2*17;g.save();g.globalAlpha=.38;g.fillStyle='#000';g.beginPath();g.ellipse(148,925,77,11,0,0,7);g.fill();g.restore();g.drawImage(poses[Math.floor(t*C.poseFps)%poses.length],31,y-197,229,229)}
    if(idx===2&&B.fan.length){let chip=F.find(o=>o.ref===B.main);let [x,y]=at([chip.x,chip.y]);g.save();g.translate(960-bw/2-4,540-bh/2-4);g.lineWidth=3;g.strokeStyle='#ffe397';g.beginPath();g.arc(x,y,45+100*(u-10),0,7);g.globalAlpha=cl(1-(u-10)/2);g.stroke();g.restore()}
 }
 if(!extra&&(intro||fin)){
    const words=C.title.split(/\s+\/\s+/);
    if(words.length===2&&C.modelInset){tx(words[0],52,169,36,white);tx(words[1],53,214,28,gold,'left','Consolas');tx(S.copper+' Cu',54,254,22,soft)}
    else {tx(C.title,52,174,34,white);tx(S.copper+' Cu   /   '+S.routes.length+' 走线层',54,222,24,gold)}
    tx(model?(C.modelLabel||'Blender  /  正面简模'):'工程几何回放',1866,173,24,white,'right');
 }
 const cap=phase.caption;
 tx(cap,58,1023,32,white);
 tx(C.credit,1860,1012,21,soft,'right','"Microsoft YaHei",sans-serif',400);
 tx(extra?C.shots[ev.insert].label:'成板重建  /  动画进度',1860,1047,20,soft,'right','"Microsoft YaHei",sans-serif',400);
}
document.title=C.title+' · PCB 回放';
const btn=el('#play'),slider=el('#time'),D=C.grid.at(-1);slider.max=D;
function show(t){t=Math.min(t,D-.0001);render(t);slider.value=t;el('#stamp').textContent=t.toFixed(2)+' / '+D.toFixed(2)+'s'}
function stop(){cancelAnimationFrame(raf);music.pause();btn.textContent='播放'}
let raf=0;function loop(){if(music.paused)return;if(music.currentTime>=D){stop();return}show(music.currentTime);raf=requestAnimationFrame(loop)}
function jump(t){stop();music.currentTime=t;show(t)}
slider.oninput=()=>jump(+slider.value);btn.onclick=async()=>{if(!music.paused)return stop();if(music.currentTime>=D-.06)jump(0);await music.play();btn.textContent='暂停';loop()};
music.onended=()=>{stop();show(D)};
for(const [n,j]of C.chapters){let e=document.createElement('button');e.textContent=n;e.onclick=()=>jump(C.grid[j]);el('#jump').append(e)}
window.FILM_DURATION=D;
fullNavigation();
Promise.all([...imgs,...poses,...extraImages.flat()].map(a=>a.decode())).then(()=>{show(0);el('#note').textContent=C.credit;window.frameAt=(t,q=.96)=>{render(t);return cv.toDataURL('image/jpeg',q)};window.READY=true}).catch(e=>{el('#note').textContent=String(e);throw e})
