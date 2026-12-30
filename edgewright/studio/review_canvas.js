const colors=['#f8765f','#64c5ff','#c080ff','#38e0ab','#e9a846','#ef83d5','#68d494','#5c91ff'];
const palette=(l,n)=>colors[l===n?1:l===1?0:Math.min(l,7)];
const rect=(ctx,x,y,w,h,r=.06)=>{ctx.beginPath();ctx.roundRect(x,y,w,h,r);ctx.fill()};
const disk=(ctx,x,y,r)=>{ctx.beginPath();ctx.arc(x,y,r,0,2*Math.PI);ctx.fill()};
function stroke(ctx,a,b,c,d,w,col){
  ctx.strokeStyle=col;ctx.lineWidth=w;ctx.beginPath();ctx.moveTo(a,b);ctx.lineTo(c,d);ctx.stroke();
}
function lineDist(x,y,[,,a,b,c,d]){
 const u=c-a,v=d-b,t=Math.max(0,Math.min(1,((x-a)*u+(y-b)*v)/(u*u+v*v||1)));
 return Math.hypot(x-a-u*t,y-b-v*t);
}
export class ReviewCanvas {
  constructor(el, pick){
    this.el=el;this.pick=pick;
    this.view={z:1,x:0,y:0};this.settings={step:'placement',layer:0,portion:100,labels:true};
    this.obs=new ResizeObserver(()=>this.paint());this.obs.observe(el);
    el.onwheel=e=>{e.preventDefault();this.zoom(e.deltaY<0?1.25:.8,e.offsetX,e.offsetY)};
    el.onpointerdown=e=>{el.setPointerCapture(e.pointerId);this.down=[e.offsetX,e.offsetY,this.view.x,this.view.y]};
    el.onpointermove=e=>{
      if(!this.down)return;
      this.view.x=this.down[2]+e.offsetX-this.down[0];this.view.y=this.down[3]+e.offsetY-this.down[1];this.paint()
    };
    el.onpointerup=e=>{
      if(!this.down)return;
      const moved=Math.hypot(e.offsetX-this.down[0],e.offsetY-this.down[1]);
      this.down=null;
      if(moved<4)this.select(e.offsetX,e.offsetY)
    };
    el.onpointercancel=()=>this.down=null;
    el.ondblclick=()=>this.fit();
  }
  destroy(){this.obs.disconnect();this.down=null;cancelAnimationFrame(this.frame)}
  paint(){cancelAnimationFrame(this.frame);this.frame=requestAnimationFrame(()=>this.draw())}
  set(items,settings){this.items=items;this.settings=settings;this.fit()}
  fit(){this.view={z:1,x:0,y:0};this.paint()}
  zoom(scale,x=this.el.clientWidth/2,y=this.el.clientHeight/2){
    const v=this.view, z=Math.max(.5,Math.min(60,v.z*scale)),a=z/v.z;
    const cell=this.cells?.find(r=>x>=r.left&&x<r.left+r.w);
    x-=cell?cell.left+cell.w/2:this.el.clientWidth/2;
    y-=this.el.clientHeight/2;
    v.x=x-(x-v.x)*a;v.y=y-(y-v.y)*a;v.z=z;this.paint()
  }
  locate(){
    if(!this.cells?.length)return;
    const g=this.items[0].board;
    if(!g)return;
    const f=this.settings.focus;
    let pts=[];
    for(const [ref,l,x,y,a,v,x1,y1,x2,y2] of g.components) if(ref===f)pts.push([x1,y1],[x2,y2]);
    for(const [,n,x1,y1,x2,y2] of g.tracks)if(n===f)pts.push([x1,y1],[x2,y2]);
    if(!pts.length)for(const [,n,,,x,y] of g.pads)if(n===f)pts.push([x,y]);
    if(!pts.length)return;
    const xs=pts.map(p=>p[0]),ys=pts.map(p=>p[1]);
    const box=[Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys)];
    const cell=this.cells[0];
    const fit=Math.min(cell.w/(box[2]-box[0]+4),this.el.clientHeight/(box[3]-box[1]+5));
    const z=Math.max(1,Math.min(fit/cell.base,15));
    this.view={z,x:(g.width-box[0]-box[2])*cell.base*z/2,y:(g.height-box[1]-box[3])*cell.base*z/2};
    this.paint();
  }
  select(px,py){
    const cell=this.cells?.find(r=>px>=r.left&&px<r.left+r.w);
    if(!cell?.g)return;
    const {g,scale,ax,ay}=cell,x=(px-ax)/scale,y=(py-ay)/scale;
    const {stage:step,layer,portion}=this.settings,pl=step==='placement';
    const visible=l=>!layer||!l||l===layer;
    const pad=g.pads.find(([l,,,,a,b,w,h])=>visible(l)&&Math.abs(x-a)<=w/2+.06&&Math.abs(y-b)<=h/2+.06);
    const parts=g.components.filter(([r,l,,,,,a,b,c,d])=>visible(l)&&x>=a&&x<=c&&y>=b&&y<=d)
      .sort((a,b)=>a[1]-b[1]||(a[8]-a[6])*(a[9]-a[7])-(b[8]-b[6])*(b[9]-b[7]));
    if(pl&&parts.length)return this.pick(parts[0][0]);
    if(pad)return this.pick(pl?pad[2]:pad[1]||pad[2]);
    if(!pl){
      let nearest,best=5/scale;
      for(const row of g.tracks.slice(0,Math.ceil(g.tracks.length*portion/100))){
        if(!visible(row[0]))continue;
        const d=lineDist(x,y,row)-row[6]/2;if(d<best){nearest=row[1];best=d}
      }
      if(nearest)return this.pick(nearest);
      const via=g.vias.find(([,a,b,w])=>Math.hypot(x-a,y-b)<w/2+.08);
      if(via)return this.pick(via[0]);
    }
    this.pick(parts[0]?.[0]||'')
  }
  draw(){
    const el=this.el,w=el.clientWidth,h=el.clientHeight;
    if(!w||!h||!this.items?.length)return;
    const dpr=Math.min(2,devicePixelRatio||1),ctx=el.getContext('2d');
    el.width=w*dpr;el.height=h*dpr;ctx.scale(dpr,dpr);
    ctx.fillStyle='#0b1420';ctx.fillRect(0,0,w,h);
    ctx.fillStyle='#213345';
    for(let i=13;i<w;i+=24)for(let j=13;j<h;j+=24)ctx.fillRect(i,j,1.35,1.35);
    this.cells=[];
    const n=this.items.length,cw=w/n;
    const prior=this.settings.compare==='prior'&&n===2;
    const ordered=prior?this.items.slice().reverse():this.items;
    ordered.forEach(({board:g,img,label},i)=>{
      if(prior){
        const gap=g.gapSummary?.[this.settings.focus];
        label=(i?'修改后 · ':'修改前 · ')+label+(gap?'　缺口 '+gap.uncovered_mm.toFixed(3)+' mm':'');
      }
      const left=i*cw,gw=g?g.width:img.naturalWidth,gh=g?g.height:img.naturalHeight;
      const base=Math.max(.0001,Math.min((cw-(g?48:16))/gw,(h-(g?76:22))/gh));
      const scale=base*this.view.z,ax=left+(cw-gw*scale)/2+this.view.x,ay=(h-gh*scale)/2+this.view.y;
      this.cells.push({g,w:cw,left,base,scale,ax,ay});
      ctx.save();ctx.beginPath();ctx.rect(left,0,cw,h);ctx.clip();
      if(g){
        ctx.save();ctx.translate(ax,ay);ctx.scale(scale,scale);this.drawBoard(ctx,g,scale);ctx.restore();
        const units=[.1,.2,.5,1,2,5,10,20].filter(x=>x*scale<Math.min(106,cw*.34)).at(-1)||.1;
        ctx.fillStyle='#d4e9f6';ctx.font='11px Consolas, monospace';ctx.textAlign='left';
        ctx.fillText(units+' mm',left+16,h-19);stroke(ctx,left+16,h-12,left+16+units*scale,h-12,2,'#d4e9f6');
      }else ctx.drawImage(img,ax,ay,gw*scale,gh*scale);
      if(label){ctx.fillStyle='#08131fe8';rect(ctx,left+8,6,Math.min(cw-16,prior?264:183),24,5);ctx.fillStyle=prior&&i?'#6effed':'#d5e9fb';
        ctx.font='12px "Microsoft YaHei UI"';ctx.textAlign='left';ctx.fillText(label,left+16,22,cw-35)}
      ctx.restore();
      if(i)stroke(ctx,left,0,left,h,2,'#536478')
    });
    this.el.setAttribute('aria-label','阶段产物画布，缩放 '+Math.round(this.view.z*100)+'%');
  }
  drawBoard(ctx,g,s){
    const {stage:step,layer,focus:f,portion,labels}=this.settings,pl=step==='placement',all=!layer;
    const focusPart=g.components.some(p=>p[0]===f),focusNet=f&&!focusPart;
    const visible=l=>all||l===0||l===layer;
    const halo='#ffe671',sel='#6effed';
    ctx.lineCap='round';ctx.lineJoin='round';
    const path=new Path2D();
    g.outline.forEach(([x,y],i)=>i?path.lineTo(x,y):path.moveTo(x,y));path.closePath();
    ctx.fillStyle=pl?'#153937':'#102f35';ctx.fill(path);
    ctx.strokeStyle='#8fdacc';ctx.lineWidth=1.45/s;ctx.stroke(path);
    const ratio=portion/100;
    if(!pl&&step!=='routing'){
      g.zones.forEach(([l,n,rings])=>{
        if(!visible(l))return;
        const shape=new Path2D();
        for(const r of rings){shape.moveTo(r[0],r[1]);for(let i=2;i<r.length;i+=2)shape.lineTo(r[i],r[i+1]);shape.closePath()}
        ctx.fillStyle=n==='GND'?'#40b6ad':palette(l,g.layers);
        ctx.globalAlpha=all?.18:.54;if(f===n)ctx.globalAlpha=.75;
        ctx.fill(shape,'evenodd')
      })
    }
    const shown=new Set(g.components.slice(0,pl?Math.ceil(ratio*g.components.length):g.components.length).map(p=>p[0]));
    if(pl){
      for(const [ref,l,,,,,x,y,x2,y2] of [...g.components].sort((a,b)=>b[1]-a[1])){
        if(!visible(l)||!shown.has(ref))continue;
        ctx.globalAlpha=f&&f!==ref?.29:all&&l!==1?.44:1;
        ctx.fillStyle=l===1?'#0e1d27':'#214661';rect(ctx,x,y,x2-x,y2-y);
        ctx.strokeStyle=ref===f?halo:g.dnp.includes(ref)?'#fa8769':l===1?'#92f3c5':'#77c6ff';
        ctx.lineWidth=(ref===f?2.5:1)/s;ctx.strokeRect(x,y,x2-x,y2-y)
      }
    }
    if(!pl){
      const tracks=g.tracks.slice(0,Math.ceil(g.tracks.length*ratio));
      for(const strong of [false,true]){
        if(strong&&!focusNet)break;
        for(const [l,n,a,b,c,d,t]of tracks){
          if(!visible(l)||Boolean(focusNet&&n===f)!==strong)continue;
          ctx.globalAlpha=strong?1:f?.14:all&&l!==1?.72:.95;
          stroke(ctx,a,b,c,d,Math.max(.95/s,t)+(strong?2/s:0),strong?sel:palette(l,g.layers))
        }
      }
      for(const [n,x,y,w,h] of g.vias.slice(0,Math.ceil(g.vias.length*ratio))){
        ctx.globalAlpha=f&&n!==f?.13:.92;
        ctx.fillStyle=n===f?sel:'#8cd2df';disk(ctx,x,y,w/2);ctx.fillStyle='#0d192a';disk(ctx,x,y,h/2)
      }
    }
    for(const [l,n,ref,,x,y,w,h,shape,hw,hh]of g.pads){
      if(!visible(l)||!shown.has(ref))continue;
      const strong=f&&(ref===f||n===f);
      ctx.globalAlpha=strong?1:f?.19:all&&l===g.layers?.60:.98;
      ctx.fillStyle=strong?halo:l===g.layers?'#a1c5ed':'#edc477';
      rect(ctx,x-w/2,y-h/2,w,h,shape==='rect'?.018:Math.min(w,h)/2);
      if(hw&&hh){ctx.fillStyle='#09141d';rect(ctx,x-hw/2,y-hh/2,hw,hh,Math.min(hw,hh)/2)}
    }
    ctx.globalAlpha=1;
    for(const [x,y,w,h]of g.holes){ctx.fillStyle='#09141d';rect(ctx,x-w/2,y-h/2,w,h,Math.min(w,h)/2)}
    if(focusNet&&!pl&&ratio===1){
      for(const [n,l,rl,x,y,u,v]of g.gapSegments||[])if(n===f&&(visible(l)||rl===layer)){
        stroke(ctx,x,y,u,v,.22+3/s,'#ff943c')
      }
    }
    ctx.textAlign='center';ctx.textBaseline='middle';
    for(const [ref,l,x,y,,,x1,y1,x2,y2]of g.components){
      if(!visible(l)||!shown.has(ref))continue;
      const focused=ref===f;
      if(focused){ctx.strokeStyle=halo;ctx.lineWidth=2.5/s;ctx.strokeRect(x1-.12,y1-.12,x2-x1+.24,y2-y1+.24)}
      if(!focused&&(!labels||all&&l!==1||f||((x2-x1)*s<22&&!/^U|^J/.test(ref))))continue;
      ctx.font='600 '+(focused?14:Math.max(9,Math.min(13,(x2-x1)*s/4)))/s+'px Consolas,monospace';
      ctx.strokeStyle='#0d1729';ctx.lineWidth=3/s;ctx.strokeText(ref,x,y);
      ctx.fillStyle=focused?halo:'#eaf5fa';ctx.fillText(ref,x,y);
    }
  }
}
