// Optional server enhancement. Downloaded file:// galleries stay fully offline.
(() => {
  if (fileMode) return;
  const panel = $('#runs');
  let state, rows = [], timer, uploading = false, report, note = '';
  const statusLabels = {
    queued: ['Sırada','Queued'], running: ['Hesaplanıyor','Running'], missing: ['Eksik','Missing'],
    interrupted: ['Kesildi','Interrupted'], error: ['Hesaplama hatası','Replay error'],
    ok: ['Hesaplandı','Scored'], done: ['Tamamlandı','Completed'], invalid: ['Geçersiz','Invalid'],
    rejected: ['Reddedildi','Rejected']
  };
  const statusLabel = key => say(...(statusLabels[key] || ['Bilinmiyor','Unknown']));
  const value = n => Number(n).toFixed(4);
  function coverage(result) {
    const m=result.metrics;
    if (!m?.regions) return '';
    const failed=(m.lowest_regions||[]).filter(item=>!item.complete);
    let info='<small class="coverage">'+Number(m.completed_regions)+' / '+Number(m.regions)+
      say(' bölge geçti',' regions passed')+'</small>';
    if (failed.length) {
      const percent=x=>x==null?'—':(100*Number(x)).toFixed(1)+'%';
      info+='<details><summary>'+say('Eksik bölgeler','Incomplete regions')+'</summary>'+
        '<small>'+say('Talaş kaldırma / yüzeye yakın örnekler','Removal / near-surface samples')+'</small>'+
        failed.map(item=>'<small><b>'+esc(item.name)+'</b><br>'+percent(item.removal)+
        ' / '+percent(item.dimensional)+'</small>').join('')+
        (failed.length<m.regions-m.completed_regions?'<small>'+say('Bazı bölgeler gösteriliyor.','Showing a subset.')+'</small>':'')+
        '</details>';
    }
    return info;
  }
  const busy = () => uploading || ['queued', 'running'].includes(report?.status);
  const remember = id => { try {sessionStorage.setItem('cam-run',id)} catch {} };
  async function api(path, config={}) {
    const r = await fetch('/api/'+path, {cache:'no-store', ...config});
    const data = await r.json();
    if (!r.ok) throw new Error(data.error || 'HTTP '+r.status);
    return data;
  }
  function table(headings, body) {
    return '<div class="run-table"><table><thead><tr>'+headings.map(x=>'<th>'+x+'</th>').join('')+
      '</tr></thead><tbody>'+body+'</tbody></table></div>';
  }
  let suite='core',track='autonomous',ticket=0;
  async function refreshBoard(){
    const id=++ticket;
    const board=await api('leaderboard?suite='+suite+'&track='+track);
    if(id===ticket)rows=board.entries;
  }
  function ranking() {
    if (state.mode !== 'ranked') return '';
    const entries = rows.map((r,i)=>'<tr><td>'+(i+1)+'</td><td>'+esc(r.agent)+'</td><td>'+esc(r.backend)+
      '</td><td>'+ (r.human_in_loop ? say('Destekli','Assisted') : say('Otonom','Autonomous'))+
      '</td><td>'+new Date(r.created*1000).toISOString().slice(0,10)+'</td><td>'+value(r.score)+'</td></tr>').join('');
    const toggle=(key,val,text,on)=>'<button data-'+key+'="'+val+'" aria-pressed="'+on+'">'+text+'</button>';
    return '<div class="run-block" id="ranking"><h3>'+say('Sıralama','Leaderboard')+'</h3><div class="suite-picker">'+
      toggle('suite','core',say('Çekirdek · 10','Core · 10'),suite==='core')+
      toggle('suite','extended',say('Genişletilmiş · 50','Extended · 50'),suite==='extended')+
      '<div></div>'+toggle('track','autonomous',say('Otonom','Autonomous'),track==='autonomous')+
      toggle('track','assisted',say('Destekli','Assisted'),track==='assisted')+'</div><p>'+
      say('Seçili kategoride hesap başına en iyi puan. İnsan desteği katılımcının beyanıdır.',
          'Best score per account in this category. Human assistance is self-reported.')+'</p>'+
      (entries ? table(['#',say('Ajan','Agent'),'CAM',say('Koşu','Run'),'UTC',say('Puan','Score')],entries)
               : '<p>'+say('Bu sürümde henüz sonuç yok.','No results for this revision yet.')+'</p>')+'</div>';
  }
  function drawReport() {
    const block = $('#run-report');
    if (!block) return;
    let html = '';
    if (report) {
      html = '<div class="row"><h3>'+statusLabel(report.status)+'</h3>'+
        (typeof report.score==='number' ? '<strong class="run-score">'+value(report.score)+' / 100</strong>':'')+'</div>';
      if (report.error) html+='<p>'+esc(report.error)+'</p>';
      if (report.tasks) {
        const count=Object.values(report.tasks).filter(r=>r.status!=='missing').length;
        html+='<p class="run-count">'+count+' / '+Object.keys(report.tasks).length+' '+say('görev gönderildi. Eksik görevler sıfır sayılır.',
          'tasks submitted. Missing tasks count as zero.')+'</p>';
        const body=Object.entries(report.tasks).map(([tid,result])=>{
          const line=result.metrics?.motion_line;
          const reasons=(result.reasons||[]).map(esc).join(', ')+(line?' · '+say('Kayıt ','Record ')+Number(line):'');
          const task=tasks.find(r=>r.id===tid);
          return '<tr><td>'+esc(tid)+'</td><td>'+esc(task?title(task):tid)+'</td><td>'+statusLabel(result.status)+coverage(result)+
            (reasons?'<small>'+reasons+'</small>':'')+'</td><td>'+value(result.score)+'</td></tr>';
        }).join('');
        html+=table([say('Kod','ID'),say('Parça','Part'),say('Durum','Status'),say('Puan','Score')],body);
        html+='<button class="secondary" id="save-run">'+icon('download')+say('Raporu indir','Download report')+' · JSON</button>';
      }
    }
    block.innerHTML=html+(note?'<p class="run-note">'+esc(note)+'</p>':'');
    if ($('#save-run')) $('#save-run').onclick=()=>{
      const link=document.createElement('a');
      link.href=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json'}));
      link.download='CAMBench-'+report.id.slice(0,12)+'.json';
      link.click(); setTimeout(()=>URL.revokeObjectURL(link.href),3000);
    };
    if ($('#run-submit')) $('#run-submit').disabled=busy();
  }
  function renderRuns() {
    if(!state) return;
    const ranked=state.mode==='ranked';
    const login=ranked && !state.authenticated;
    let form='';
    if(!state.ready) form='<p>'+say('Puanlama verileri henüz hazır değil.','Scoring data is not ready yet.')+'</p>';
    else if(login) form='<a class="primary" target="_blank" rel="noopener" href="/login">'+
      say('Yeni sekmede Hugging Face ile giriş yap','Sign in with Hugging Face in a new tab')+' ↗</a>';
    else form='<form id="run-form"><label for="run-file">'+say('Gönderim ZIP dosyası','Submission ZIP')+' · 24 / 80 MiB</label>'+
      '<label class="run-picker"><span id="run-selected">'+say('ZIP dosyası seç','Choose ZIP file')+'</span>'+
      '<input id="run-file" name="archive" type="file" accept=".zip,application/zip" required></label>'+
      (ranked?'<label class="run-consent"><input type="checkbox" required> '+say(
        'Ajan adı, CAM yazılımı, destek durumu, tarih ve puanın yayımlanmasını kabul ediyorum. Günde üç gönderim hakkım var.',
        'I agree to publish the agent and CAM labels, assistance flag, date and score. Three submissions per UTC day.')+'</label>':'')+
      '<div class="buttons"><button id="run-submit" class="primary">'+say('Hareketleri değerlendir','Evaluate motion')+'</button>'+
      (ranked?'<button type="button" class="secondary" id="run-logout">'+say('Çıkış','Sign out')+'</button>':'')+'</div></form>';
    const limits=state.limits;
    const count=n=>n.toLocaleString(language==='tr'?'tr-TR':'en-US');
    const capacity=limits?say(
      'Çekirdek sette görev başına '+count(limits.task_moves)+', toplam '+count(limits.total_moves)+' hareket.',
      'Core limits · '+count(limits.task_moves)+' moves per task, '+count(limits.total_moves)+' in total.'):'';
    const banner=state.staging?'<p class="staging">'+say('Özel test ortamı · Sonuçlar genel sıralamaya girmez.','Private staging · Scores do not enter the public ranking.')+'</p>':'';
    panel.innerHTML=banner+'<div class="heading"><h2>'+say('Sonuçlar','Runs')+'</h2><small>'+
      (ranked?(state.staging?say('Deneme sıralaması','Test ranking'):say('Açık sıralama','Ranked')):say('Yerel deneme · Sıralama dışı','Local · Unranked'))+
      ' / v'+esc(state.version)+'</small></div><div class="run-board"><div class="run-block"><h3>'+
      say('Takım yolu gönder','Submit a toolpath')+'</h3><p>'+say(
      'meta.json ile en az bir görev için tools.json ve motion.jsonl içeren bir arşiv seçin. Varsayılan 10 görev için 24 MiB. Elli görev için meta.json içinde "suite": "extended" kullanın. Bu sette 80 MiB ve 5 milyon hareket sınırı var. Eksikler sıfırdır.',
      'Include meta.json plus tools.json and motion.jsonl for at least one task. Core 10 allows 24 MiB. Set "suite": "extended" in meta.json for 50 tasks, 80 MiB and 5 million moves. Missing tasks score zero.')+
      ' '+capacity+'</p><a class="textlink" href="https://github.com/mikbalarikan/CAMBench/blob/main/docs/NX-EXPORT.md" target="_blank" rel="noopener">'+
      say('NX dışa aktarıcı','NX exporter')+' ↗</a> &nbsp; <a class="textlink" href="https://github.com/mikbalarikan/CAMBench/blob/main/docs/SUBMISSION.md" target="_blank" rel="noopener">'+
      say('Gönderim biçimi','Submission format')+' ↗</a><p class="run-limit">'+
      say('Deneysel puanlama fikstürü ve tezgâhı doğrulamaz.','Experimental scoring does not verify fixtures or the machine.')+'</p>'+form+'</div><div id="run-report" class="run-block" aria-live="polite"></div></div>'+
      ranking();
    if ($('#run-file')) $('#run-file').onchange=event=>{
      $('#run-selected').textContent=event.target.files[0]?.name || say('ZIP dosyası seç','Choose ZIP file');
    };
    if ($('#run-form')) $('#run-form').onsubmit=submit;
    if ($('#run-logout')) $('#run-logout').onclick=async()=>{
      await api('logout',{method:'POST',headers:{'X-CSRF':state.csrf}});remember('');location.reload();
    };
    drawReport();
  }
  panel.addEventListener('click',async event=>{
    const b=event.target.closest('[data-suite],[data-track]');
    if(!b)return;
    suite=b.dataset.suite||suite;track=b.dataset.track||track;
    rows=[];
    const el=$('#ranking');
    el.outerHTML=ranking();
    try{await refreshBoard();$('#ranking').outerHTML=ranking()}
    catch(err){note=err.message;drawReport()}
  });
  async function poll(id){
    clearTimeout(timer);
    try {
      report=await api('jobs/'+id);
      note='';
      if (busy()) timer=setTimeout(()=>poll(id),2200);
      else {
        drawReport();
        if (state.mode==='ranked') {
          if(report.tasks)suite=Object.keys(report.tasks).length===50?'extended':'core';
          if(typeof report.human_in_loop==='boolean')track=report.human_in_loop?'assisted':'autonomous';
          await refreshBoard();
          renderRuns();
        }
        return;
      }
    } catch(err) { note=err.message; report=null; }
    drawReport();
  }
  async function submit(event) {
    event.preventDefault();
    if (busy()) return;
    const file=$('#run-file').files[0];
    if (!file||file.size>80*1024*1024) {
      note=say('80 MiB sınırı aşıldı.','The file exceeds 80 MiB.');drawReport();return;
    }
    note=say('Yükleniyor…','Uploading…');report=null;uploading=true;drawReport();
    try {
      const headers={'Content-Type':'application/zip'};
      if (state.mode==='ranked') Object.assign(headers,{'X-CSRF':state.csrf,'X-CAMBench-Consent':'publish'});
      report=await api('submit',{method:'POST',headers,body:file});
      remember(report.id);note='';
    } catch(err){note=err.message}
    uploading=false;drawReport();
    if (report) poll(report.id);
  }
  document.addEventListener('cambench:language', renderRuns);
  (async()=>{
    try {state=await api('status')} catch{return}
    if (!['ranked','local'].includes(state?.mode))return;
    panel.hidden=false;
    $('.run-tab').hidden=false;
    $('.eyebrow').lastChild.textContent=' V'+state.version;
    if (state.mode==='ranked') {
      try {await refreshBoard()} catch(err) {note=err.message}
    }
    renderRuns();
    if (location.hash==='#runs')panel.scrollIntoView();
    try {
      const saved=sessionStorage.getItem('cam-run');
      if (saved && state.authenticated && /^[0-9a-f]{48}$/.test(saved)) poll(saved);
    } catch {}
  })();
})();
