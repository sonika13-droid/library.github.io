(() => {
  let doc, win;
  try { doc = window.parent.document; win = doc.defaultView; }
  catch { doc = document; win = window; }
  const root = doc.documentElement;
  const one = q => doc.querySelector(q);
  const many = q => [...doc.querySelectorAll(q)];
  const site = !!one('.site');
  const scroller = one('[data-testid="stMain"]') || doc.scrollingElement;
  if (win.readingRoom?.scroller === scroller) {win.readingRoom.refresh(); return;}
  const reduced = () => win.matchMedia('(prefers-reduced-motion: reduce)').matches || !!one('[data-motion="Reduced"]');
  const make = (name,id) => {
    let el = doc.getElementById(id);
    if (!el) {el=doc.createElement(name);el.id=id;doc.body.append(el);}
    return el;
  };
  root.classList.add('room-js');
  const bar = make('div','room-progress'), top = make('button','room-top');
  top.setAttribute('aria-label','Back to top'); top.textContent='↑';
  top.onclick=()=>scroller.scrollTo({top:0,behavior:reduced()?'instant':'smooth'});
  for (const host of ['https://fonts.googleapis.com','https://fonts.gstatic.com']) {
    if (!one('link[href="'+host+'"]')) {
      const link = doc.createElement('link');link.rel='preconnect';link.href=host;link.crossOrigin='anonymous';doc.head.append(link);
    }
  }
  for (const font of ['Fraunces','DM Sans','JetBrains Mono']) doc.fonts.load('16px "'+font+'"').catch(()=>{});
  let ticking=false, queued=false, lastTab, previousIds=[];
  const scroll = () => {
    if(ticking)return;
    ticking=true;
    win.requestAnimationFrame(()=>{
      ticking=false;
      const y=scroller.scrollTop;
      root.classList.toggle('scrolled',y>180);
      bar.style.transform='scaleX('+Math.min(1,y/Math.max(1,scroller.scrollHeight-scroller.clientHeight))+')';
      const art=one('.illustration');
      if(art)art.style.transform=reduced()?'none':'translateY('+Math.min(35,y*.11)+'px)';
      const sun=one('.illustration circle');
      if(sun)sun.style.transform=reduced()?'none':'translateY('+Math.min(24,y*.06)+'px)';
    });
  };
  const reveal = el => {
    if(reduced())return;
    const index = el.parentElement ? [...el.parentElement.children].indexOf(el) : 0;
    const chart=el.matches('[data-testid=stVegaLiteChart]');
    el.animate([{opacity:.08,transform:chart?'scaleY(.3)':'translateY(12px) scale(.985)'},{opacity:1,transform:'none'}],
      {duration:chart?780:460,delay:Math.min(index,5)*55,easing:'cubic-bezier(.2,.8,.2,1)',fill:'backwards'});
    if(chart){
      const title=el.closest('[data-testid="stVerticalBlock"]')?.querySelector('h3')?.textContent||'';
      const layer=el.querySelector('canvas, svg');
      if(layer && /Loan status/.test(title)){
        layer.animate([{transform:'rotate(-100deg) scale(.4)',opacity:0},{transform:'none',opacity:1}],{duration:810,easing:'ease-out'});
      }else if(layer && /Borrowing over/.test(title)){
        layer.animate([{transform:'scaleX(.02)',transformOrigin:'left'},{transform:'scaleX(1)',transformOrigin:'left'}],{duration:690,easing:'ease-out'});
      }else if(layer){
        layer.animate([{transform:'scaleX(.1)',transformOrigin:'left'},{transform:'scaleX(1)',transformOrigin:'left'}],{duration:600,easing:'ease-out'});
      }
    }
    const count = el.matches('[data-value]') ? el : el.querySelector('[data-value]');
    if(count){
      const final=count.textContent, n=Number(count.dataset.value), start=win.performance.now();
      const update=t=>{
        if (!count.isConnected)return;
        const p=Math.min(1,Math.max(0,(t-start)/780));
        const value=n*(1-(1-p)**3);
        count.textContent = p===1 || reduced()? final : final.includes('₹')?'₹'+value.toFixed(2):String(Math.round(value));
        if(p<1&&!reduced())win.requestAnimationFrame(update);
      };
      win.requestAnimationFrame(update);
    }
  };
  const observer = new win.IntersectionObserver(entries=>{
    for (const e of entries) if(e.isIntersecting){observer.unobserve(e.target);reveal(e.target);}
  },{threshold:.06});
  const seen = new WeakSet();
  const refresh = ()=>{
    if(queued)return;
    queued=true;
    win.requestAnimationFrame(()=>{
      queued=false;
      many('.reveal,.feature,.spot,.cover,.site section,[data-testid=stVegaLiteChart],[class*=st-key-loanrow_]').forEach(el=>{
        if(!seen.has(el)){seen.add(el);observer.observe(el);}
      });
      const tab=one('[role=tab][aria-selected=true]');
      if(tab && lastTab !== tab){
        if(lastTab && !reduced())tab.animate([{transform:'translateX('+ (lastTab.offsetLeft-tab.offsetLeft)+'px)'},{transform:'none'}],{duration:260,easing:'ease-out'});
        lastTab=tab;
      }
      const rows=many('[class*=st-key-loanrow_]');
      if(rows.length){
        const ids=rows.map(r=>r.className.match(/loanrow_(\d+)/)?.[1]);
        if(previousIds.length)rows.forEach((r,i)=>{if(!previousIds.includes(ids[i]))r.classList.add('fresh');});
        previousIds=ids;
      }
      many('[role=dialog] button').forEach(b=>{if(/Confirm deletion|Confirm removal/.test(b.textContent))b.classList.add('destructive');});
      scroll();
    });
  };
  win.readingRoom={refresh,scroller};
  new win.MutationObserver(records=>{
    if(records.some(r=>r.type==='attributes'||[...r.addedNodes].some(n=>n.nodeType===1)))refresh();
  }).observe(doc.body,{subtree:true,childList:true,attributes:true,attributeFilter:['aria-selected','data-motion']});
  (site?win:scroller).addEventListener('scroll',scroll,{passive:true});
  win.addEventListener('resize',scroll);
  let debounce;
  doc.addEventListener('input',event=>{
    const field=event.target;
    if(field.getAttribute('aria-label')!=='Search library'||event.isComposing)return;
    win.clearTimeout(debounce);
    debounce=win.setTimeout(()=>{
      if(doc.activeElement===field)field.dispatchEvent(new win.KeyboardEvent('keydown',{key:'Enter',code:'Enter',bubbles:true}));
    },420);
  });
  if(site){
    const glow=one('.glow');
    if(win.matchMedia('(pointer:fine)').matches)doc.addEventListener('pointermove',e=>{
      if(!reduced())glow.style.transform='translate('+e.clientX+'px,'+e.clientY+'px)';
    });
    const slides=many('.slide');let active=0;
    many('[data-skip]').forEach(b=>b.onclick=()=>{
      active=(active+Number(b.dataset.skip)+slides.length)%slides.length;
      slides.forEach((slide,i)=>slide.hidden=i!==active);
      one('#position').textContent=(active+1)+' / '+slides.length;
    });
  }
  refresh();
})();
