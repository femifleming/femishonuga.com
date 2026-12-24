#!/usr/bin/env python3
"""Run inside your site folder:  python3 webmap.py
Scans every .html page, writes webmap.html, serves it and opens your browser.
Options: --no-serve (just write the file), --skip folder1,folder2"""
import argparse, functools, http.server, json, math, os, posixpath, re, webbrowser
from collections import Counter
from html.parser import HTMLParser
from urllib.parse import urlsplit, unquote


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title, self.heads, self.text, self.links, self.imgs = "", [], [], [], []
        self.tag, self.skip, self.a = None, 0, None

    def handle_starttag(self, t, attrs):
        a = dict(attrs)
        if t in ("script", "style"): self.skip += 1
        if t in ("title", "h1", "h2", "h3"):
            self.tag = t
            if t != "title": self.heads.append("")
        if t == "a" and a.get("href"):
            self.a = [a["href"], ""]; self.links.append(self.a)
        if t == "iframe" and a.get("src"): self.links.append([a["src"], "embeds"])
        if t == "img" and a.get("src"): self.imgs.append(a["src"])

    def handle_endtag(self, t):
        if t in ("script", "style"): self.skip -= 1
        if t == self.tag: self.tag = None
        if t == "a": self.a = None

    def handle_data(self, d):
        if self.skip: return
        if self.tag == "title": self.title += d; return
        if self.tag and self.heads: self.heads[-1] += d
        if self.a: self.a[1] += d
        if d.strip(): self.text.append(d.strip())


def resolve(src, href, domain):
    u = urlsplit(href.strip())
    if u.scheme not in ("", "http", "https"): return None, None
    if u.netloc and u.netloc.removeprefix("www.") != domain: return "ext", href
    if not u.path and not u.netloc: return None, None
    p = unquote(u.path)
    if u.netloc or p.startswith("/"): p = p.lstrip("/")
    else: p = posixpath.join(posixpath.dirname(src), p)
    p = posixpath.normpath(p or ".")
    if os.path.isdir(p): p = posixpath.normpath(posixpath.join(p, "index.html"))
    return "int", p


def scan(skip):
    domain = open("CNAME").read().strip().removeprefix("www.") if os.path.exists("CNAME") else ""
    files = []
    for root, dirs, names in os.walk("."):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in skip and d != "node_modules"]
        files += [posixpath.normpath(posixpath.join(root.replace(os.sep, "/"), n))
                  for n in names if n.endswith((".html", ".htm")) and n != "webmap.html"]
    files.sort()
    index = {f: i for i, f in enumerate(files)}
    nodes, edges = [], {}
    for i, f in enumerate(files):
        p = Page()
        with open(f, encoding="utf-8", errors="replace") as fh: p.feed(fh.read())
        ext, broken = [], []
        for href, label in p.links:
            kind, t = resolve(f, href, domain)
            label = " ".join(label.split())[:40]
            if kind == "ext": ext.append(t)
            elif kind == "int" and t in index:
                if index[t] != i: edges.setdefault((i, index[t]), label)
            elif kind == "int" and t.endswith((".html", ".htm")): broken.append(t)
        img = next((t for k, t in (resolve(f, s, domain) for s in p.imgs) if k == "int" and os.path.isfile(t)), "")
        text = re.sub(r"\s+", " ", " ".join(p.text))
        nodes.append(dict(path=f, title=" ".join(p.title.split()) or posixpath.basename(f),
            group=f.split("/")[0] if "/" in f else "root", text=text[:700], words=len(text.split()),
            heads=[h.strip() for h in p.heads if h.strip()][:8], imgs=len(p.imgs), img=img,
            ext=sorted(set(ext))[:12], broken=sorted(set(broken)),
            size=os.path.getsize(f)))
    bags = [Counter(re.findall(r"[a-z]{4,}", n["text"].lower())) for n in nodes]
    norm = [math.sqrt(sum(v * v for v in b.values())) or 1 for b in bags]
    for i, n in enumerate(nodes):
        sim = sorted(((sum(v * bags[j][w] for w, v in bags[i].items()) / norm[i] / norm[j], j)
                      for j in range(len(nodes)) if j != i), reverse=True)[:4]
        n["peers"] = [[j, round(c, 2)] for c, j in sim if c > .1]
    return domain or os.path.basename(os.getcwd()), nodes, [[a, b, l] for (a, b), l in edges.items()]


TEMPLATE = r"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Web map</title>
<style>
*{box-sizing:border-box;margin:0}
body{background:#121212;color:#fff;font:13px 'Times New Roman',Times,serif;overflow:hidden;height:100vh}
canvas,#nodes{position:fixed;inset:0;touch-action:none}
header,footer{position:fixed;left:0;right:0;z-index:5;display:flex;gap:10px;align-items:center;padding:8px 12px;background:#121212ee;font-family:'Times New Roman',Times,serif;overflow-x:auto;white-space:nowrap}
header{top:0;border-bottom:1px solid #2c2c2c}footer{bottom:0;border-top:1px solid #2c2c2c}
input,button{font:inherit;color:inherit;background:#1c1c1c;border:1px solid #444;padding:4px 9px}
button{cursor:pointer}button.off{opacity:.3}:focus-visible{outline:2px solid #fff}
#level{margin-left:auto}
.n{position:absolute;left:0;top:0;cursor:pointer;border:1px solid var(--c);background:#181818f2;box-shadow:0 0 18px -8px var(--c)}
.n b{display:block;font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.dot{width:10px;height:10px;border-radius:50%;background:var(--c)}
.chip{width:150px;height:28px;padding:5px 8px;font-size:12px}
.card{width:270px;height:196px;padding:10px;overflow:hidden}
.card p{color:#bbb;height:54px;overflow:hidden;margin:6px 0}
small{font:11px 'Times New Roman',Times,serif;color:var(--c)}
.bar{height:3px;background:#303030;margin:3px 0 7px}.bar i{display:block;height:100%;background:var(--c)}
.sel{border-width:2px;box-shadow:0 0 32px -4px var(--c);z-index:2}.dim{opacity:.2}
#full{position:fixed;inset:48px 3vw 52px;z-index:4;background:#161616fa;border:1px solid var(--c);display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:20px;padding:20px}
#full[hidden]{display:none}#full>div{overflow:auto}h1{font-size:26px;margin:8px 0}h2{font-size:14px;margin:18px 0 6px;color:var(--c)}
#full a{color:inherit;text-decoration-style:dotted}#full .row{display:block;width:100%;text-align:left;margin-bottom:4px;border-left:3px solid var(--k)}
iframe{width:100%;height:100%;border:0;background:#fff}
@media(max-width:700px){#full{grid-template-columns:1fr;inset:48px 8px 52px}iframe{height:320px}}
.n{transform:translate(-50%,-50%);transition:width .25s,height .25s,opacity .25s,box-shadow .25s;animation:pop .28s ease-out}
.n:hover{box-shadow:0 0 34px -4px var(--c)}
.card{height:250px}.card .r{display:flex;gap:8px;align-items:center;font-size:11px;margin-top:5px}.r span{width:64px}.r .bar{flex:1;margin:0}
#full:not([hidden]){animation:pop .32s ease-out}
@keyframes pop{from{opacity:0;scale:.9}}
svg text{fill:#bbb;font:9px 'Times New Roman',Times,serif}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
</style>
<canvas></canvas><div id="nodes"></div>
<header><strong id="site"></strong><input id="q" placeholder="Search pages ( / )" aria-label="Search pages"><span id="modes"><button data-m="stellar">Stellar (1)</button> <button data-m="orbit">Orbit (2)</button> <button data-m="matrix">Matrix (3)</button></span><button id="flight">Flight (F)</button><button id="sfx">Sound on</button><span id="legend"></span><span id="level"></span></header>
<div id="full" hidden></div>
<footer><button id="fit">Fit all (0)</button><span id="status">Scroll or pinch to zoom, drag to pan, click to pin, double-click to open.</span></footer>
<script>
const D=__DATA__,N=D.nodes,E=D.edges,$=s=>document.querySelector(s);
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const url=p=>p.split('/').map(encodeURIComponent).join('/');
const groups=[...new Set(N.map(n=>n.group))],PAL=['#ffffff','#c4c4c4','#969696','#e2e2e2','#adadad','#808080','#d2d2d2','#bbbbbb'];
const color=g=>PAL[groups.indexOf(g)%PAL.length];
const off=new Set;let k=1,cx=0,cy=0,sel=null,hov=null,open=null,q='',goal=null;
N.forEach((n,i)=>{const g=groups.indexOf(n.group)/groups.length*6.283,r=40*Math.sqrt(i);
 n.x=Math.cos(g)*600+Math.cos(i*2.4)*r;n.y=Math.sin(g)*600+Math.sin(i*2.4)*r;n.in=[];n.out=[]});
E.forEach(([a,b,l])=>{N[a].out.push([b,l]);N[b].in.push([a,l])});
const maxDeg=Math.max(1,...N.map(n=>n.deg=n.in.length+n.out.length));
for(let t=0;t<350;t++){const heat=60*(1-t/350)+2;N.forEach(n=>{n.dx=-n.x*.02;n.dy=-n.y*.02});
 for(let i=0;i<N.length;i++)for(let j=i+1;j<N.length;j++){const a=N[i],b=N[j],x=a.x-b.x,y=a.y-b.y,d=x*x+y*y+1,f=38000/d;
  a.dx+=x*f/Math.sqrt(d);a.dy+=y*f/Math.sqrt(d);b.dx-=x*f/Math.sqrt(d);b.dy-=y*f/Math.sqrt(d)}
 E.forEach(([i,j])=>{const a=N[i],b=N[j],x=b.x-a.x,y=b.y-a.y,d=Math.hypot(x,y)+1,f=(d-260)*.04/Math.sqrt(1+Math.min(a.deg,b.deg));
  a.dx+=x/d*f;a.dy+=y/d*f;b.dx-=x/d*f;b.dy-=y/d*f});
 N.forEach(n=>{const d=Math.hypot(n.dx,n.dy)||1,m=Math.min(d,heat);n.x+=n.dx/d*m;n.y+=n.dy/d*m})}
const box=$('#nodes'),cv=$('canvas'),g=cv.getContext('2d');
N.forEach(n=>{n.el=document.createElement('div');n.el.tabIndex=0;n.el.style.setProperty('--c',color(n.group));n.el.style.borderStyle=['solid','dashed','dotted'][groups.indexOf(n.group)%3];box.append(n.el);
 n.el.onpointerenter=()=>hov=n;n.el.onpointerleave=()=>hov=null;
 n.el.onkeydown=e=>{if(e.key=='Enter')show(n)}});
const sx=n=>(n.x-cx)*k+innerWidth/2,sy=n=>(n.y-cy)*k+innerHeight/2;
const match=n=>!q||(n.title+n.path+n.text).toLowerCase().includes(q);
function html(n,m){if(m=='dot')return'';if(m=='chip')return`<b>${esc(n.title)}</b>`;
 return`<small>${esc(n.path)}</small><b>${esc(n.title)}</b><p>${esc(n.text.slice(0,150))||'No text on this page.'}</p><small>${n.in.length} links in, ${n.out.length} out</small><div class="bar"><i style="width:${n.deg/maxDeg*100}%"></i></div>${metrics(n).slice(2).map(([l,v,m])=>`<div class="r"><span>${l}</span><div class="bar"><i style="width:${v/m*100}%"></i></div>${v}</div>`).join('')}`}
const top=f=>Math.max(1,...N.map(f));
const MX=[top(n=>n.in.length),top(n=>n.out.length),top(n=>n.words),top(n=>n.imgs),top(n=>n.ext.length)];
const metrics=n=>[['Links in',n.in.length],['Links out',n.out.length],['Words',n.words],['Images',n.imgs],['External',n.ext.length]].map((a,i)=>[...a,MX[i]]);
function radar(n){const m=metrics(n),P=(i,r)=>[130+Math.cos(i*1.2566-1.5708)*r,90+Math.sin(i*1.2566-1.5708)*r],poly=f=>m.map((a,i)=>P(i,f(a)).join()).join(' ');
 return`<svg viewBox="0 0 260 180" width="100%" style="max-width:340px" role="img" aria-label="Page profile">${[20,40,60].map(r=>`<polygon points="${poly(()=>r)}" fill="none" stroke="#444"/>`).join('')}<polygon points="${poly(([,v,x])=>6+54*Math.sqrt(v/x))}" fill="var(--c)" fill-opacity=".25" stroke="var(--c)"/>${m.map(([l,v],i)=>{const[x,y]=P(i,75);return`<text x="${x}" y="${y}" text-anchor="middle">${l} ${v}</text>`}).join('')}</svg>`}
// layouts
N.forEach(n=>{n.home=[n.x,n.y];n.tx=n.x;n.ty=n.y});
let mode='stellar';
function layout(m){mode=m;const v=N.filter(n=>!off.has(n.group));
 if(m=='stellar')N.forEach(n=>[n.tx,n.ty]=n.home);
 if(m=='matrix'){let row=0;groups.forEach(name=>{const a=v.filter(n=>n.group==name);a.forEach((n,i)=>{n.tx=(i%12)*300;n.ty=row+Math.floor(i/12)*280});if(a.length)row+=Math.ceil(a.length/12)*280+160})}
 if(m=='orbit'&&v.length){const c=sel&&v.includes(sel)?sel:v.reduce((a,b)=>b.deg>a.deg?b:a),depth=new Map([[c,0]]),Q=[c];
  for(const n of Q)for(const[i]of n.out.concat(n.in))if(!depth.has(N[i])&&v.includes(N[i])){depth.set(N[i],depth.get(n)+1);Q.push(N[i])}
  const rings=[];v.forEach(n=>(rings[depth.get(n)??4]??=[]).push(n));let R=0;
  rings.forEach((a,d)=>{if(!a)return;if(d)R=Math.max(R+450,a.length*190/6.283);a.sort((p,q)=>groups.indexOf(p.group)-groups.indexOf(q.group)).forEach((n,i)=>{const t=i/a.length*6.283+d;n.tx=Math.cos(t)*R;n.ty=Math.sin(t)*R})})}
 document.querySelectorAll('#modes button').forEach(b=>b.style.background=b.dataset.m==m?'#555':'')}
// ratchet sound: one tooth per 5% of zoom
let ac,noise,sound=true,tooth=null,lastTick=0;
function unlock(){ac??=new AudioContext;if(ac.state=='suspended')ac.resume()}
['pointerdown','keydown'].forEach(t=>addEventListener(t,unlock,true));
function ratchet(t){const s=Math.floor(Math.log(k)/.05);if(tooth!==null&&s!=tooth&&sound&&ac?.state=='running'&&t-lastTick>22){lastTick=t;
 if(!noise){noise=ac.createBuffer(1,ac.sampleRate*.022,ac.sampleRate);const d=noise.getChannelData(0);d.forEach((_,i)=>d[i]=(Math.random()*2-1)*Math.exp(-i/(d.length*.12)))}
 const now=ac.currentTime,src=ac.createBufferSource(),bp=ac.createBiquadFilter(),vol=ac.createGain(),o=ac.createOscillator(),ov=ac.createGain();
 src.buffer=noise;src.playbackRate.value=.9+Math.random()*.2;bp.type='bandpass';bp.Q.value=4;bp.frequency.value=1500+500*Math.log(k+1)+(s&1)*350;vol.gain.value=.5;src.connect(bp).connect(vol).connect(ac.destination);src.start();
 o.type='triangle';o.frequency.setValueAtTime(190+(s&1)*40,now);ov.gain.setValueAtTime(.12,now);ov.gain.exponentialRampToValueAtTime(.001,now+.025);o.connect(ov).connect(ac.destination);o.start();o.stop(now+.03)}
 tooth=s}
// flight: tour along real links
let flying=null;const seen=[];
function hop(){const next=(sel?sel.out.concat(sel.in).map(e=>N[e[0]]):N).filter(n=>!off.has(n.group)&&!seen.includes(n));
 const n=next[Math.random()*next.length|0]||N[Math.random()*N.length|0];if(off.has(n.group))return;sel=n;seen.push(n);if(seen.length>15)seen.shift();tz=null;goal={k:1.3,x:n.tx,y:n.ty};$('#status').textContent='Flying: '+n.path}
function flight(on){clearInterval(flying);flying=null;if(on){close();hop();flying=setInterval(hop,2600)}$('#flight').style.background=on?'#555':''}
let tz=null,ax=0,ay=0,vx=0,vy=0,prev=0;
const SIZE={dot:[10,10],chip:[150,28],card:[270,250]};
function frame(t){
 const dt=Math.min(50,t-prev||16),ease=1-Math.exp(-dt/110);prev=t;
 N.forEach(n=>{n.x+=(n.tx-n.x)*ease*.6;n.y+=(n.ty-n.y)*ease*.6});
 if(tz){const nk=k+(tz-k)*ease,a=ax-innerWidth/2,b=ay-innerHeight/2;cx+=a/k-a/nk;cy+=b/k-b/nk;k=nk;if(Math.abs(tz-k)<.001)tz=null}
 if(!pts.size){cx-=vx/k;cy-=vy/k;const f=Math.exp(-dt/220);vx*=f;vy*=f}
 ratchet(t);
 if(goal){k+=(goal.k-k)*ease;cx+=(goal.x-cx)*ease;cy+=(goal.y-cy)*ease;if(Math.abs(goal.k-k)<.01&&Math.hypot(goal.x-cx,goal.y-cy)<1)goal=null}
 const d=devicePixelRatio,W=innerWidth,H=innerHeight;if(cv.width!=W*d||cv.height!=H*d){cv.width=W*d;cv.height=H*d;cv.style.width=W+'px';cv.style.height=H+'px'}
 g.setTransform(d,0,0,d,0,0);g.clearRect(0,0,W,H);
 g.fillStyle='#ffffff18';const s=60*k<20?120:60*k;for(let x=(W/2-cx*k)%s;x<W;x+=s)for(let y=(H/2-cy*k)%s;y<H;y+=s)g.fillRect(x,y,1.5,1.5);
 const f=hov||sel,near=new Set(f?[f,...f.in.concat(f.out).map(e=>N[e[0]])]:[]);
 E.forEach(([i,j,l],m)=>{const a=N[i],b=N[j];if(off.has(a.group)||off.has(b.group))return;const hot=a==f||b==f;
  const x=sx(a),y=sy(a),X=sx(b),Y=sy(b);g.beginPath();g.moveTo(x,y);g.lineTo(X,Y);
  g.strokeStyle=color(a.group)+(hot?'ff':f?'10':'38');g.lineWidth=hot?1.8:1;g.stroke();
  if(hot){const p=matchMedia('(prefers-reduced-motion:reduce)').matches?.5:(t/1800+m*.13)%1;
   g.fillStyle='#fff';g.beginPath();g.arc(x+(X-x)*p,y+(Y-y)*p,2.5,0,7);g.fill();
   if(l&&k>.35){g.font='11px Times New Roman,serif';const w=g.measureText(l).width+10,mx=(x+X)/2,my=(y+Y)/2;
    g.fillStyle='#121212';g.fillRect(mx-w/2,my-9,w,18);g.strokeRect(mx-w/2,my-9,w,18);g.fillStyle=color(a.group);g.fillText(l,mx-w/2+5,my+4)}}});
 const want=k<.35?'dot':k<1.1?'chip':'card',placed=[];
 const rank=n=>(n==f?1e6:0)+(near.has(n)?1e4:0)+(k<1.1?n.deg*50:0)-Math.hypot(sx(n)-W/2,sy(n)-H/2)/10;
 [...N].sort((a,b)=>rank(b)-rank(a)).forEach(n=>{const x=sx(n),y=sy(n);
  if(off.has(n.group)||x<-200||x>W+200||y<-200||y>H+200){n.el.style.display='none';return}
  let m,r;for(m of [...new Set([n==f&&k>.35?'card':want,'chip','dot'])]){if(want=='dot'&&n!=f)m='dot';else if(want=='chip'&&m=='card'&&n!=f)continue;
   const[w,h]=SIZE[m];r=[x-w/2,y-h/2,w,h];if(m=='dot'||n==f||!placed.some(p=>r[0]<p[0]+p[2]+4&&r[0]+w+4>p[0]&&r[1]<p[1]+p[3]+4&&r[1]+h+4>p[1]))break}
  if(m!='dot')placed.push(r);
  if(n.mode!=m){n.mode=m;n.el.innerHTML=html(n,m)}
  n.el.title=n.title;n.el.className=`n ${m}${n==sel?' sel':''}${!match(n)||(f&&!near.has(n))?' dim':''}`;
  n.el.style.display='';n.el.style.zIndex=n==f?3:m=='dot'?0:1;n.el.style.translate=`${x}px ${y}px`});
 $('#level').textContent=(open?'Full':want=='dot'?'Overview':want=='chip'?'Titles':'Cards')+' '+Math.round(k*100)+'%';
 requestAnimationFrame(frame)}
function show(n){open=sel=n;tz=null;goal={k:2.6,x:n.tx,y:n.ty};const el=$('#full');el.hidden=false;el.style.setProperty('--c',color(n.group));
 const list=(t,a)=>a.length?`<h2>${t} (${a.length})</h2>`+a.map(([i,l])=>`<button class="row" data-i="${i}" style="--k:${color(N[i].group)}">${esc(N[i].title)} <small>${esc(l||N[i].path)}</small></button>`).join(''):'';
 el.innerHTML=`<div><button id="back">Back to map (Esc)</button><h1>${esc(n.title)}</h1><small>${esc(n.path)}, ${n.words} words, ${(n.size/1024).toFixed(1)} KB</small>
 <p style="margin:12px 0"><a href="${url(n.path)}" target="_blank">Open this page</a></p><p>${esc(n.text)}</p>
 ${radar(n)}${list('Related by wording',n.peers.map(([i,c])=>[i,Math.round(c*100)+'% similar']))}
 ${n.heads.length?'<h2>Headings</h2>'+n.heads.map(h=>`<div>${esc(h)}</div>`).join(''):''}${list('Links to',n.out)}${list('Linked from',n.in)}
 ${n.ext.length?'<h2>External links</h2>'+n.ext.map(u=>`<div><a href="${esc(u)}" target="_blank" rel="noopener">${esc(u)}</a></div>`).join(''):''}
 ${n.broken.length?'<h2>Broken links</h2>'+n.broken.map(esc).join('<br>'):''}</div><iframe sandbox="allow-same-origin" title="Page preview" src="${url(n.path)}"></iframe>`;
 $('#back').onclick=close;el.querySelectorAll('.row').forEach(b=>b.onclick=()=>show(N[b.dataset.i]))}
function close(){if(!open)return;open=null;$('#full').hidden=true;goal={k:1.3,x:sel.tx,y:sel.ty}}
function zoom(f,x,y){goal=null;vx=vy=0;ax=x;ay=y;tz=Math.min(3,Math.max(.05,(tz||k)*f));
 if(f>1&&tz>2.4){const n=N.filter(n=>!off.has(n.group)).sort((p,q)=>Math.hypot(sx(p)-x,sy(p)-y)-Math.hypot(sx(q)-x,sy(q)-y))[0];if(n&&Math.hypot(sx(n)-x,sy(n)-y)<220)show(n)}}
function fit(){close();sel=null;const v=N.filter(n=>!off.has(n.group));if(!v.length)return;tz=null;const X=v.map(n=>n.tx),Y=v.map(n=>n.ty),a=Math.min(...X),b=Math.max(...X),c=Math.min(...Y),d=Math.max(...Y);
 goal={x:(a+b)/2,y:(c+d)/2,k:Math.min(1.3,(innerWidth-80)/(b-a+100),(innerHeight-140)/(d-c+100))}}
[box,cv].forEach(el=>el.addEventListener('wheel',e=>{e.preventDefault();zoom(Math.exp(-e.deltaY*(e.ctrlKey?.01:.0015)),e.clientX,e.clientY)},{passive:false}));
const pts=new Map;let moved=0,down=null,last=[0,null];
addEventListener('pointerdown',e=>{if(e.target.closest('header,footer,#full'))return;pts.set(e.pointerId,e);moved=0;vx=vy=0;flight(false);down=N.find(n=>n.el.contains(e.target));goal=null});
addEventListener('pointermove',e=>{const p=pts.get(e.pointerId);if(!p)return;const dx=e.clientX-p.clientX,dy=e.clientY-p.clientY;moved+=Math.abs(dx)+Math.abs(dy);
 if(pts.size==2){const o=[...pts.values()].find(v=>v!=p),was=Math.hypot(p.clientX-o.clientX,p.clientY-o.clientY),is=Math.hypot(e.clientX-o.clientX,e.clientY-o.clientY);zoom(is/(was||1),(e.clientX+o.clientX)/2,(e.clientY+o.clientY)/2)}else{cx-=dx/k;cy-=dy/k;vx=dx;vy=dy}
 pts.set(e.pointerId,e)});
addEventListener('pointerup',e=>{if(!pts.delete(e.pointerId)||moved>6)return;sel=down||null;if(mode=='orbit'&&down){layout('orbit');goal={k:Math.max(k,.6),x:down.tx,y:down.ty}}
 if(down){if(last[1]==down&&e.timeStamp-last[0]<400)show(down);last=[e.timeStamp,down]}
 $('#status').textContent=sel?`Pinned: ${sel.path}, ${sel.deg} connections`:'Scroll or pinch to zoom, drag to pan, click to pin, double-click to open.'});
addEventListener('pointercancel',e=>pts.delete(e.pointerId));
addEventListener('keydown',e=>{if(e.key=='Escape'){close();$('#q').blur()}if(e.target.id=='q'||e.metaKey||e.ctrlKey)return;
 if('123'.includes(e.key)){close();layout(['stellar','orbit','matrix'][e.key-1]);fit()}if(e.key=='f')flight(!flying);
 if(e.key=='/'){e.preventDefault();$('#q').focus()}if(e.key=='0')fit();if(e.key=='+'||e.key=='=')zoom(1.3,innerWidth/2,innerHeight/2);if(e.key=='-')zoom(.77,innerWidth/2,innerHeight/2)});
$('#q').oninput=e=>q=e.target.value.toLowerCase();
$('#q').onkeydown=e=>{if(e.key!='Enter'||!q)return;const n=N.find(n=>(n.title+n.path).toLowerCase().includes(q))||N.find(match);if(n){off.delete(n.group);sel=n;tz=null;goal={k:1.5,x:n.tx,y:n.ty}}};
groups.forEach(name=>{const b=document.createElement('button');b.textContent=name;b.style.borderColor=color(name);b.style.borderStyle=['solid','dashed','dotted'][groups.indexOf(name)%3];b.onclick=()=>{off.has(name)?off.delete(name):off.add(name);b.classList.toggle('off');layout(mode)};$('#legend').append(b,' ')});
document.querySelectorAll('#modes button').forEach(b=>b.onclick=()=>{close();layout(b.dataset.m);fit()});
$('#flight').onclick=()=>flight(!flying);$('#sfx').onclick=e=>{sound=!sound;e.target.textContent=sound?'Sound on':'Sound off'};
$('#full').addEventListener('wheel',e=>{if(e.ctrlKey){e.preventDefault();if(e.deltaY>0)close()}},{passive:false});
addEventListener('wheel',()=>flight(false),{passive:true});
layout('stellar');
$('#site').textContent=D.site;$('#fit').onclick=fit;fit();if(goal){({k,x:cx,y:cy}=goal);goal=null}requestAnimationFrame(frame);
</script></html>"""


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--no-serve", action="store_true")
    ap.add_argument("--skip", default="")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    site, nodes, edges = scan(set(args.skip.split(",")))
    if not nodes: raise SystemExit("No .html files here. cd into your site folder first.")
    data = json.dumps(dict(site=site, nodes=nodes, edges=edges)).replace("<", "\\u003c")
    with open("webmap.html", "w", encoding="utf-8") as fh: fh.write(TEMPLATE.replace("__DATA__", data))
    print(f"Wrote webmap.html: {len(nodes)} pages, {len(edges)} links")
    if args.no_serve: return
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=os.getcwd())
    with http.server.ThreadingHTTPServer(("127.0.0.1", args.port), handler) as srv:
        link = f"http://127.0.0.1:{args.port}/webmap.html"
        print(f"Open {link}  (Ctrl+C to stop)")
        webbrowser.open(link)
        try: srv.serve_forever()
        except KeyboardInterrupt: pass


if __name__ == "__main__":
    main()
