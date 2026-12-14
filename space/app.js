const $=q=>document.querySelector(q);
const icon=s=>'<svg aria-hidden="true"><use href="#'+s+'"/></svg>';
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const fileMode=location.protocol==='file:';
const dataset='https://huggingface.co/datasets/mikbalarikan/cambench-inputs';
const file=f=>fileMode?'inputs/'+f:dataset+'/resolve/main/'+f+'?download=true';
const url=new URL(location.href);
let language=['tr','en'].find(x=>x===url.searchParams.get('lang'))|| (fileMode||navigator.language.startsWith('tr')?'tr':'en');
let filter='all',scope='all';
const say=(tr,en)=>language==='tr'?tr:en;
const names={
  all:['Tümü','All'],easy:['Temel','Easy'],medium:['Orta','Medium'],hard:['İleri','Hard']
};
const label=k=>say(...names[k]);
const topics=tasks.map(t=>[t.focus,t.core?'Core 10':'Extended 50']);
const title=r=>say(r.title_tr,r.title);
const dims=v=>v.map(n=>Number(n.toFixed(3))).join(' × ')+' mm';
const dialog=$('#detail');
const closeButton=()=>'<button class="icon" id="close" aria-label="'+say('Kapat','Close')+'">'+icon('cross')+'</button>';
const normal=s=>s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replaceAll('ı','i');
function render(){
 const query=normal($('#query').value.trim());
 let n=0;
 $('#cards').innerHTML=tasks.map((r,i)=>{
   if(scope==='core'&&!r.core || scope==='new'&&r.core)return '';
   if((filter!=='all'&&r.difficulty!==filter)||!normal([r.id,r.title_tr,r.title,r.project,r.goal,r.goal_tr,...topics[i]].join(' ')).includes(query))return '';
   n++;
   return `<button data-id="${r.id}" class="card ${r.difficulty}" aria-haspopup="dialog">
   <span class="stage"><span class="meta"><span>${r.id}</span><span class="pill"><i class="dot"></i>${label(r.difficulty)}</span></span>
   <img src="assets/${r.id}.webp" alt="" loading="lazy"></span>
   <span class="body"><span class="row"><span class="title">${esc(title(r))}</span><span class="go">${icon('arrow')}</span></span>
   <span class="tagline"><strong>${say(...topics[i])}</strong> · ${dims(r.dims_mm)}</span></span></button>`;
 }).join('')||'<p class="empty">'+say('Eşleşen görev bulunamadı.','No matching tasks.')+'</p>';
 $('#count').textContent=n+' / '+tasks.filter(r=>scope==='all'||(scope==='core'?r.core:!r.core)).length;
 $('#filters').innerHTML=Object.keys(names).map(k=>`<button class="${k}" data-filter="${k}" aria-pressed="${filter===k}">${k==='all'?'':'<i class="dot"></i>'}${label(k)}</button>`).join('');
}
function translate(){
 document.documentElement.lang=language;
 document.querySelectorAll('[data-tr]').forEach(el=>{
   const value=say(el.dataset.tr,el.dataset.en);
   if(el.tagName==='INPUT'){el.placeholder=value;el.setAttribute('aria-label',value)}else el.textContent=value;
 });
 document.querySelectorAll('[data-lang]').forEach(b=>b.setAttribute('aria-pressed',language===b.dataset.lang));
 $('#feature').setAttribute('aria-label',say('CAM-045 görevine bak','Explore CAM-045'));
 $('#zip').href=fileMode?'CAMBench-pilot-inputs.zip':file('CAMBench-Open-v0.3.zip');
 $('#core-file').href=file('CAMBench-Open-v0.1.zip');
 $('#compare').href='compare.html?lang='+language;
 render();
 document.dispatchEvent(new Event('cambench:language'));
}
function show(html){
 $('#inside').innerHTML=html;$('#close').onclick=()=>dialog.close();
 dialog.setAttribute('aria-labelledby','dialogTitle');
 dialog.showModal();dialog.scrollTop=0;
}
function detail(id){
 const r=tasks.find(t=>t.id===id);if(!r)return;
 const m=r.setup_1,links=[['part.step',say('Parça','Part')],['stock.step',say('Stok','Stock')],['drawing.pdf',say('Resim','Drawing')],['prompt.'+language+'.txt','TXT']];
 const prompt=r['prompt_'+language];
 show(`<div class="dhead row"><div><small>${r.id} &nbsp;/&nbsp; ${label(r.difficulty)}</small><h2 id="dialogTitle">${esc(title(r))}</h2></div>${closeButton()}</div>
 <a class="textlink" href="compare.html?lang=${language}#${id}">${say('Takım yollarını karşılaştır','Compare toolpaths')} ↗</a><div class="dgrid"><div class="viewer"><img src="assets/${id}.webp" alt="${esc(title(r))}"><canvas tabindex="0" id="view" aria-label="${say('Ok tuşlarıyla döndür','Rotate with arrow keys')}"></canvas>
 <div class="tools"><span>${say('Sürükle ve döndür','Drag to rotate')}</span><button class="icon" aria-label="Zoom out">−</button><button class="icon" aria-label="Zoom in">+</button><button class="icon" aria-label="Reset">↺</button></div></div>
 <div class="copyarea"><h3>${say('İşleme görevi','Machining task')}</h3><p>${esc(say(r.goal_tr,r.goal))}</p><h3>${say('Kontrol noktası','Verification')}</h3><p>${esc(say(r.check_tr,r.check))}</p>
 <dl><dt>${say('Malzeme','Material')}</dt><dd>${esc(say(r.material.replace('assumed','varsayım'),r.material))}</dd><dt>${say('Parça','Part')}</dt><dd>${dims(r.dims_mm)}</dd><dt>${say('Stok','Stock')}</dt><dd>${dims(r.blank_mm)}</dd><dt>MCS 1</dt><dd>Z → ${m.z} &nbsp; X → ${m.x}</dd><dt>${say('Kaynak','Source')}</dt><dd><a href="${esc(r.project_url)}" target="_blank" rel="noopener">${esc(r.project)} ↗</a></dd></dl></div></div>
 <div class="files"><button class="primary" id="copy">${icon('copy')}${say('Ajan metnini kopyala','Copy agent prompt')}</button>
 ${links.map(([name,txt])=>`<a class="secondary" href="${file(id+'/'+name)}" download="${name}">${icon('download')}${txt}</a>`).join('')}</div><textarea id="manual" readonly hidden></textarea>`);
 $('#copy').onclick=async e=>{
   const button=e.currentTarget;
   try{await navigator.clipboard.writeText(prompt);button.textContent=say('Kopyalandı ✓','Copied ✓')}
   catch{const field=$('#manual');field.hidden=false;field.value=prompt;field.focus();field.select();button.textContent=say('Seçili metni kopyala','Copy selected text')}
 };
 openViewer(id);
}
function protocol(){
 const live=!$('#runs').hidden;
 const notice=live?say('Takım hareketlerini Sonuçlar bölümünden değerlendirebilirsiniz. Varsayılan set 10 görevlidir. 50 görev için --extended kullanın. Eksik görevler sıfır sayılır.','Use Runs to evaluate cutter motion. Core 10 is the default. Use --extended for 50 tasks. Missing tasks score zero.'):say('Bu açık geliştirme seti yerel denemeler içindir.','This development set supports local runs.');
 show(`<div class="dhead row"><div><small>CAMBench Open &nbsp;/&nbsp; v${live?'0.3.0':'0.3'}</small><h2 id="dialogTitle">${say('Uygulama protokolü','Run protocol')}</h2></div>${closeButton()}</div>
 <div class="methodbody">${say(
 '<p>'+notice+'</p><h3>01 &nbsp; Görevi seç</h3><p>ZIP paketini aç. Ajana seçtiğin klasörü ve prompt.tr.txt dosyasını ver. İlk deneme için CAM-001 uygun.</p><h3>02 &nbsp; Takım yollarını oluştur</h3><p>Parçayı ve stoğu aynı koordinat sisteminde aç. task.json içindeki ilk bağlamayı kullan. Kalan stoğu ek bağlamalara aktar. Çalışmayı simülasyonla sınırla.</p><h3>03 &nbsp; Kanıtları sakla</h3><p>CAM projesini, kurulum föyünü, takım listesini, kesici hareketlerini ve doğrulama sonuçlarını kaydet. Yazılım sürümünü ve insan müdahalesini belirt.</p><h3>Puanlama</h3><p>Tamamlanan bölgeler 45, yüzeye yakın örnekler 35, talaş kaldırma 20 puan değerindedir. Sonuçlar örneklemeye dayanır ve tezgâh onayı sağlamaz.</p>',
 '<p>'+notice+'</p><h3>01 &nbsp; Choose a task</h3><p>Extract the ZIP and give your agent one folder and prompt.en.txt. Start with CAM-001.</p><h3>02 &nbsp; Generate toolpaths</h3><p>Open the part and stock in the same coordinate frame. Follow the first setup in task.json. Transfer the remaining stock between setups. Keep the run in simulation.</p><h3>03 &nbsp; Save evidence</h3><p>Save the CAM project, setup sheet, tooling, cutter motion and verification results. Record software versions and any human intervention.</p><h3>Scoring</h3><p>45 points for completed regions, 35 for near-surface coverage and 20 for material removal. Sampled replay scores do not certify a machine program.</p>'
 )}<a href="https://github.com/mikbalarikan/CAMBench/blob/main/PROTOCOL.md" target="_blank" rel="noopener">GitHub · ${say('Ayrıntılar','Protocol')} ↗</a></div>`);
}
dialog.addEventListener('close',()=>{dispose();$('#inside').innerHTML=''});
dialog.onclick=e=>{if(e.target===dialog)dialog.close()};
document.addEventListener('click',e=>{
 const b=e.target.closest('button');if(!b)return;
 if(b.dataset.lang){language=b.dataset.lang;translate()}
 if(b.dataset.scope){scope=b.dataset.scope;document.querySelectorAll('[data-scope]').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));render()}
 if(b.dataset.filter){filter=b.dataset.filter;render();$('#filters [aria-pressed=true]').focus({preventScroll:true})}
 if(b.dataset.id)detail(b.dataset.id);
 if(b.classList.contains('method'))protocol();
});
$('#query').oninput=render;
translate();
