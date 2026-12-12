'use strict';
(() => {
  const $ = s => document.querySelector(s);
  const all = (s, root = document) => Array.from(root.querySelectorAll(s));
  const views = all('.view'), nav = all('nav a'), term = $('#term'), filter = $('#filter');
  const dialog = $('dialog'), frame = $('iframe'), stage = $('#stage');
  const scope=$('#scope');
  const inTab = () => views.find(v => !v.hidden);
  const activeLinks = (v) => all('a.open',v).filter(a => !a.closest('[hidden]'));
  let opener, links = [], cursor = 0, lastView;
  const groups = all('[data-group]');
  const initialGroup = () => {
    const params = new URLSearchParams(location.search);
    const id = params.get('group'), name = params.get('dataset');
    const matches = groups.filter(b => id ? b.dataset.groupId === id :
        name && b.dataset.datasetName === name);
    return matches.length === 1 ? matches[0] : groups[0];
  };
  let currentGroup = initialGroup();
  function view() {
    const route = location.hash.match(/^#matrix\/([0-9a-f]{24})$/);
    const hash = route ? '#matrix' : location.hash === '#subjects' ? '#objects' : location.hash;
    const selected = views.find(v => '#'+v.id === hash) || views[0];
    for (const v of views) v.hidden = v !== selected;
    for (const a of nav) a.setAttribute('aria-current',a.hash === '#'+selected.id);
    $('#caption').textContent = nav[views.indexOf(selected)].firstChild.textContent.trim();
    if (selected.id === 'matrix' && groups.length) {
      currentGroup = route ? groups.find(b => b.dataset.groupId === route[1]) || groups[0] : initialGroup();
      for (const b of groups) {
        b.classList.toggle('selected', b === currentGroup);
        b.setAttribute('aria-pressed', b === currentGroup);
      }
      for (const section of all('.dataset')) section.hidden=section.dataset.dataset!==currentGroup.dataset.group;
    }
    if (selected.id !== 'search') lastView = selected.id;
    applyFilter();
  }
  function applyFilter() {
    const v = inTab(), search = (v.id==='matrix' && scope ? scope : term).value.trim().toLowerCase(), f = filter.value;
    let count = 0;
    const matches = el => (!f || el.dataset.tags.split(' ').includes(f)) && el.dataset.search.toLowerCase().includes(search);
    for (const item of all('[data-search]',v)) {
      const ok = matches(item);
      if (item.matches('.cell')) item.classList.toggle('fade',!ok);
      else item.hidden = !ok;
      if (ok && !item.closest('.dataset[hidden]')) count++;
    }
    for (const tr of all('.matrix tbody tr',v)) tr.hidden = !tr.querySelector('.cell:not(.fade)');
    $('output').textContent = (f || search) ? '匹配 '+count+' 项' : '';
    $('#empty').hidden = !((f || search) && !count);
  }
  // file:// pages can change the fragment without reloading or replacing the query.
  function tabHash(key) {
    if (key==='matrix' && currentGroup && currentGroup!==initialGroup()) {
      return '#matrix/'+currentGroup.dataset.groupId;
    }
    return '#'+key;
  }
  function change(key) {
    if (!document.getElementById(key)) return;
    history.replaceState(null,'',tabHash(key));
    view();
  }
  function preview(link) {
    opener = link;
    const row = link.closest('.matrix tr');
    links = activeLinks(row || link.closest('.view'));
    cursor = links.indexOf(link);
    show(0);
    dialog.showModal();
    $('#close').focus();
  }
  function show(delta) {
    cursor += delta;
    const a = links[cursor];
    frame.src = a.href+'#embedded';
    $('#external').href = a.href;
    $('#modal-title').textContent = a.dataset.label;
    $('#prev').disabled = cursor===0;
    $('#next').disabled = cursor===links.length-1;
  }
  $('#prev').onclick=()=>show(-1);
  $('#next').onclick=()=>show(1);
  $('#close').onclick=()=>dialog.close();
  dialog.onclose=()=>{frame.src='about:blank';opener?.focus({preventScroll:true})};
  dialog.addEventListener('click', e=>{ if(e.target===dialog && (e.clientX<dialog.offsetLeft || e.clientX>dialog.offsetLeft+dialog.offsetWidth || e.clientY<dialog.offsetTop || e.clientY>dialog.offsetTop+dialog.offsetHeight)) dialog.close() });
  document.addEventListener('click', e=>{
    const a=e.target.closest('a.open');
    if(a && !e.ctrlKey && !e.metaKey && !e.shiftKey){e.preventDefault();preview(a)}
  });
  window.addEventListener('hashchange',()=>{term.value='';filter.value='';view()});
  term.oninput=()=>{
    if ($('#search') && term.value.trim()) change('search');
    else if (!$('#search') && term.value.trim()) change('sources');
    else if (!term.value && lastView) change(lastView);
    applyFilter();
  };
  filter.onchange=applyFilter;
  if(scope) scope.oninput=applyFilter;
  $('#reset').onclick=()=>{if(scope) scope.value=''; term.value='';filter.value='';change(lastView || views[0].id)};
  const toggle=()=>{$('#expand').textContent=stage.classList.toggle('full')?'退出全屏':'⛶　全屏'};
  $('#expand').onclick=toggle;
  document.onkeydown=e=>{
    if(dialog.open){
      if(e.key==='ArrowRight' && !$('#next').disabled)show(1);
      if(e.key==='ArrowLeft' && !$('#prev').disabled)show(-1);
    } else if(e.key==='Escape' && stage.classList.contains('full')) toggle();
    else if(e.key===' ' && e.target.matches('.open')){e.preventDefault();preview(e.target)}
  };
  for (const b of groups) b.onclick=()=>{
    if (b === currentGroup) return;
    currentGroup = b;
    history.pushState(null,'',tabHash('matrix'));
    view();
  };
  const matrixTab = nav.find(a => a.hash === '#matrix');
  if (matrixTab) matrixTab.onclick=e=>{
    if (!e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey) {
      e.preventDefault();
      location.hash = tabHash('matrix');
    }
  };
  for (const m of all('.matrix')) {
    let col=-1;
    const highlight=index=>{
      if(index===col) return;
      for(const tr of m.rows){
        tr.cells[col]?.classList.remove('lit');
        tr.cells[index]?.classList.add('lit');
      }
      col=index;
    };
    m.onmouseover=m.onfocusin=e=>highlight(e.target.closest('td,th')?.cellIndex??-1);
    m.onmouseleave=m.onfocusout=()=>highlight(-1);
  }
  view();
  if(location.hash) window.addEventListener('load',()=>requestAnimationFrame(()=>window.scrollTo(0,0)),{once:true});
  if(document.body.dataset.start==='open' && !location.hash && !location.search && activeLinks(inTab()).length)preview(activeLinks(inTab())[0]);
})();
