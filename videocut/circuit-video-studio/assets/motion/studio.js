'use strict';
// Loaded before stage.js. Canvas, transforms and the beat clock belong to the same stage.
function drawInsert(event, fraction) {
 const shot = C.shots[event.insert], p = cl((event.offset + fraction) / shot.beats);
 const frames = extraImages[event.insert];
 g.save();
 g.beginPath(); g.rect(0,86,1920,892); g.clip();
 if (shot.kind === 'capture' || shot.kind === 'orbit') {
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
