// One shared review for a finished guided workout, a plan logged later or a quick log.
(() => {
  'use strict';
  const root = document.querySelector('#workouts');
  const $ = selector => root.querySelector(selector);
  const all = selector => [...root.querySelectorAll(selector)];
  const {catalog, saved, log, weight, equipment} = JSON.parse(root.dataset.initial);
  root.removeAttribute('data-initial');
  const exercises = new Map(catalog.map(ex => [ex.id, ex]));
  const voice = $('#request-workout');
  const content = $('#w-content');
  const dialog = $('#w-dialog');
  const panel = $('#w-panel');
  const audio = new Audio();
  const params = new URLSearchParams(location.search);
  const selected = new Set();
  let screen, plan, savedId, draft, entry = log, session, resting, timer, speakingId, busy = false, recording = false;
  let language = 'en-IN';
  let appliedText = '';
  const esc = value => String(value).replaceAll('&', '&amp;').replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;').replaceAll('"', '&quot;').replaceAll("'", '&#39;');
  const button = (action, label, cls = 'w-link') =>
    `<button type="button" class="${cls}" data-do="${action}">${label}</button>`;
  const actions = html => `<div class="w-actions">${html}</div>`;
  const muted = text => `<p class="w-muted">${text}</p>`;
  const stats = rows => '<div class="w-stats card">' + rows.map(([key, value]) =>
    `<div><b>${value}</b>${key}</div>`).join('') + '</div>';
  const time = seconds => [Math.floor(seconds / 60), seconds % 60].map(x => String(x).padStart(2, '0')).join(':');
  const totalSets = moves => moves.reduce((n, m) => n + m.sets, 0);
  const copy = obj => JSON.parse(JSON.stringify(obj));

  function notice(message = '', error = false) {
    const el = error ? $('#w-error') : $('#w-status');
    el.textContent = message;
    el.hidden = !message;
    if (error && message) el.scrollIntoView({block:'center'});
  }

  async function request(path, body, status, method = 'POST') {
    busy = true;
    root.setAttribute('aria-busy','true');
    notice('', true);
    notice(status);
    try {
      const response = await fetch('/workouts/' + path, {
        method, headers: {'Content-Type':'application/json'}, body: JSON.stringify(body)
      });
      if (response.redirected || response.status === 401) {
        location.assign('/login');
        throw new Error('Sign in again.');
      }
      const result = await response.json().catch(() => null);
      if (!response.ok || !result) throw new Error(typeof result?.detail === 'string'
        ? result.detail : 'Check the details and try again.');
      return result;
    } finally {
      busy = false;
      root.removeAttribute('aria-busy');
      notice();
    }
  }

  function stopAudio() {
    audio.pause();
    audio.removeAttribute('src');
    audio.load();
  }
  function page(key, title, html, back = '/') {
    voice.hidden = true;
    root.append(voice);
    dialog.close();
    clearInterval(timer);
    stopAudio();
    screen = key;
    notice('', true);
    notice();
    $('#w-title').textContent = title;
    $('#w-back').href = back;
    $('#w-planner').hidden = key !== 'planner';
    document.body.classList.toggle('w-focused', ['review','guide','rest','log'].includes(key));
    content.innerHTML = html;
    window.scrollTo(0,0);
  }

  function modal(title, html) {
    $('#w-dialog-title').textContent = title;
    panel.innerHTML = html;
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop = 0;
  }
  dialog.addEventListener('close', () => {
    panel.querySelector('video')?.pause();
    stopAudio();
    panel.replaceChildren();
  });

  function mountVoice(parent, text) {
    parent.append(voice);
    voice.hidden = false;
    $('#workout-text').value = '';
    appliedText = '';
    $('#workout-text').placeholder = text;
    if (!$('[data-workout-mic]').disabled) $('#record-status').textContent = '';
  }

  function planner() {
    page('planner', 'AI workout planner', '');
    mountVoice($('#w-plan-voice'), 'Aaj chest aur triceps, full gym, 30 minutes');
  }
  document.addEventListener('workoutVoice', event => { recording = event.detail; });

  function preferences() {
    return {
      groups: all('#groups input:checked').map(el => el.value),
      minutes: Number($('[name=duration]:checked').value),
      level: $('[name=level]:checked').value,
      equipment: $('#equipment').value, exclude: [...selected]
    };
  }

  function showPreferences(p) {
    all('#groups input').forEach(el => { el.checked = p.groups.includes(el.value); });
    all('[name=duration]').forEach(el => { el.checked = +el.value === p.minutes; });
    all('[name=level]').forEach(el => { el.checked = el.value === p.level; });
    $('#equipment').value = p.equipment;
    selected.clear();
    p.exclude.forEach(id => selected.add(id));
    displayExclusions();
  }
  function displayExclusions() {
    $('#exclude').textContent = selected.size
      ? 'Excluded · ' + [...selected].map(id => exercises.get(id).name).join(', ')
      : '＋ Exclude exercises';
  }

  voice.addEventListener('submit', async event => {
    event.preventDefault();
    if (busy || recording) return;
    const mode = screen === 'planner' ? 'plan' : 'log';
    try {
      const text = $('#workout-text').value.trim();
      if (!text) throw new Error('Enter a workout description first.');
      const result = await request('interpret', {mode, text}, 'Reading your request…');
      if (mode === 'plan') {
        appliedText = text;
        showPreferences(result);
        notice('Check the settings and exclusions before creating your plan.');
      } else {
        for (const move of result.moves) {
          const row = draft.moves.find(m => m.id === move.id);
          if (row) Object.assign(row, {on:true, sets:move.sets ?? row.sets, reps:move.reps ?? row.reps});
          else if (draft.moves.length < 30) draft.moves.push({...move, on:true});
        }
        if (result.minutes) draft.minutes = result.minutes;
        showLog();
        notice('Check the counts and duration. Fill in any missing details.');
      }
    } catch (e) { notice(e.message, true); }
  });

  function thumb(ex) {
    return ex.thumbnail ? `<img alt="" loading="lazy" src="${ex.thumbnail}">` : '<span class="w-placeholder">'+(ex.motion?'3D':'Aa')+'</span>';
  }
  function row(id, action, info) {
    const ex = exercises.get(id);
    return button(action, thumb(ex) + '<span>' + esc(ex.name) + '<small>' +
      esc(info || ex.group + ' · ' + ex.equipment) + (ex.motion && ex.thumbnail ? ' · 3D' : '') +
      '</small></span><b>›</b>', 'w-lift card');
  }

  function library(mode, index, query = '') {
    const pref = plan?.preferences;
    const valid = catalog.filter(ex => {
      if (mode === 'include') return !draft.moves.some(m => m.id === ex.id);
      if (mode !== 'replace') return true;
      const allowed = equipment[pref.equipment];
      return ex.group === exercises.get(plan.moves[index].id).group &&
        !(ex.advanced && pref.level === 'Beginner') && (!allowed || allowed.includes(ex.equipment)) &&
        !pref.exclude.includes(ex.id) && !plan.moves.some(m => m.id === ex.id);
    });
    const title = {browse:'Exercise library', omit:'Exclude exercises', include:'Add exercise', replace:'Swap exercise'}[mode];
    modal(title, '<input class="field" id="search-lift" placeholder="Search by exercise, muscle or equipment" aria-label="Find exercise">' +
      '<div id="w-list" class="w-stack"></div>' + button('close', 'Done', 'btn-secondary'));
    function filter() {
      const query = $('#search-lift').value.trim().toLowerCase();
      $('#w-list').innerHTML = valid.filter(ex =>
        [ex.name, ex.group, ex.equipment].join(' ').toLowerCase().includes(query)
      ).map(ex => row(ex.id, [mode,ex.id,index].join(':'), mode === 'omit' && selected.has(ex.id)
        ? '✓ Excluded' : '')).join('') || muted('No matching exercises. Try other settings.');
    }
    $('#search-lift').value = query;
    $('#search-lift').oninput = filter;
    filter();
  }

  async function generate(variation) {
    const text = $('#workout-text').value.trim();
    if (!variation && text && text !== appliedText) {
      $('#workout-text').focus();
      throw new Error('Tap Apply to review your description, or clear it to use the selected settings.');
    }
    const p = variation ? plan.preferences : preferences();
    if (!p.groups.length || p.groups.length > 2) throw new Error('Choose one or two muscle groups.');
    const result = await request('plan', {preferences:p, previous:variation ? plan.moves.map(m=>m.id) : []},
      'Finding your workout…');
    plan = result.plan;
    savedId = result.id;
    review();
    if (savedId) notice('Reusing your saved routine. Choose New variation for a fresh plan.');
  }

  function review() {
    const p = plan.preferences;
    page('review', 'Your workout', `
      <section class="workout-banner"><span>Strength · ${esc(p.level)}</span>
        <h1>${esc(plan.name)}</h1>
        <p>${p.minutes} min target &nbsp; · &nbsp; ${plan.moves.length} exercises &nbsp; · &nbsp; ${totalSets(plan.moves)} sets</p>
      </section>
      <div class="w-row"><h2>Exercises</h2>${button('vary','↻ New variation')}</div>
      ${plan.moves.map((m,i)=> row(m.id, 'detail:'+i, m.sets+' sets × '+m.reps+' reps  ·  '+m.rest+'s rest')).join('')}
      ${muted(esc(p.equipment)+' · Tap an exercise for the form guide or to swap it.')}
      ${actions('<div class="w-row">'+button(savedId?'saved':'save',savedId?'Saved':'Save','btn-secondary')+
        button('start','Start workout','btn-primary')+'</div>'+button('post','Log completed workout','w-secondary'))}
    `, '#planner');
  }

  function savedPage() {
    page('saved','Saved routines', '<h1>Your routines</h1>' + (saved.length ? saved.map(({plan:p,id})=>
      '<div class="w-row">'+button('open:'+id, thumb(exercises.get(p.moves[0].id))+'<span>'+esc(p.name)+
        '<small>'+p.preferences.minutes+' min · '+p.moves.length+' exercises</small></span>', 'w-lift card')+
        button('remove:'+id,'Remove','w-link')+'</div>').join('') : muted('Save a workout to repeat it here.')) +
      button('planner','Plan a workout','btn-primary'));
  }


  function guide(id) {
    const ex = exercises.get(id);
    speakingId = id;
    const credit = (author, version, kind) =>
      esc(author) + ' · <a href="https://creativecommons.org/licenses/by-sa/'+version+'/" target="_blank" rel="noopener">CC BY-SA '+version+'</a> · '+kind;
    const source = (url, text) => '<a href="'+esc(url)+'" target="_blank" rel="noopener">'+text+'</a>';
    const pictures = ex.pictures.map((src,n) => '<img alt="'+esc(ex.name)+' · '+(n+1)+'" src="'+src+'">').join('');
    const credits = [];
    if (ex.movie) credits.push(credit('Goulart','4.0', source(ex.sources.video,'Video')+' · trimmed, muted and resized, with stills where used'));
    if (pictures) credits.push(credit(ex.artist,ex.artist === 'Everkinetic'?'3.0':'4.0',
      ex.sources.images.map((u,i)=>source(u,'Illustration '+(i+1))).join(' · ')));
    const media = (ex.movie ? '<video class="w-movie" muted playsinline loop controls preload="none" poster="'+ex.thumbnail+
      '" src="'+ex.movie+'"></video>' : '') +
      (pictures ? (ex.movie?'<details><summary>View illustrations</summary>':'')+
        '<div class="w-pics">'+pictures+'</div>'+(ex.movie?'</details>':'') : '');
    const viewer = ex.motion ? '<fit-motion data-slug="'+esc(ex.motion)+'" data-name="'+esc(ex.name)+'">'+
      '<button type="button" hidden class="motion-toggle" aria-expanded="false">View in 3D</button>'+
      '<p class="w-muted motion-message" role="status"></p><div class="motion-view" hidden></div>'+
      '<div class="motion-fallback">'+media+'</div></fit-motion>' : media;
    return viewer +
      '<div class="card w-stack"><h3>Form cue</h3><p>'+esc(ex.cue)+'</p>'+$('#w-language').innerHTML+'</div>'+
      (credits.length?'<details class="w-muted"><summary>Media credits · wger</summary>'+credits.join('<br>')+'</details>':'');
  }

  function openGuide(id, index) {
    const search = $('#search-lift')?.value;
    modal(exercises.get(id).name, guide(id) + (index != null ? button('swap:'+index,'Swap exercise','btn-secondary') : '')+
      (search != null ? button('back-library','Back to exercises','btn-secondary') : '')+
      button('close','Done','btn-primary'));
    if (search != null) panel.dataset.search = search;
    $('#cue-lang').value = language;
  }
  function speak() {
    const status = $('#cue-status');
    language = $('#cue-lang').value;
    if (!audio.paused) { stopAudio(); status.textContent = ''; return; }
    status.textContent = 'Loading audio…';
    audio.src = '/workouts/cue/'+speakingId+'/'+language;
    audio.onended = () => { status.textContent = ''; };
    audio.play().then(()=>{status.textContent='Playing · tap Listen to stop';})
      .catch(()=>{status.textContent='Couldn’t play this cue. Try again later.';});
  }

  function start() {
    session = {index:0, start:Date.now(), counts:plan.moves.map(()=>0)};
    showSet();
  }
  function showSet() {
    const i = session.index;
    const m = plan.moves[i];
    const n = session.counts[i] + 1;
    page('guide','In session',
      '<div class="w-row"><strong>Exercise '+(i+1)+' of '+plan.moves.length+'</strong>'+button('end','End session')+'</div>'+
      '<progress value="'+(i+1)+'" max="'+plan.moves.length+'"></progress>'+
      '<h1>'+esc(exercises.get(m.id).name)+'</h1>'+
      stats([['Set',n+' / '+m.sets],['Reps',m.reps],['Rest',m.rest+'s']])+guide(m.id)+
      actions(button('done','Complete set '+n,'btn-primary')+button('skip','Skip remaining sets')), '#end');
    $('#cue-lang').value = language;
  }

  function next(skip) {
    const i = session.index;
    const move = plan.moves[i];
    if (!skip) session.counts[i]++;
    if (skip || session.counts[i] === move.sets) session.index++;
    if (session.index === plan.moves.length) return end();
    if (skip) return showSet();
    resting = {until:Date.now()+move.rest*1000, left:move.rest, paused:false};
    const following = plan.moves[session.index];
    page('rest','Rest timer',
      '<div class="w-rest"><p>'+session.counts.reduce((a,b)=>a+b,0)+' of '+totalSets(plan.moves)+
      ' sets complete</p><h1>Take a breather</h1><div id="countdown" role="timer"></div>'+
      '<div class="w-row">'+button('less','−15s','btn-secondary')+button('pause','Pause','btn-secondary')+
      button('more','+15s','btn-secondary')+'</div></div><h2>Up next</h2>'+
      row(following.id,'browse:'+following.id,'Set '+(session.counts[session.index]+1)+' · '+following.reps+' reps')+
      actions(button('continue','Skip rest','btn-primary')+button('end','End session')), '#continue');
    function tick() {
      if (!resting.paused) resting.left = Math.max(0, Math.ceil((resting.until-Date.now())/1000));
      if (resting.left === 0) {showSet();return;}
      $('#countdown').textContent = time(resting.left);
      $('#countdown').style.setProperty('--remaining',Math.min(1,resting.left/move.rest)*360+'deg');
    }
    timer = setInterval(tick,250);
    tick();
  }

  function end() {
    const completed = plan.moves.flatMap((m,i)=>session.counts[i]?[{...m, sets:session.counts[i]}]:[]);
    if (!completed.length) { review(); return; }
    makeDraft(completed, Math.min(600,Math.max(1,Math.round((Date.now()-session.start)/60000))), plan.name);
  }
  function makeDraft(moves = [], minutes = 30, name = 'Strength workout') {
    draft = {name, minutes, calories:null, token:crypto.randomUUID(), moves:moves.map(m=>({...m,on:true})),quick:!moves.length};
    showLog();
  }
  function logRow(m,i) {
    return `<div class="w-log card">
      <label><input type="checkbox" data-tick="${i}" ${m.on?'checked':''}>${esc(exercises.get(m.id).name)}</label>
      <div class="w-counts">
        <label>Sets<input type="number" value="${m.sets??''}" data-index="${i}" data-key="sets" min="1" max="30" inputmode="numeric" required></label>
        <label>Reps<input type="number" value="${m.reps??''}" data-index="${i}" data-key="reps" min="1" max="999" inputmode="numeric" required></label>
      </div></div>`;
  }
  function showLog() {
    page('log','Log workout', `
      <h1>${draft.id?'Edit workout':draft.quick?'Quick log':'What did you do?'}</h1>
      <div id="log-voice"></div>
      <label>Session name<input class="field" id="session-name" maxlength="48" value="${esc(draft.name)}"></label>
      <div class="w-row">
        <label>Minutes<input class="field" id="minutes" type="number" min="1" max="600" inputmode="numeric" value="${draft.minutes}"></label>
        <label>Burned (kcal)<input class="field" id="burn" type="number" min="1" max="5000" inputmode="numeric" placeholder="${weight?'Auto':'Optional'}" value="${draft.calories??''}"></label>
      </div>
      ${muted(weight?'Leave calories blank for an estimate based on your weight.':'No weight on file. Leave calories blank to skip the estimate.')}
      <div class="w-row"><h2>Exercises</h2><span id="selected-count"></span></div>
      <div id="entries" class="w-stack"></div>
      ${button('add','＋ Add exercise','w-secondary')}
      ${muted('Only checked exercises will be logged. Your routine stays the same.')}
      ${actions(button('submitLog',draft.id?'Update activity':'Save workout','btn-primary'))}
    `, draft.id?'#summary':draft.quick?'/':'#review');
    if (draft.quick) mountVoice($('#log-voice'), '3 sets of 10 bench presses, 2 sets of 12 curls, 25 minutes');
    displayRows();
  }
  function displayRows() {
    $('#entries').innerHTML = draft.moves.map(logRow).join('');
    updateCount();
  }
  function updateCount() {
    $('#selected-count').textContent = draft.moves.filter(m=>m.on).length+' selected';
    all('[data-index]').forEach(el=>{ el.disabled = !draft.moves[el.dataset.index].on; });
  }

  function summary() {
    page('summary', 'Activity',
      '<div class="w-success">✓</div><h1 class="w-center">Workout logged</h1>'+
      '<p class="w-center">'+esc(entry.name)+' · '+esc(entry.day)+'</p>'+
      stats([['Minutes',entry.minutes],['Exercises',entry.moves.length],['Sets',totalSets(entry.moves)]])+
      muted(entry.burned ? Math.round(entry.burned)+' kcal burned · '+(entry.calories?'Entered':'Estimated') : 'Calories not estimated')+
      entry.moves.map(m=>row(m.id,'browse:'+m.id,m.sets+' sets × '+m.reps+' reps')).join('')+
      button('edit','Edit activity','btn-secondary')+'<a class="btn-primary" href="/?day='+entry.day+'#activity">View activity</a>');
  }
  async function saveLog() {
    const moves = draft.moves.filter(m=>m.on).map(({id,sets,reps})=>({id,sets,reps}));
    if (!moves.length) throw new Error('Select at least one exercise.');
    if (!draft.name.trim()) throw new Error('Give the workout a name.');
    if (!Number.isInteger(draft.minutes)||draft.minutes<1||draft.minutes>600) throw new Error('Enter 1 to 600 minutes.');
    for(const field of all('#burn, [data-index]:enabled')) if(!field.reportValidity()) return;
    const result = await request('log'+(draft.id?'?activity='+draft.id:''),{
      name:draft.name,minutes:draft.minutes,calories:draft.calories,moves,token:draft.token
    },'Saving…');
    location.replace('/workouts?activity='+result.id);
  }


  root.addEventListener('input', event => {
    const el = event.target;
    if (el.id==='session-name') draft.name=el.value;
    if (el.id==='minutes') draft.minutes=Number(el.value);
    if (el.id==='burn') draft.calories=el.value?Number(el.value):null;
    if (el.dataset.index!=null) draft.moves[+el.dataset.index][el.dataset.key]=Number(el.value);
    if (el.dataset.tick!=null) {
      draft.moves[+el.dataset.tick].on=el.checked;
      updateCount();
    }
    if (el.closest('#groups') && all('#groups input:checked').length>2) {
      el.checked=false;
      notice('Choose up to two muscle groups.');
    }
  });

  async function act(action, el) {
    const [cmd, first, second] = action.split(':');
    const id = Number(first);
    switch (cmd) {
      case 'planner': planner();break;
      case 'saved': savedPage();break;
      case 'generate': await generate(false);break;
      case 'vary': await generate(true);break;
      case 'review': review();break;
      case 'close': dialog.close();break;
      case 'save':
        modal('Save routine','<label>Name<input class="field" id="routine-name" value="'+esc(plan.name)+'" maxlength="48"></label>'+
          button('store','Save routine','btn-primary'));break;
      case 'store': {
        const name = $('#routine-name').value.trim();
        if (!name) {$('#routine-name').focus();return;}
        dialog.close();
        const result = await request('routines',{...plan,name},'Saving…');
        if (!saved.some(r=>r.id===result.id)) saved.unshift(result);
        savedId = result.id; plan = result.plan;
        review(); notice('Routine saved. Reopen it anytime from Saved.');break;
      }
      case 'open':
        savedId=id;plan=copy(saved.find(r=>r.id===id).plan);showPreferences(plan.preferences);review();break;
      case 'remove':
        if (!confirm('Remove this routine? Logged sessions will be kept.')) break;
        await request('routines/'+id,undefined,'Removing…','DELETE');
        saved.splice(saved.findIndex(r=>r.id===id),1);savedPage();break;
      case 'library': library('browse');break;
      case 'back-library': stopAudio();library('browse',undefined,panel.dataset.search);break;
      case 'avoid': library('omit');break;
      case 'omit':
        if(selected.has(id)) selected.delete(id);
        else if(selected.size<50) selected.add(id);
        el.querySelector('small').textContent=selected.has(id)?'✓ Excluded':exercises.get(id).group;
        displayExclusions();break;
      case 'detail': openGuide(plan.moves[id].id,id);break;
      case 'browse': openGuide(id);break;
      case 'swap': panel.querySelector('video')?.pause();stopAudio();library('replace',id);break;
      case 'replace': plan.moves[Number(second)].id=id;savedId=null;review();break;
      case 'speak': speak();break;
      case 'start': start();break;
      case 'done': next(false);break;
      case 'skip': next(true);break;
      case 'end': if(confirm('End this session and review completed sets?'))end();break;
      case 'continue': showSet();break;
      case 'less': case 'more':
        resting.left = Math.max(0,resting.left+(cmd==='less'?-15:15));
        resting.until = Date.now()+resting.left*1000;break;
      case 'pause':
        resting.paused=!resting.paused;
        resting.until=Date.now()+resting.left*1000;
        el.textContent=resting.paused?'Resume':'Pause';break;
      case 'post':makeDraft(plan.moves,plan.preferences.minutes,plan.name);break;
      case 'quick':makeDraft();break;
      case 'add':
        if(draft.moves.length>=30)throw new Error('Log up to 30 exercises at once.');
        library('include');break;
      case 'include':
        draft.moves.push({id,sets:3,reps:10,on:true});
        dialog.close();displayRows();$('#entries').lastElementChild.scrollIntoView({block:'center'});break;
      case 'submitLog':await saveLog();break;
      case 'summary':summary();break;
      case 'edit':draft={...entry,moves:entry.moves.map(m=>({...m,on:true}))};showLog();break;
    }
  }
  root.addEventListener('click', event => {
    const el = event.target.closest('[data-do],#w-back');
    if (!el) return;
    if (busy || recording) {event.preventDefault();return;}
    const action = el.dataset.do || el.hash.slice(1);
    if (!action) return;
    event.preventDefault();
    act(action,el).catch(error=>notice(error.message,true));
  });
  if (entry) summary();
  else if (params.has('saved')) savedPage();
  else if (params.has('quick')) makeDraft();
  else {
    planner();
    if (params.has('library')) library('browse');
  }
})();
