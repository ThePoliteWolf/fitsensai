// Plan from a description or muscle group, explore form and log completed exercises.
(() => {
  'use strict';
  const root = document.querySelector('#workouts');
  const $ = selector => root.querySelector(selector);
  const all = selector => [...root.querySelectorAll(selector)];
  const {catalog, saved, log, weight, equipment, trainingMET, defaultTraining, warmups, cardio: cardioOptions} = JSON.parse(root.dataset.initial);
  root.removeAttribute('data-initial');
  const exercises = new Map(catalog.map(ex => [ex.id, ex]));
  const voice = $('#request-workout');
  const model = root.dataset.model;
  const home = $('#w-back').getAttribute('href');
  const content = $('#w-content');
  const dialog = $('#w-dialog');
  const panel = $('#w-panel');
  const wideGuide = matchMedia('(min-width: 960px)');
  const audio = new Audio();
  const params = new URLSearchParams(location.search);
  const exclusions = new Set();
  let muscle;
  let screen, plan, savedId, draft, entry = log, speakingId, busy = false, recording = false;
  let language = 'en-IN';
  let planDescription = '';
  const esc = value => String(value).replaceAll('&', '&amp;').replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;').replaceAll('"', '&quot;').replaceAll("'", '&#39;');
  const button = (action, label, cls = 'w-link') =>
    `<button type="button" class="${cls}" data-do="${action}">${label}</button>`;
  const actions = html => `<div class="w-actions">${html}</div>`;
  const muted = text => `<p class="w-muted">${text}</p>`;
  const stats = rows => '<div class="w-stats card">' + rows.map(([key, value]) =>
    `<div><b>${value}</b>${key}</div>`).join('') + '</div>';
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
    voice.inert = true;
    const feedback = $('#settings-feedback');
    if (feedback) feedback.textContent = status;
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
      voice.inert = false;
      if (feedback) feedback.textContent = '';
      root.removeAttribute('aria-busy');
      notice();
    }
  }

  function stopAudio() {
    audio.pause();
    audio.removeAttribute('src');
    audio.load();
    if ($('#cue-label')) {
      $('#cue-label').textContent = 'Hear form';
      $('#cue-status').textContent = '';
    }
  }
  function page(key, title, html, back = home) {
    voice.hidden = true;
    root.append(voice);
    dialog.close();
    panel.replaceChildren();
    stopAudio();
    screen = key;
    root.dataset.screen = key;
    notice('', true);
    notice();
    $('#w-title').textContent = title;
    $('#w-back').href = back;
    $('#w-planner').hidden = key !== 'planner';
    document.body.classList.toggle('w-focused', ['review','log'].includes(key));
    content.innerHTML = key === 'review' || key === 'summary' ? withGuide(html) : html;
    previewGuide(content);
    window.scrollTo(0,0);
  }

  function modal(title, html) {
    $('#w-dialog-title').textContent = title;
    panel.innerHTML = html;
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop = 0;
  }
  dialog.addEventListener('cancel', event => { if (busy) event.preventDefault(); });
  dialog.addEventListener('close', () => {
    if (dialog.open) return;
    stopAudio();
    panel.replaceChildren();
    previewGuide(content);
  });

  function showText(focus = false) {
    $('#w-type').hidden = false;
    $('[data-do=type]').hidden = true;
    $('[data-do=type]').setAttribute('aria-expanded', 'true');
    if (focus) $('#workout-text').focus();
  }

  function mountVoice(parent, placeholder) {
    const planning = screen === 'planner';
    parent.append(voice);
    voice.hidden = false;
    voice.dataset.mode = planning ? 'plan' : 'log';
    $('#voice-label').textContent = planning ? 'Plan by voice' : 'Describe your session';
    $('[data-send]').textContent = planning ? 'Show exercises' : 'Apply to log';
    $('#workout-text').value = '';
    $('#workout-text').placeholder = placeholder;
    $('#w-type').hidden = true;
    $('[data-do=type]').hidden = false;
    $('[data-do=type]').setAttribute('aria-expanded', 'false');
    if (!$('[data-workout-mic]').disabled) $('#record-status').textContent = '';
    if (!planning || $('[data-workout-mic]').disabled) showText();
  }

  function planner(description = '') {
    page('planner', 'AI workout planner', '');
    mountVoice($('#w-plan-voice'), 'Chest aur triceps, full gym, 30 minutes');
    if (description) {
      $('#workout-text').value = description;
      showText(true);
    }
  }
  document.addEventListener('workoutVoice', event => { recording = event.detail; });

  // Remember the manual controls for this browser tab. Keep transcripts out of storage.
  const settingsKey = 'fitsensai.workout.settings';
  let settings = {};
  try { settings = JSON.parse(sessionStorage.getItem(settingsKey)) || {}; } catch {}

  function muscleSettings(group) {
    muscle = group;
    modal(group + ' workout', $('#muscle-settings').innerHTML);
    for (const input of all('#w-panel input[type=radio]')) {
      if (input.value === String(settings[input.name])) input.checked = true;
    }
    if (Object.hasOwn(equipment, settings.equipment)) $('#equipment').value = settings.equipment;
    $('#gear-summary').textContent = $('#equipment').value;
    $('#equipment').onchange = () => { $('#gear-summary').textContent = $('#equipment').value; };
    $('#w-exclusions').innerHTML = catalog.filter(ex => ex.group === group && ex.motion).map(ex =>
      '<label><input type="checkbox" value="' + ex.id + '"' + (exclusions.has(ex.id) ? ' checked' : '') +
      '> ' + esc(ex.name) + '</label>').join('');
  }

  function manualPreferences() {
    const minutes = Number($('[name=duration]:checked').value);
    const level = $('[name=level]:checked').value;
    const gear = $('#equipment').value;
    for (const input of all('#w-exclusions input')) {
      if (input.checked) exclusions.add(Number(input.value));
      else exclusions.delete(Number(input.value));
    }
    settings = {duration:minutes, level, equipment:gear};
    try { sessionStorage.setItem(settingsKey, JSON.stringify(settings)); } catch {}
    return {groups:[muscle], minutes, level, equipment:gear, exclude:[...exclusions]};
  }

  voice.addEventListener('submit', async event => {
    event.preventDefault();
    if (busy || recording) return;
    const mode = screen === 'planner' ? 'plan' : 'log';
    try {
      const text = $('#workout-text').value.trim();
      if (!text) throw new Error('Enter a workout description first.');
      const result = await request('interpret', {mode, text}, model + ' is reading your request…');
      if (mode === 'plan') {
        await generate(result, [], text);
      } else {
        for (const move of result.moves) {
          const row = draft.moves.find(m => m.id === move.id);
          if (row) Object.assign(row, {on:true, sets:move.sets ?? row.sets, reps:move.reps ?? row.reps});
          else if (draft.moves.length < 30) draft.moves.push({...move, on:true});
        }
        if (result.minutes) draft.minutes = result.minutes;
        if (result.cardio) {
          draft.cardio = result.cardio;
          if (!draft.moves.length && draft.name === 'Strength workout') draft.name = cardioName(result.cardio);
        }
        if (result.training) {
          draft.training = result.training;
          if (draft.name === 'Strength workout') draft.name = result.training;
        }
        draft.sessionOnly = !draft.moves.length && !!(result.training || result.cardio) && !!result.minutes;
        showLog();
        notice('Check the counts and duration. Fill in any missing details.');
      }
    } catch (e) {
      showText();
      notice(e.message, true);
    }
  });

  function setInfo({sets, reps}) {
    return sets + (sets === 1 ? ' set' : ' sets') + ' × ' + reps + (reps === 1 ? ' rep' : ' reps');
  }
  function row(id, action, info) {
    const ex = exercises.get(id);
    return button(action, '<span>' + esc(ex.name) + '<small>' +
      esc(info || ex.group + ' · ' + ex.equipment) + '</small></span><b>›</b>', 'w-lift card');
  }

  function matchingExercises(list, query) {
    const terms = query.trim().toLowerCase().split(/\s+/).map(term => term.replaceAll('-', ''));
    return list.filter(ex => {
      const text = [ex.name, ex.group, ex.equipment].join(' ').toLowerCase().replaceAll('-', '');
      return terms.every(term => text.includes(term));
    });
  }

  function library(mode, index, query = '') {
    const pref = plan?.preferences;
    const valid = catalog.filter(ex => {
      if (mode === 'include') return !['Warm-up','Cardio'].includes(ex.group) && !draft.moves.some(m => m.id === ex.id);
      if (!ex.motion) return false;
      if (mode !== 'replace') return true;
      const allowed = equipment[pref.equipment];
      return ex.group === exercises.get(plan.moves[index].id).group &&
        !(ex.advanced && pref.level === 'Beginner') && (!allowed || allowed.includes(ex.equipment)) &&
        !pref.exclude.includes(ex.id) && !plan.moves.some(m => m.id === ex.id);
    });
    const title = {browse:'3D exercise library', include:'Add exercise', replace:'Swap exercise'}[mode];
    const picker = '<input class="field" id="search-lift" placeholder="Search by exercise, muscle or equipment" aria-label="Find exercise">' +
      '<div id="w-list" class="w-stack"></div>' + button('close', 'Done', 'btn-secondary');
    modal(title, mode === 'browse' ? withGuide(picker) : picker);
    function filter() {
      $('#w-list').innerHTML = matchingExercises(valid, $('#search-lift').value)
        .map(ex => row(ex.id, [mode,ex.id,index].join(':'))).join('') || muted('No matching exercises. Try other settings.');
      const selected = panel.querySelector('.w-guide')?.dataset.action;
      if (selected && wideGuide.matches) {
        const current = all('#w-list button').find(item => item.dataset.do === selected);
        current?.setAttribute('aria-current', 'true');
      }
    }
    $('#search-lift').value = query;
    $('#search-lift').oninput = filter;
    filter();
    previewGuide(panel);
  }

  async function generate(preferences, previous = [], description = '') {
    const result = await request('plan', {preferences, previous},
      preferences.groups.length ? 'Preparing your strength plan…' : 'Preparing your cardio routine…');
    planDescription = description;
    plan = result.plan;
    savedId = result.id;
    review();
    if (savedId) notice('Reusing your saved routine. Choose New variation for a fresh plan.');
  }

  const cardioMinutes = cardio => cardio.intervals.reduce((total, block) => total + block.minutes, 0);
  const cardioName = cardio => cardio.intervals.length === 1 ? exercises.get(cardio.intervals[0].id).name : 'Cardio mix';
  const cardioInfo = (minutes, effort) => minutes+' min · '+effort+' effort';

  function cardioRows(cardio) {
    return muted(esc(cardioInfo(cardioMinutes(cardio), cardio.effort)))+
      cardio.intervals.map(block => row(block.id, 'browse:'+block.id,
        block.minutes+' min'+(cardioOptions[block.id].bursts ? ' · 40 s on, 20 s rest' : ''))).join('');
  }

  function warmupSection(groups) {
    const ids = [...new Set(groups.map(group => warmups[group]).filter(Boolean))].slice(0, 2);
    return '<details class="w-gear card"><summary>Stretch before this workout</summary><div class="w-stack">'+
      ids.map(id => row(id, 'browse:'+id, 'Move slowly · 20 seconds'+([11002,11003].includes(id) ? ' per side' : ''))).join('')+
      '</div></details>';
  }

  function review() {
    const p = plan.preferences;
    const cardio = plan.cardio;
    const hasStrength = plan.moves.length > 0;
    const kind = hasStrength ? (cardio ? 'Strength + cardio' : 'Strength') : 'Cardio';
    const mixable = !hasStrength && p.cardio.id == null;
    page('review', 'Your workout', `
      <section class="workout-banner"><span>${kind} · ${esc(hasStrength ? p.level : cardio.effort)}</span>
        <h1>${esc(plan.name)}</h1>
        <p>${p.minutes} min target &nbsp; · &nbsp; ${hasStrength ? totalSets(plan.moves)+' sets' : cardio.intervals.length+(cardio.intervals.length === 1 ? ' activity' : ' activities')}</p>
      </section>
      ${planDescription ? '<div class="w-row w-request-summary"><p><strong>Your request</strong><br>'+esc(planDescription)+'</p>'+
        button('edit-request','Edit request')+'</div>' : ''}
      ${warmupSection([...plan.moves.map(m => exercises.get(m.id).group), ...(cardio ? ['Cardio'] : [])])}
      ${hasStrength ? '<div class="w-row"><h2>Exercises</h2>'+button('vary','↻ New variation')+'</div>' : ''}
      ${plan.moves.map((m,i)=> row(m.id, 'detail:'+i, setInfo(m)+' · '+m.rest+'s rest')).join('')}
      ${hasStrength ? muted(esc(p.equipment)+(savedId ? ' · Saved routine' : ' · Strength plan by '+esc(model))+'. Tap an exercise for the form guide or to swap it.') : ''}
      ${cardio ? '<div class="w-row"><h2>'+(hasStrength ? 'Cardio finisher' : 'Cardio')+'</h2>'+(mixable ? button('vary','↻ New variation') : '')+'</div>'+cardioRows(cardio) : ''}
      ${button('post','Log this workout','btn-primary')}
      ${button(savedId?'saved':'save',savedId?'View saved routines':'Save routine','w-link')}
    `, '#planner');
  }

  function savedPage() {
    page('saved','Saved routines', '<h1>Your routines</h1>' + (saved.length ? saved.map(({plan:p,id})=>
      '<div class="w-row">'+button('open:'+id, '<span>'+esc(p.name)+
        '<small>'+p.preferences.minutes+' min · '+(p.preferences.cardio ? cardioInfo(p.preferences.cardio.minutes, p.preferences.cardio.effort)+' cardio' : p.moves.length+' exercises')+'</small></span>', 'w-lift card')+
        button('remove:'+id,'Remove','w-link')+'</div>').join('') : muted('Save a workout to repeat it here.')) +
      button('planner','Plan a workout','btn-primary'));
  }


  function guide(id) {
    const ex = exercises.get(id);
    speakingId = id;
    const viewer = ex.motion
      ? '<fit-motion data-slug="'+esc(ex.motion)+'" data-name="'+esc(ex.name)+'">'+
        '<p class="w-muted motion-message" role="status">Loading 3D movement…</p>'+
        '<button type="button" hidden class="motion-retry">Retry 3D</button>'+
        '<div class="motion-view" hidden></div></fit-motion>'
      : '';
    return viewer + '<div class="card w-stack"><h3>Form cue</h3><p>'+esc(ex.cue)+'</p>'+
      $('#w-language').innerHTML+'</div>';
  }

  // One active 3D player. Phones show a dialog, wide layouts keep the list alongside it.
  function withGuide(html) {
    return '<div class="w-split"><div class="w-stack w-choices">' + html +
      '</div><aside class="w-stack w-guide" aria-label="Exercise guide"></aside></div>';
  }

  function previewGuide(parent) {
    const slot = parent.querySelector('.w-guide');
    if (!wideGuide.matches || !slot || slot.hasChildNodes()) return;
    const previous = [...parent.querySelectorAll('.w-lift')].find(row => row.dataset.do === slot.dataset.action);
    const row = previous || parent.querySelector('.w-choices > .w-lift, #w-list > .w-lift');
    if (row) openGuide(row);
  }

  wideGuide.addEventListener('change', () => {
    if (wideGuide.matches) {
      previewGuide(dialog.open ? panel : content);
    } else {
      for (const slot of all('.w-guide')) {
        if (slot.hasChildNodes()) stopAudio();
        slot.replaceChildren();
      }
      for (const row of all('.w-choices [aria-current]')) row.removeAttribute('aria-current');
    }
  });

  function openGuide(trigger) {
    const [action, value] = trigger.dataset.do.split(':');
    const index = action === 'detail' ? Number(value) : null;
    const id = index == null ? Number(value) : plan.moves[index].id;
    const slot = trigger.closest('.w-split')?.querySelector('.w-guide');
    const name = exercises.get(id).name;
    const swap = index != null ? button('swap:'+index,'Swap exercise','btn-secondary') : '';
    stopAudio();
    if (slot) slot.dataset.action = trigger.dataset.do;
    if (wideGuide.matches && slot) {
      const list = trigger.closest('.w-choices');
      list.querySelector('[aria-current]')?.removeAttribute('aria-current');
      trigger.setAttribute('aria-current', 'true');
      slot.innerHTML = '<h2 aria-live="polite">'+esc(name)+'</h2>' + guide(id) + swap;
      slot.scrollTop = 0;
    } else {
      const search = $('#search-lift')?.value;
      modal(name, guide(id) + swap +
        (search != null ? button('back-library','Back to exercises','btn-secondary') : '') +
        button('close','Done','btn-primary'));
      if (search != null) panel.dataset.search = search;
    }
    $('#cue-lang').value = language;
    $('#cue-lang').onchange = event => {
      language = event.target.value;
      stopAudio();
    };
  }
  function speak() {
    const status = $('#cue-status');
    const label = $('#cue-label');
    language = $('#cue-lang').value;
    if (audio.hasAttribute('src')) {
      stopAudio();
      return;
    }
    status.textContent = 'Preparing spoken form cues…';
    label.textContent = 'Stop audio';
    audio.src = '/workouts/cue/'+speakingId+'/'+language;
    const finish = message => {
      stopAudio();
      label.textContent = 'Hear form';
      status.textContent = message;
    };
    audio.onended = () => finish('');
    audio.play().then(() => {
      status.textContent = language === 'en-IN' ? 'Voice by Bulbul v4' : 'Sarvam Translate · Voice by Bulbul v4';
    })
      .catch(error => { if (error.name !== 'AbortError') finish('Couldn’t play this cue. Try again.'); });
  }

  function makeDraft(moves = [], minutes = 30, name = 'Strength workout', cardio = null) {
    draft = {name, minutes, cardio:cardio && copy(cardio), sessionOnly:!!cardio && !moves.length, training:defaultTraining, calories:null, token:crypto.randomUUID(), moves:moves.map(m=>({...m,on:true})),quick:!moves.length && !cardio};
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
  function cardioFields() {
    if (!draft.cardio) return '';
    return '<div class="card w-stack"><h2>Cardio</h2>'+(draft.cardioOnly ? '' : muted('Included in your minutes trained.'))+
      draft.cardio.intervals.map((block, i) => '<label>'+esc(exercises.get(block.id).name)+' (minutes)'+
        '<input class="field" type="number" data-interval="'+i+'" min="0" max="600" inputmode="numeric" value="'+block.minutes+'"></label>').join('')+
      '<label>Effort<select class="field" id="log-effort">'+Object.keys(cardioOptions[draft.cardio.intervals[0].id].met).map(e =>
        '<option'+(e===draft.cardio.effort ? ' selected' : '')+'>'+e+'</option>').join('')+'</select></label></div>';
  }

  function showLog() {
    draft.cardioOnly = !!draft.cardio && !draft.moves.length && cardioMinutes(draft.cardio) === draft.minutes;
    page('log','Log workout', `
      <h1>${draft.id?'Edit workout':draft.quick?'Quick log':'What did you do?'}</h1>
      <div id="log-voice"></div>
      <label>Session name<input class="field" id="session-name" maxlength="48" value="${esc(draft.name)}"></label>
      <label>Minutes trained${draft.cardioOnly ? ' (your cardio added up)' : ''}<input class="field" id="minutes" type="number" min="1" max="600" inputmode="numeric" value="${draft.minutes}" ${draft.cardioOnly ? 'readonly' : ''}></label>
      ${cardioFields()}
      <section class="card w-energy" aria-label="Workout calories">
        <p id="burn-estimate" role="status"></p>
        <details class="w-gear" ${draft.calories != null ? 'open' : ''}>
          <summary>Adjust estimate or enter watch calories</summary>
          <label ${draft.cardioOnly ? 'hidden' : ''}>Strength training type<select class="field" id="training">
            ${Object.keys(trainingMET).map(type => '<option'+(type === draft.training ? ' selected' : '')+'>'+esc(type)+'</option>').join('')}
          </select></label>
          <label>Watch calories (kcal)<input class="field" id="burn" type="number" min="1" max="5000" inputmode="numeric" placeholder="Optional" value="${draft.calories??''}"></label>
        </details>
      </section>
      <div class="w-stack" ${draft.cardioOnly ? 'hidden' : ''}>
      <div class="w-row"><h2>Exercises</h2><span id="selected-count"></span></div>
      <div id="entries" class="w-stack"></div>
      ${button('add','＋ Add exercise','w-secondary')}
      ${muted(draft.sessionOnly && !draft.moves.length ? 'Your session can be logged without individual exercises.' : 'Only checked exercises will be logged.')}
      </div>
      ${actions(button('submitLog',draft.id?'Update activity':'Save workout','btn-primary'))}
    `, draft.id?'#summary':draft.quick?home:'#review');
    if (draft.quick) mountVoice($('#log-voice'), '3 sets of 10 bench presses, 2 sets of 12 curls, 25 minutes');
    displayRows();
    updateBurn();
  }

  function updateBurn() {
    const output = $('#burn-estimate');
    const kg = draft.weight_kg ?? weight;
    if (draft.calories != null) {
      output.textContent = $('#burn').validity.valid ? draft.calories+' kcal · Watch reading' : 'Enter 1 to 5000 watch calories.';
    } else if (!Number.isInteger(draft.minutes) || draft.minutes < 1 || draft.minutes > 600) {
      output.textContent = 'Enter your minutes trained for an estimate.';
    } else if (draft.id && !entry.training && !draft.cardio && !entry.calories && entry.burned > 0 &&
               entry.minutes === draft.minutes && draft.training === defaultTraining) {
      output.textContent = 'About '+entry.burned+' kcal · Previously estimated';
    } else if (draft.cardio && !validCardioTime()) {
      output.textContent = 'Check the cardio minutes within your total session time.';
    } else if (kg) {
      const cardio = draft.cardio;
      const cardioTime = cardio ? cardioMinutes(cardio) : 0;
      const weightedMinutes = trainingMET[draft.training] * (draft.minutes - cardioTime) + (cardio ? cardio.intervals.reduce(
        (total, block) => total + cardioOptions[block.id].met[cardio.effort] * block.minutes, 0) : 0);
      const kcal = Math.round(weightedMinutes * kg / 60);
      output.textContent = 'About '+kcal+' kcal total · '+draft.minutes+' min · '+(draft.cardioOnly ? cardio.effort+' cardio' : cardioTime ? 'Strength + cardio' : draft.training);
    } else {
      output.textContent = 'Add a weight in Progress for an estimate, or save without calories.';
    }
  }

  function validCardioTime() {
    const minutes = cardioMinutes(draft.cardio);
    return draft.cardio.intervals.every(block => Number.isInteger(block.minutes) && block.minutes >= 0 && block.minutes <= 600) &&
      minutes <= draft.minutes && (!draft.moves.some(m => m.on) || minutes < draft.minutes);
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
      stats(entry.cardio && !entry.moves.length ? [['Minutes',entry.minutes],['Effort',entry.cardio.effort]] : [['Minutes',entry.minutes],['Exercises',entry.moves.length],['Sets',totalSets(entry.moves)]])+
      muted(entry.burned ? Math.round(entry.burned)+' kcal burned · '+(entry.calories?'Entered':'Estimated') : 'Calories not estimated')+
      entry.moves.map(m=>row(m.id,'browse:'+m.id,setInfo(m))).join('')+
      (entry.cardio ? cardioRows(entry.cardio) : '')+
      button('edit','Edit activity','btn-secondary')+'<a class="btn-primary" href="/?day='+entry.day+'#activity">View activity</a>');
  }
  async function saveLog() {
    const moves = draft.moves.filter(m=>m.on).map(({id,sets,reps})=>({id,sets,reps}));
    if (draft.quick && $('#workout-text').value.trim()) throw new Error('Apply your description before saving.');
    if (draft.cardio && !validCardioTime()) throw new Error('Check the cardio minutes within your total session time.');
    const cardioTime = draft.cardio ? cardioMinutes(draft.cardio) : 0;
    if (!moves.length && !cardioTime && (!draft.sessionOnly || draft.moves.length)) throw new Error('Select at least one exercise.');
    if (!draft.name.trim()) throw new Error('Give the workout a name.');
    if (!Number.isInteger(draft.minutes)||draft.minutes<1||draft.minutes>600) throw new Error('Enter 1 to 600 minutes.');
    for(const field of all('#burn, [data-index]:enabled, [data-interval]')) if(!field.reportValidity()) return;
    // Drop activities set to 0 minutes, i.e. skipped on the day.
    const cardio = cardioTime ? {effort:draft.cardio.effort, intervals:draft.cardio.intervals.filter(block => block.minutes > 0)} : null;
    const target = draft.id ? {activity: draft.id} : {day: root.dataset.day};
    const result = await request('log?' + new URLSearchParams(target),{
      name:draft.name,minutes:draft.minutes,training:draft.training,calories:draft.calories,cardio,moves,token:draft.token
    },'Saving…');
    location.replace('/workouts?activity='+result.id);
  }


  root.addEventListener('input', event => {
    const el = event.target;
    if (el.id==='session-name') draft.name=el.value;
    if (el.id==='minutes') draft.minutes = Number(el.value);
    if (el.dataset.interval!=null) {
      draft.cardio.intervals[+el.dataset.interval].minutes = Number(el.value);
      if (draft.cardioOnly) $('#minutes').value = draft.minutes = cardioMinutes(draft.cardio);
    }
    if (el.id==='log-effort') draft.cardio.effort=el.value;
    if (el.id==='burn') draft.calories=el.value?Number(el.value):null;
    if (el.id==='training') draft.training=el.value;
    if (['minutes','burn','training','log-effort'].includes(el.id) || el.dataset.interval!=null) updateBurn();
    if (el.dataset.index!=null) draft.moves[+el.dataset.index][el.dataset.key]=Number(el.value);
    if (el.dataset.tick!=null) {
      draft.moves[+el.dataset.tick].on=el.checked;
      updateCount();
    }
  });

  async function act(action, el) {
    const [cmd, first, second] = action.split(':');
    const id = Number(first);
    switch (cmd) {
      case 'planner': planner();break;
      case 'saved': savedPage();break;
      case 'type': showText(true);break;
      case 'edit-request': planner(planDescription);break;
      case 'cardio': modal('Plan cardio', $('#cardio-settings').innerHTML);break;
      case 'plan-cardio': {
        const minutes = Number($('[name=cardio-time]:checked').value);
        const cardio = {minutes, effort:$('[name=cardio-effort]:checked').value};
        await generate({groups:[], minutes, level:'Beginner', equipment:$('[name=cardio-place]:checked').value, exclude:[], cardio});
        break;
      }
      case 'muscle': muscleSettings(first);break;
      case 'generate': await generate(manualPreferences());break;
      case 'vary': await generate(plan.preferences, (plan.moves.length ? plan.moves : plan.cardio.intervals).map(m=>m.id), planDescription);break;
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
        savedId=id;plan=copy(saved.find(r=>r.id===id).plan);planDescription='';review();break;
      case 'remove':
        if (!confirm('Remove this routine? Logged sessions will be kept.')) break;
        await request('routines/'+id,undefined,'Removing…','DELETE');
        saved.splice(saved.findIndex(r=>r.id===id),1);savedPage();break;
      case 'library': library('browse');break;
      case 'back-library': stopAudio();library('browse',undefined,panel.dataset.search);break;
      case 'detail':
      case 'browse': openGuide(el);break;
      case 'swap': stopAudio();library('replace',id);break;
      case 'replace': plan.moves[Number(second)].id=id;savedId=null;review();break;
      case 'speak': speak();break;
      case 'post':makeDraft(plan.moves,plan.preferences.minutes,plan.name,plan.cardio);break;
      case 'quick':makeDraft();break;
      case 'add':
        if(draft.moves.length>=30)throw new Error('Log up to 30 exercises at once.');
        library('include');break;
      case 'include':
        draft.moves.push({id,sets:3,reps:10,on:true});
        dialog.close();displayRows();$('#entries').lastElementChild.scrollIntoView({block:'center'});break;
      case 'submitLog':await saveLog();break;
      case 'summary':summary();break;
      case 'edit':draft={...entry,cardio:entry.cardio && copy(entry.cardio),training:entry.training || defaultTraining,sessionOnly:!entry.moves.length,moves:entry.moves.map(m=>({...m,on:true}))};showLog();break;
    }
  }
  root.addEventListener('click', event => {
    const el = event.target.closest('[data-do],#w-back');
    if (!el) return;
    if (busy || recording) {event.preventDefault();return;}
    const action = el.dataset.do || el.hash.slice(1);
    if (!action) return;
    event.preventDefault();
    act(action,el).catch(error => {
      const feedback = $('#settings-feedback');
      if (dialog.open && feedback) feedback.textContent = error.message;
      else notice(error.message, true);
    });
  });
  if (entry) summary();
  else if (params.has('saved')) savedPage();
  else if (params.has('quick')) makeDraft();
  else {
    planner();
    if (params.has('library')) library('browse');
  }
})();
