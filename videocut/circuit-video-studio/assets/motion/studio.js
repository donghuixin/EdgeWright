'use strict';
// Loaded before stage.js. Canvas, transforms and the beat clock belong to the same stage.
function drawInsert(event, fraction) {
 const shot = C.shots[event.insert], p = cl((event.offset + fraction) / shot.beats);
 const frames = extraImages[event.insert];
 g.save();
 g.beginPath(); g.rect(0,86,1920,892); g.clip();
 if(shot.kind==='book')drawSheet(shot,frames,event.offset+fraction);
 else if(shot.kind==='layout')drawLayout(shot,p);
 else if (shot.kind === 'capture' || shot.kind === 'orbit') {
   const im = frames[Math.round(p * (frames.length-1))];
   const s = Math.min(1920/im.width,892/im.height) * (shot.kind==='capture' ? .95+.05*ease(p) : 1);
   const w = im.width*s, h = im.height*s;
   g.drawImage(im,960-w/2,532-h/2,w,h);
 } else if (shot.kind==='schematic') {
   const {paths,bounds:[a,b,c,d]} = shot.drawing;
   const z = Math.min(1600/(c-a),735/(d-b))*(1+.04*ease(p));
   const xy = ([x,y])=>[960+z*(x-(a+c)/2),532+z*(y-(b+d)/2)];
   const symbols=shot.drawing.symbols||[];
   for (let i=0;i<symbols.length;i++){
     const [ref,shapes]=symbols[i], points=shapes.flat().map(xy);
     const left=Math.min(...points.map(q=>q[0])), top=Math.min(...points.map(q=>q[1]));
     const next=cl((p-i*.09/symbols.length)/.11);
     if(next<=0)continue;
     g.save();g.globalAlpha=next;g.strokeStyle='#96c4ed';g.lineWidth=2;
     for(const shape of shapes){
       g.beginPath();
       shape.forEach((point,j)=>g[j?'lineTo':'moveTo'](...xy(point)));
       g.stroke();
     }
     tx(ref,left+3,top-10,17,white,'left','Consolas');
     g.restore();
   }
   const colors = [mint,gold,'#91caff','#ed8f84','#dcbcff'];
   const nets = [...new Set(paths.map(q=>q[0]))];
   const lengths = paths.map(([,u,v])=>Math.hypot(u[0]-v[0],u[1]-v[1]));
   let left=lengths.reduce((a,b)=>a+b,0)*cl(symbols.length?(p-.16)/.76:p*1.12);
   const labels=[];
   g.lineCap='round';
   for (let i=0;i<paths.length && left>0;i++){
     const [net,u,v]=paths[i], [x,y]=xy(u), [X,Y]=xy(v), s=cl(left/lengths[i]);
     const ex=x+s*(X-x),ey=y+s*(Y-y),color=colors[nets.indexOf(net)%colors.length];
     g.beginPath();g.moveTo(x,y);g.lineTo(ex,ey);
     g.strokeStyle=color+'22';g.lineWidth=10;g.stroke();g.strokeStyle=color;g.lineWidth=2.8;g.stroke();
     if (s<1){circle(g,ex,ey,18,color+'48');circle(g,ex,ey,5,white)}
     if (!labels.some(q=>q[0]===net || (Math.abs(q[2]-y)<34 && Math.abs(q[1]-x)<235)) && labels.length<6 && Math.abs(X-x)>100)
       labels.push([net,x,y,color]);
     left-=lengths[i];
   }
   for(const [n,x,y,color] of labels)tx(n,Math.min(1630,x+6),y-18,20,color,'left','Consolas');
 } else {
   g.translate(956-bw/2,528-bh/2);
   blend(outline,.82);
   if (shot.kind==='nets'){
     for(const h of traces)blend(h,.105);
     blend(pads,.15);blend(vias,.22);
     const tracks=T.map((t,i)=>[i,shot.nets.indexOf(t[1])]).filter(q=>q[1]>=0);
     // Draw each bundle in source record order, without claiming a signal transit time.
     const totals=shot.nets.map(()=>0), used=totals.slice();
     for(const [,n] of tracks)totals[n]++;
     g.lineCap='round';g.shadowBlur=8;g.shadowColor='#83faff';
     for(const [i,n] of tracks)stroke(g,i,cl(p*1.2*totals[n]-used[n]++),true);
   } else {
     g.globalAlpha=.8;g.drawImage(frames[0],4,4,bw,bh);g.globalAlpha=1;
     const lines=shot.lines;
     for(let i=0;i<lines.length;i++){
       const v=lines[i], stop=Math.floor(cl(p*1.65-(i%11)*.025)*(v.length-1));
       if(stop<1)continue;
       path(g,v.slice(0,stop+1));g.lineWidth=1.4;g.strokeStyle='#d7fbff72';g.stroke();
       const j=Math.floor(((p*2+i*.618)%1)*stop);
       circle(g,...at(v[j]),2.15,'#e1fffe');
     }
   }
 }
 g.restore();
}


// Always finish on the complete print, including bus graphics, symbols, notes and title block.
function drawSheet(shot,frames,time){
 const i=Math.min(frames.length-1,Math.floor(time/shot.per)),j=time/shot.per-i;
 const page=shot.pages[i],im=frames[i],z=Math.min(1520/page.width,858/page.height);
 const w=page.width*z,h=page.height*z,left=960-w/2,top=532-h/2;
 const u=cl((j-.09)/.68);
 g.save();g.translate(left,top);g.scale(z,z);
 g.globalAlpha=.15+.85*ease(j/.16);g.drawImage(im,0,0,page.width,page.height);
 g.globalAlpha=1;
 if(u<1){
   // Hide only as-yet undrawn centerlines. The other pixels remain from the source print.
   const lanes=7;
   g.lineCap='round';
   const fronts=[];
   g.beginPath();
   for(let k=0;k<page.wires.length;k++){
     const [x,y,X,Y]=page.wires[k];
     const rank=k*lanes/page.wires.length;
     const v=cl((u-(rank%1)*.78)/.22);
     if(v>=1)continue;
     const a=x+v*(X-x),b=y+v*(Y-y);
     g.moveTo(a,b);g.lineTo(X,Y);
     if(v>0)fronts.push([x,y,a,b]);
   }
   g.strokeStyle='#0a1625';g.lineWidth=2.1;g.stroke();
   for(const [x,y,a,b] of fronts){
     g.beginPath();g.moveTo(x,y);g.lineTo(a,b);g.lineWidth=1.15;
     g.strokeStyle='#62f7dd';g.stroke();circle(g,a,b,1.42,'#e9fffc');
   }
   for(let k=0;k<page.units.length;k++){
     const [,x,y]=page.units[k],a=(j-k/page.units.length*.17)/.12;
     if(a>=0&&a<1){g.globalAlpha=1-a;g.strokeStyle=gold;g.lineWidth=1.2;g.beginPath();g.arc(x,y,4+11*a,0,7);g.stroke()}
   }
 }
 g.restore();
 const n=shot.pages.length;
 tx('SCH',62,167,22,soft,'left','Consolas');
 tx(String(i+1).padStart(2,'0'),58,222,60,white,'left','Consolas');
 for(let k=0;k<n;k++){
   const y=300+615*k/n;
   rect(64,y,k===i?80:33,Math.min(5,500/n),k===i?gold:k<i?mint:'#374760');
 }
 if(page.units.length){
   tx('器件单元',1660,165,22,soft);
   tx(String(page.units.length),1659,216,44,white,'left','Consolas');
   const refs=[...new Set(page.units.map(q=>q[0]))].sort((a,b)=>a.localeCompare(b,'en',{numeric:true}));
   const step=Math.max(1,Math.ceil(refs.length/18));
   for(let k=0;k<refs.length;k++){
     const col=k%step,row=Math.floor(k/step);
     tx(refs[k],1660+col*225/step,296+row*33,Math.min(19,74/step),k/refs.length<j*2?mint:soft,'left','Consolas',400);
   }
 }
}

// Footprint envelopes are derived from pad bounds. Physical pad centers are never moved at rest.
function drawLayout(shot,p){
 const both=shot.top.length&&shot.back.length;
 const phase=!both?2:p<.36?0:p<.84?1:2;
 const ids=phase===0?shot.top:phase===1?shot.back:[...shot.back,...shot.top];
 const u=!both?cl(p/.85):phase===0?p/.36:phase===1?(p-.36)/.48:1;
 const mirror=phase===1||(!shot.top.length&&phase===2);
 g.save();g.translate(960,532);g.scale(mirror?-1:1,1);g.translate(-bw/2-4,-bh/2-4);
 g.beginPath();for(const v of B.edges)for(let j=0;j<v.length;j++)g[j?'lineTo':'moveTo'](...at(v[j]));
 g.fillStyle='#0c352f';g.fill('evenodd');
 blend(outline);
 for(const i of shot.free)if(phase===2||(phase===0)===(F[i].side==='F.Cu'))part(g,F[i]);
 let landed=0;
 for(const [k,i] of ids.entries()){
   const item=F[i],a=ease((u-.78*k/ids.length)/.115);
   if(a<=0)continue;
   const [x,y]=at([item.x,item.y]);
   const front=item.side==='F.Cu';
   g.save();g.globalAlpha=a*(both&&phase===2&&!front?.5:1);
   g.translate(0,-38*(1-a));
   const box=item.pads.map(pad=>{
     const [px,py]=at(pad),r=pad[4]*Math.PI/180;
     const dx=(Math.abs(Math.cos(r))*pad[2]+Math.abs(Math.sin(r))*pad[3])*K/2;
     const dy=(Math.abs(Math.sin(r))*pad[2]+Math.abs(Math.cos(r))*pad[3])*K/2;
     return [px-dx,py-dy,px+dx,py+dy];
   });
   const edge=(n,f,d)=>box.length?f(...box.map(b=>b[n])):d;
   const l=edge(0,Math.min,x-3),t=edge(1,Math.min,y-3);
   const w=edge(2,Math.max,x+3)-l,h=edge(3,Math.max,y+3)-t;
   rect(l-1,t-1,w+2,h+2,'#101925',1.8);
   part(g,item);
   g.strokeStyle=front?'#ffbd78':'#81c4ff';g.lineWidth=.8;g.strokeRect(l-1,t-1,w+2,h+2);
   if(w>38&&h>20){
     g.save();g.translate(l+w/2,t+h/2);if(mirror)g.scale(-1,1);
     rect(-18,-9,36,18,'#142336ec',3);tx(item.ref,0,0,12,white,'center','Consolas');g.restore();
   }
   if(a<1)circle(g,x,y,7*(1-a)+2,'#8dffdd9e');else landed++;
   g.restore();
 }
 g.restore();
 tx(phase===0?'正面':phase===1?'背面':'整板',58,170,28,soft);
 tx(landed+' / '+ids.length,56,225,34,mint,'left','Consolas');
 tx(mirror?'BOTTOM  /  外侧视角':phase===0?'TOP':'TOP  /  双面叠合',1860,170,23,white,'right');
}


function fullNavigation(){
 const book=C.shots.find(s=>s.kind==='book'),layout=C.shots.find(s=>s.kind==='layout');
 if(!book||!layout)return;
 const start=kind=>C.events.find(e=>e.kind===kind).beat;
 const bar=document.createElement('footer');
 const select=document.createElement('select');
 select.setAttribute('aria-label','原理图页');
 select.style.cssText='font:inherit;color:#def;background:#112338;padding:6px';
 const input=document.createElement('input');
 input.placeholder='查位号，例如 U1';input.setAttribute('aria-label','查位号');
 input.style.cssText='font:inherit;background:#112338;color:#fff;padding:6px;min-width:120px;max-width:240px';
 const result=document.createElement('span');
 const button=(text,fn)=>{const b=document.createElement('button');b.textContent=text;b.onclick=fn;return b};
 const openSheet=i=>{select.selectedIndex=i;jump(C.grid[start('book')+(i+1)*book.per-1])};
 book.pages.forEach((p,i)=>select.add(new Option(p.title,String(i))));
 select.onchange=()=>openSheet(select.selectedIndex);
 bar.append(select,button('逐笔回放',()=>jump(C.grid[start('book')+select.selectedIndex*book.per])),
            button('正面',()=>jump(C.grid[start('layout')+7])),
            button('背面',()=>jump(C.grid[start('layout')+16])),
            button('整板',()=>jump(C.grid[start('layout')+19])),input,result);
 el('#jump').after(bar);
 function lookup(){
   result.replaceChildren();
   const ref=Object.keys(layout.refs).find(k=>k.toUpperCase()===input.value.trim().toUpperCase());
   if(!ref){result.textContent=input.value?'未匹配位号':'';return}
   const part=F[layout.refs[ref]],front=part.side==='F.Cu';
   const pages=book.pages.map((page,i)=>page.units.some(u=>u[0]===ref)?i:-1).filter(i=>i>=0);
   result.append(document.createTextNode(ref+'  ·  '+part.x.toFixed(3)+', '+part.y.toFixed(3)+' mm  '));
   for(const i of pages)result.append(button('第 '+(i+1)+' 页',()=>openSheet(i)));
   result.append(button(front?'正面定位':'背面定位',()=>{
     jump(C.grid[start('layout')+(front?7:16)]);
     const [x,y]=at([part.x,part.y]);
     const px=960+(front?1:-1)*(x-4-bw/2),py=532+y-4-bh/2;
     g.save();g.beginPath();g.arc(px,py,26,0,Math.PI*2);g.lineWidth=3;g.strokeStyle=mint;g.stroke();
     rect(px-40,py-61,80,30,ink,6);tx(ref,px,py-46,20,mint,'center','Consolas');g.restore();
   }));
 }
 input.addEventListener('input',lookup);
}
