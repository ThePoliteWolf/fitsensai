// ---------------------------------------------------------------------------
// FitSensAI front-end. Plain JS, no build step. Sections:
//   1. Draft  - keep what the user typed until a meal is saved
//   2. Composer - chips, Enter to send
//   3. Review sheet - open/close, stepper, live totals
//   4. Errors - never fail silently
//   5. Meals list - starts closed; stays open across a delete
//   6. Meal reaction - the praise/roast banner after "Add to log"
//   7. Info buttons - the small "i" next to a setting shows/hides its explanation
//   8. Talk-back - a spoken meal gets a spoken answer in the same language (Sarvam Translate + Bulbul)
//   9. Voice input - record a meal, Saaras transcribes it
// ---------------------------------------------------------------------------

const $ = (selector, root = document) => root.querySelector(selector);

// Only rendered on the first dashboard after account creation. Close before
// navigation so Back from the calculator doesn't reopen a cached dialog.
const welcome = $('#welcome');
if (welcome?.showModal) {
  welcome.addEventListener('click', event => {
    if (event.target === welcome || event.target.closest('a')) welcome.close();
  });
  welcome.showModal();
}

// --- 1. Draft --------------------------------------------------------------
// Survives errors, refreshes, and being bounced to the login page.
const DRAFT_KEY = 'fitsensai-draft';

function readDraft() {
  try { return localStorage.getItem(DRAFT_KEY) || ''; } catch (e) { return ''; }
}
function writeDraft(text) {
  try { localStorage.setItem(DRAFT_KEY, text); } catch (e) { /* private mode: no draft, no problem */ }
}
function clearDraft() {
  try { localStorage.removeItem(DRAFT_KEY); } catch (e) { /* ignore */ }
}

document.addEventListener('DOMContentLoaded', function () {
  const box = $('[data-draft]');
  if (!box) return;
  const editor = $('#meal-editor');
  const type = $('#type-meal');
  function showEditor(open) {
    editor.hidden = !open;
    type.setAttribute('aria-expanded', String(open));
    $('span', type).textContent = box.value ? 'Edit meal' : (open ? 'Hide text' : 'Type meal');
  }
  if (!box.value) box.value = readDraft();
  showEditor(!!box.value);
  type.addEventListener('click', () => {
    // Never hide an existing draft. Recordings append to the visible description.
    showEditor(editor.hidden || !!box.value);
    if (!editor.hidden) box.focus();
  });
  box.addEventListener('input', () => {
    writeDraft(box.value);
    showEditor(true); // also covers a transcript or a food from Your usuals
  });
});

// The server sends this event only after a meal was really saved.
document.addEventListener('mealSaved', function (event) {
  if (!$('#review [name="scan"]')) clearDraft();
  window.location.href = event.detail.url;
});

// --- 2. Composer -----------------------------------------------------------
// Enter sends (Shift+Enter makes a new line).
document.addEventListener('keydown', function (event) {
  const box = event.target;
  if (!box.matches || !box.matches('[data-draft]')) return;
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    box.form.requestSubmit();
  }
});

// "Your usuals" chips append their text to the box.
document.addEventListener('click', function (event) {
  const chip = event.target.closest('[data-chip]');
  if (!chip) return;
  const box = $('[data-draft]');
  box.value = box.value.trim() ? box.value.trim().replace(/[,]+$/, '') + ', ' + chip.dataset.text : chip.dataset.text;
  box.dispatchEvent(new Event('input', { bubbles: true }));  // saves the draft
  box.focus();
});

// --- 3. Review sheet -------------------------------------------------------
const trim = (n, decimals) => String(parseFloat(n.toFixed(decimals)));

function macroGrams(value) {
  if (value > 0 && value < 0.01) return '<0.01';
  return trim(value, value < 1 ? 2 : 1);
}

document.addEventListener('htmx:afterSwap', function (event) {
  if (event.detail.target.id !== 'review-body') return;
  const dialog = $('#review');
  if (!dialog.open) dialog.showModal();
});

document.addEventListener('click', function (event) {
  const dialog = $('#review');
  if (!dialog?.open) return;
  if (event.target.closest('[data-edit-description]')) {
    dialog.close();
    $('[data-draft]').focus();
  } else if (event.target === dialog || event.target.closest('[data-close]')) {
    dialog.close();  // backdrop or Cancel/X
  }
});

const gramUnit = /^(?:g|gm|gms|grams?)$/i;

function portionLabel(quantity, unit, grams) {
  unit = unit.trim();
  const match = unit.match(/^(?:(\d+(?:\.\d+)?)\s*)?(?:g|gm|gms|grams?)$/i);
  if (match) {
    const weight = quantity * Number(match[1] || 1);
    if (weight > 0 && (!grams || Math.abs(weight - grams) < 1e-8)) return trim(weight, 2) + ' g';
  }
  const separator = /^\d/.test(unit) ? ' × ' : ' ';
  return trim(quantity, 2) + separator + unit + (grams ? ' · ' + trim(grams, 2) + ' g' : '');
}

// Quantity changed: scale grams and macros by the same ratio.
function scaleRow(input) {
  const previous = parseFloat(input.dataset.prev);
  const next = parseFloat(input.value);
  if (!(previous > 0) || !(next > 0)) return;
  const row = input.closest('[data-item]');
  const byWeight = gramUnit.test($('[name="unit"]', row).value.trim());
  row.querySelectorAll('[data-scale]').forEach(function (el) {
    if (byWeight && el.name === 'grams') {
      el.value = input.value;
      return;
    }
    const value = parseFloat(el.value);
    if (isNaN(value)) return;
    // Keep the unrounded rate as someone types (e.g. 100 g → 2 → 25 g).
    if (!el.dataset.perUnit) el.dataset.perUnit = String(value / previous);
    el.value = trim(Number(el.dataset.perUnit) * next, 3);
  });
  input.dataset.prev = next;
}

// Re-draw the read-only summary (kcal, chips, total) from the real input values.
function refreshReview(form) {
  let total = 0;
  const macros = { protein_g: 0, carbs_g: 0, fat_g: 0 };
  const keys = Object.keys(macros);
  form.querySelectorAll('[data-item]').forEach(function (row) {
    const field = (name) => row.querySelector('[name="' + name + '"]');
    const number = (name) => parseFloat(field(name).value) || 0;
    const bind = (name, text) => { row.querySelector('[data-bind="' + name + '"]').textContent = text; };

    bind('name', field('name').value);
    bind('amount', portionLabel(number('quantity'), field('unit').value, number('grams')));
    bind('calories', Math.round(number('calories')).toLocaleString());
    keys.forEach((name) => {
      const value = number(name);
      macros[name] += value;
      bind(name, macroGrams(value));
    });
    total += number('calories');
  });
  $('[data-total]', form).textContent = Math.round(total).toLocaleString();
  keys.forEach((name) => {
    $('[data-macro-total="' + name + '"]', form).textContent = macroGrams(macros[name]);
  });
  $('[data-submit]', form).disabled = !$('[data-item]', form);
}

document.addEventListener('input', function (event) {
  const form = event.target.closest('[data-review]');
  if (!form) return;
  if (event.target.matches('[data-scale]')) delete event.target.dataset.perUnit;
  if (event.target.name === 'grams') {
    const row = event.target.closest('[data-item]');
    if (gramUnit.test($('[name="unit"]', row).value.trim())) {
      const quantity = $('[data-qty]', row);
      quantity.value = event.target.value;
      scaleRow(quantity);
    }
  }
  if (event.target.matches('[data-qty]')) scaleRow(event.target);
  refreshReview(form);
});

document.addEventListener('click', function (event) {
  const form = event.target.closest('[data-review]');
  if (!form) return;

  const stepper = event.target.closest('[data-step]');
  if (stepper) {
    const input = $('[data-qty]', stepper.closest('[data-item]'));
    const unit = $('[name="unit"]', stepper.closest('[data-item]')).value;
    const step = gramUnit.test(unit.trim()) || ($('[name="scan"]', form) && unit === 'ml') ? 10 : 0.5;
    const next = Math.max(0.5, (parseFloat(input.value) || 1) + Number(stepper.dataset.step) * step);
    input.value = trim(next, 2);
    input.dispatchEvent(new Event('input', { bubbles: true }));
  }

  if (event.target.closest('[data-remove]')) {
    event.target.closest('[data-item]').remove();
    refreshReview(form);
  }
});

// The "remember" checkbox feeds a hidden 0/1 field so it lines up row-by-row on the server.
document.addEventListener('change', function (event) {
  if (!event.target.matches('[data-remember]')) return;
  event.target.closest('label').querySelector('[name="remember"]').value = event.target.checked ? '1' : '0';
});

// --- 4. Errors -------------------------------------------------------------
function showRequestError(event, message) {
  // A failed /parse has its target inside the (closed) sheet, so show it beside the text box instead.
  const path = event.detail.pathInfo?.requestPath;
  const errorSlots = { '/parse': '#parse-error', '/coach': '#coach-error' };
  const target = errorSlots[path] ? $(errorSlots[path]) : event.detail.target;
  if (!target) return;
  target.innerHTML = '<p role="alert" class="rounded-2xl bg-amber-50 p-3 text-sm text-amber-900 ring-1 ring-amber-600/20 ' +
    'dark:bg-amber-500/10 dark:text-amber-200"></p>';
  target.firstChild.textContent = path === '/coach' ? 'Could not load meal ideas. Try again.' : message;
}
document.addEventListener('htmx:beforeRequest', function (event) {
  const slot = $('#parse-error');
  if (slot && event.detail.pathInfo.requestPath === '/parse') slot.innerHTML = '';
});
document.addEventListener('htmx:responseError', function (event) {
  showRequestError(event, 'Something went wrong on the server. Your text is still here, try again.');
});
document.addEventListener('htmx:sendError', function (event) {
  showRequestError(event, "Can't reach the server. Check your connection. Your text is still here.");
});

// --- Goals page ------------------------------------------------------------
const goalFocus = $('select[name="focus"]');
function updateGoalInputs() {
  const maintain = goalFocus.value === 'maintain';
  const muscle = goalFocus.value === 'muscle';
  const weight = $('[data-goal-weight]');
  weight.hidden = maintain;
  $('input', weight).disabled = maintain;
  $('input', weight).required = !maintain && !muscle;
  $('[data-pace]').hidden = maintain;
  $('[data-muscle-help]').hidden = !muscle;
}
if (goalFocus) {
  goalFocus.addEventListener('change', updateGoalInputs);
  updateGoalInputs();
}
document.addEventListener('change', function (event) {
  if (!event.target.matches('[name="height_unit"]')) return;
  document.querySelectorAll('[data-height-panel]').forEach(function (panel) {
    const active = panel.dataset.heightPanel === event.target.value;
    panel.hidden = !active;
    panel.querySelectorAll('input').forEach((input) => { input.disabled = !active; });  // disabled inputs aren't submitted
  });
});

// Bring freshly calculated goals into view.
document.addEventListener('htmx:afterSwap', function (event) {
  if (event.detail.target.id !== 'targets') return;
  $('#goal-error').replaceChildren();
  $('#calc-error').replaceChildren();
  event.detail.target.scrollIntoView({ behavior: 'smooth', block: 'center' });
});

// --- 5. Meals list ----------------------------------------------------------
// The list starts closed. Deleting a meal reloads the page, so keep it open for that ONE reload;
// otherwise clearing three meals would mean reopening the list three times.
const KEEP_MEALS_OPEN_KEY = 'fitsensai-meals-open-once';

// <form data-confirm="Delete this meal?"> asks first. (The security policy blocks inline onsubmit="" handlers.)
// Plain forms only: htmx forms should use hx-confirm. Must stay above the listener below, which skips cancelled submits.
document.addEventListener('submit', function (event) {
  const question = event.target.dataset && event.target.dataset.confirm;
  if (question && !window.confirm(question)) event.preventDefault();
});

document.addEventListener('submit', function (event) {
  if (event.defaultPrevented) return;  // the person answered "Cancel" to the delete confirmation
  if (!event.target.matches || !event.target.matches('[data-keep-meals-open]')) return;
  try { sessionStorage.setItem(KEEP_MEALS_OPEN_KEY, '1'); } catch (e) { /* ignore: it just starts closed */ }
});

document.addEventListener('DOMContentLoaded', function () {
  let keepOpen = false;
  try {
    keepOpen = sessionStorage.getItem(KEEP_MEALS_OPEN_KEY) === '1';
    sessionStorage.removeItem(KEEP_MEALS_OPEN_KEY);  // one-shot: the next fresh visit starts closed again
  } catch (e) { /* ignore */ }
  const meals = $('#meals');
  if (keepOpen && meals) meals.open = true;
});

// --- 6. Meal reaction -------------------------------------------------------
// Shown once: drop ?saved= from the address so a reload (or Back) doesn't show it again.
document.addEventListener('DOMContentLoaded', function () {
  const url = new URL(window.location.href);
  if (!url.searchParams.has('saved')) return;
  url.searchParams.delete('saved');
  window.history.replaceState(null, '', url.pathname + url.search + url.hash);
});

document.addEventListener('click', function (event) {
  const button = event.target.closest && event.target.closest('[data-dismiss-reaction]');
  if (button) button.closest('[data-reaction]').remove();
});

// --- 7. Info buttons --------------------------------------------------------
// The button names the panel it controls (aria-controls); the panel starts hidden.
document.addEventListener('click', function (event) {
  const button = event.target.closest && event.target.closest('[data-info-toggle]');
  if (!button) return;
  const panel = document.getElementById(button.getAttribute('aria-controls'));
  const open = button.getAttribute('aria-expanded') !== 'true';
  button.setAttribute('aria-expanded', String(open));
  panel.hidden = !open;
});


// --- 8. Talk-back -----------------------------------------------------------
// /transcribe says which language the person spoke. The composer sends it with the meal (data-reply-language), and the
// review sheet comes back with a Hear it button for the server's reply (talk_back.py), which plays as the sheet opens.
// One <audio> is reused because iPhones only let a tap start sound: the Record tap plays a moment of silence on it,
// and that lets the reply, which arrives seconds later with no tap, play too.
const TALK_BACK_KEY = 'fitsensai-talk-back';
const TALK_BACK_FAILED = 'Couldn’t play the reply. Tap Hear it to try again.';
const talkBackAudio = new Audio();
const talkBackToggle = $('[data-talk-back-toggle]');
const replyLanguageField = $('[data-reply-language]');
let activeReply = null;

const talkBackWanted = () => Boolean(talkBackToggle?.checked);
const setTalkBackStatus = (message) => {
  const status = $('[data-talk-back-status]');
  if (status) status.textContent = message;
};

function unlockTalkBack() {
  if (!talkBackWanted()) return;
  talkBackAudio.src = '/static/silence.wav';
  talkBackAudio.play().catch(() => {}); // only the permission matters, not the silence
}

function finishTalkBack(message = '') {
  if (!activeReply) return;
  const { button } = activeReply;
  activeReply = null;
  $('[data-reply-play]', button).hidden = false;
  $('[data-reply-stop]', button).hidden = true;
  setTalkBackStatus(message);
}

function stopTalkBack() {
  talkBackAudio.pause();
  talkBackAudio.removeAttribute('src');
  talkBackAudio.load(); // Cancel a pending media request as well as playback.
  finishTalkBack();
}

function playTalkBack(button) {
  // A tap can stop this attempt even before the first audio arrives.
  const attempt = { button };
  activeReply = attempt;
  $('[data-reply-play]', button).hidden = true;
  $('[data-reply-stop]', button).hidden = false;
  setTalkBackStatus('Preparing your spoken reply…');
  talkBackAudio.src = button.dataset.talkBack;
  talkBackAudio.play().catch((error) => {
    if (activeReply !== attempt || talkBackAudio.error) return; // Media errors are handled below.
    finishTalkBack(error.name === 'NotAllowedError' ? 'Tap Hear it to listen.' : TALK_BACK_FAILED);
  });
}

// The error event says nothing useful, so ask the server why (it answers {"error": "..."}, e.g. the hourly limit).
async function explainTalkBackFailure(url) {
  try { return (await (await fetch(url)).json()).error || TALK_BACK_FAILED; } catch (e) { return TALK_BACK_FAILED; }
}

talkBackAudio.addEventListener('playing', () => {
  if (activeReply && !talkBackAudio.paused) {
    setTalkBackStatus($('[data-talk-back-status]')?.dataset.playing || 'Playing your reply');
  }
});
talkBackAudio.addEventListener('ended', () => {
  if (talkBackAudio.ended) finishTalkBack();
});
talkBackAudio.addEventListener('error', async () => {
  const attempt = activeReply;
  if (!attempt || !talkBackAudio.error) return;
  const message = await explainTalkBackFailure(attempt.button.dataset.talkBack);
  if (activeReply === attempt) finishTalkBack(message);
});

if (talkBackToggle) {
  try { talkBackToggle.checked = localStorage.getItem(TALK_BACK_KEY) !== 'off'; } catch (e) { /* private mode: on */ }
  talkBackToggle.addEventListener('change', () => {
    try { localStorage.setItem(TALK_BACK_KEY, talkBackToggle.checked ? 'on' : 'off'); } catch (e) { /* not remembered */ }
    if (!talkBackToggle.checked) stopTalkBack();
  });
}
// Only a fresh recording gets a transcript label. Typing or adding a saved food
// clears it, even when spoken replies are disabled.
let mealTranscript = '';
$('#text')?.addEventListener('input', (event) => {
  mealTranscript = '';
  if (replyLanguageField) replyLanguageField.value = '';
});
document.addEventListener('htmx:afterSwap', function (event) {
  if (event.detail.target.id !== 'review-body') return;
  if (activeReply) stopTalkBack();
  const title = $('[data-description-title]', event.detail.target);
  if (title && mealTranscript && $('[name="raw_text"]', event.detail.target)?.value === mealTranscript) {
    title.textContent = $('#record-meal').dataset.model + ' transcript';
  }
  const button = $('[data-talk-back]', event.detail.target);
  if (button) playTalkBack(button);
});
document.addEventListener('click', function (event) {
  const button = event.target.closest('[data-talk-back]');
  if (!button) return;
  if (activeReply) stopTalkBack();
  else playTalkBack(button);
});
$('#review')?.addEventListener('close', stopTalkBack);

// --- 9. Voice input --------------------------------------------------------
// Measure the recording locally. Keep the mic out of the speakers and
// only arm the pause timer after sustained sound above the room noise.
function watchSpeechPauses(context, stream, onSpeech, onPause) {
  const analyser = context.createAnalyser();
  analyser.fftSize = 2048;
  if (!analyser.getFloatTimeDomainData) return;
  const samples = new Float32Array(analyser.fftSize);
  const source = context.createMediaStreamSource(stream);
  source.connect(analyser);
  let noiseFloor;
  let speechLevel = 0;
  let activeFrames = 0;
  let heardSpeech = false;
  let quietFrames = 0;
  const frameMs = 50;
  const pauseMs = 2000;

  return setInterval(() => {
    if (context.state !== 'running' || !stream.active) return;
    analyser.getFloatTimeDomainData(samples);
    let energy = 0;
    for (const sample of samples) energy += sample * sample;
    const level = Math.sqrt(energy / samples.length);
    // Follow quieter background levels quickly. Don't raise the threshold
    // during a sentence, or a soft ending could count as a pause.
    if (noiseFloor === undefined) noiseFloor = Math.min(level, 0.004);
    // A steady fan may stay above the absolute floor even between words.
    // Compare against the recent voice level as well, smoothing short spikes.
    const threshold = heardSpeech
      ? Math.max(0.006, noiseFloor * 1.8, speechLevel * 0.12)
      : Math.max(0.006, noiseFloor * 2.5);
    if (level > threshold) {
      quietFrames = 0;
      speechLevel += (level - speechLevel) * 0.15;
      if (!heardSpeech && ++activeFrames >= 3) {
        heardSpeech = true;
        onSpeech();
      }
    } else if (!heardSpeech) {
      activeFrames = Math.max(0, activeFrames - 1);
      noiseFloor += (level - noiseFloor) * (level < noiseFloor ? 0.3 : 0.05);
    } else if (++quietFrames * frameMs >= pauseMs) {
      onPause();
    }
  }, frameMs);
}

const workoutMic = document.querySelector('[data-workout-mic]');
const recordButton = workoutMic || $('#record-meal');
if (recordButton && navigator.mediaDevices?.getUserMedia && window.MediaRecorder) {
  const mealField = workoutMic ? recordButton.form : $('#meal-field');
  const recordStatus = $('#record-status');
  const recordLabel = $('#record-label');
  const recordTimer = $('#record-timer');
  const micIcon = $('#record-mic');
  const stopIcon = $('#record-stop');
  const talkBackSwitch = $('[data-talk-back-switch]');
  const textField = workoutMic ? $('#workout-text') : $('#text');
  const macroButton = $('[data-send]', recordButton.form);
  const maxRecordingSeconds = 30;
  let recorder;
  let stream;
  let stopTimer;
  let clockTimer;
  let pauseTimer;
  let audioContext;
  let voiceBusy = false;

  const setVoiceBusy = (busy) => {
    voiceBusy = busy;
    if (workoutMic) document.dispatchEvent(new CustomEvent('workoutVoice', {detail: busy}));
    macroButton.disabled = busy;
    if (!workoutMic) {
      for (const button of mealField.querySelectorAll('[data-scan-mode]')) button.disabled = busy;
    }
  };

  // Covers pressing Enter in the meal field as well as clicking the macro button.
  recordButton.form.addEventListener('submit', (event) => {
    if (!voiceBusy) return;
    event.preventDefault();
    event.stopImmediatePropagation();
  }, { capture: true });

  const showRecordingControls = (recording) => {
    mealField.toggleAttribute('data-recording', recording);
    recordButton.toggleAttribute('data-recording', recording);
    micIcon.hidden = recording;
    stopIcon.hidden = !recording;
    recordTimer.hidden = !recording;
    if (talkBackSwitch) talkBackSwitch.hidden = recording; // the timer takes its place, so Stop & review doesn't jump to a new line
    const stopLabel = workoutMic?.form.dataset.mode === 'plan' ? 'Stop & create workout' : 'Stop & review';
    recordLabel.textContent = recording ? stopLabel : (workoutMic ? 'Record request' : 'Record meal');
  };

  const stopRecording = () => {
    if (recorder?.state !== 'recording') return;
    recordButton.disabled = true;
    recorder.stop();
  };

  const releaseMicrophone = () => {
    clearTimeout(stopTimer);
    clearInterval(clockTimer);
    clearInterval(pauseTimer);
    audioContext?.close().catch(() => {});
    audioContext = undefined;
    if (stream) stream.getTracks().forEach((track) => track.stop());
    stream = undefined;
    recorder = undefined;
    showRecordingControls(false);
  };

  const finishVoiceInput = () => {
    setVoiceBusy(false);
    recordButton.disabled = false;
  };

  recordButton.disabled = false;
  if (talkBackSwitch) talkBackSwitch.hidden = false; // replies only follow recordings, so the switch only matters here
  recordButton.addEventListener('click', async () => {
    if (recorder?.state === 'recording') {
      stopRecording();
      return;
    }
    // The workout form is shared by Plan and Quick log. Only the latter waits for edits.
    const autoSubmit = !workoutMic || workoutMic.form.dataset.mode === 'plan';
    // Mobile browsers need audio unlocked by the tap, before the permission prompt.
    if (!workoutMic) unlockTalkBack();
    if (autoSubmit) {
      const AudioEngine = window.AudioContext || window.webkitAudioContext;
      if (AudioEngine) {
        try {
          audioContext = new AudioEngine();
          if (audioContext.state === 'suspended') audioContext.resume().catch(() => {});
        } catch { /* Manual stop still works without Web Audio. */ }
      }
    }
    setVoiceBusy(true);
    recordButton.disabled = true;
    recordStatus.textContent = 'Waiting for microphone access…';
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const preferredType = ['audio/mp4', 'audio/webm;codecs=opus', 'audio/webm']
        .find((type) => MediaRecorder.isTypeSupported(type));
      recorder = preferredType ? new MediaRecorder(stream, { mimeType: preferredType }) : new MediaRecorder(stream);
      const chunks = [];
      let recordingFailed = false;
      recorder.addEventListener('dataavailable', (event) => {
        if (event.data.size) chunks.push(event.data);
      });
      recorder.addEventListener('error', () => {
        recordingFailed = true;
        releaseMicrophone();
        finishVoiceInput();
        recordStatus.textContent = 'Recording failed. Check your microphone and try again.';
      }, { once: true });
      recorder.addEventListener('stop', async () => {
        if (recordingFailed) return;
        const blob = new Blob(chunks, { type: recorder.mimeType || chunks[0]?.type });
        releaseMicrophone();
        if (!blob.size) {
          recordStatus.textContent = 'No audio was recorded. Try again.';
          finishVoiceInput();
          return;
        }
        recordButton.disabled = true;
        recordStatus.textContent = 'Transcribing with ' + recordButton.dataset.model + '…';
        const form = new FormData();
        const extension = blob.type.includes('mp4') ? 'm4a' : 'webm';
        form.append('audio', blob, `meal.${extension}`);
        try {
          const response = await fetch('/transcribe', { method: 'POST', body: form });
          if (response.redirected) throw new Error('Sign in again to use voice logging.');
          const result = await response.json().catch(() => ({}));
          if (!response.ok || typeof result.transcript !== 'string') {
            throw new Error(result.error || result.detail || 'Transcription failed. Try recording again.');
          }
          const transcript = result.transcript.trim();
          if (!transcript) throw new Error('I couldn’t hear any words. Try recording again.');
          const description = [textField.value.trim(), transcript].filter(Boolean).join(' ');
          if (description.length > textField.maxLength) {
            throw new Error('Shorten your description before adding another recording.');
          }
          textField.value = description;
          textField.dispatchEvent(new Event('input', { bubbles: true }));
          if (!workoutMic && description === transcript) mealTranscript = transcript;
          if (replyLanguageField) replyLanguageField.value = talkBackWanted() ? (result.reply_language || '') : '';
          recordStatus.textContent = '';
        } catch (error) {
          recordStatus.textContent = error.message || 'Could not transcribe. Try again.';
          return;
        } finally {
          finishVoiceInput();
        }
        if (autoSubmit) textField.form.requestSubmit(macroButton);
        else textField.focus();
      }, { once: true });
      recorder.start();
      recordButton.disabled = false;
      showRecordingControls(true);
      recordStatus.textContent = 'Listening…';
      if (autoSubmit) {
        recordStatus.textContent = `Listening… Tap ${recordLabel.textContent} when you’re done.`;
        if (audioContext) {
          try {
            pauseTimer = watchSpeechPauses(audioContext, stream, () => {
              recordStatus.textContent = workoutMic
                ? 'Listening… Pause for 2 seconds to create your workout.'
                : 'Listening… Pause for 2 seconds to review.';
            }, stopRecording);
            if (pauseTimer && audioContext.state === 'running') {
              recordStatus.textContent = 'Listening… Start speaking when you’re ready.';
            }
          } catch { /* Analyser unavailable. Keep the manual stop hint. */ }
        }
      }
      const startedAt = performance.now();
      const updateClock = () => {
        const elapsed = Math.min(maxRecordingSeconds, Math.floor((performance.now() - startedAt) / 1000));
        recordTimer.textContent = `00:${String(elapsed).padStart(2, '0')} / 00:${maxRecordingSeconds}`;
      };
      updateClock();
      clockTimer = setInterval(updateClock, 250);
      stopTimer = setTimeout(stopRecording, maxRecordingSeconds * 1000);
    } catch (error) {
      releaseMicrophone();
      finishVoiceInput();
      recordStatus.textContent = error.name === 'NotAllowedError'
        ? 'Allow microphone access in your browser, then try again.'
        : 'Could not start the microphone. Check browser permissions and try again.';
    }
  });
} else if (recordButton) {
  recordButton.disabled = true;
  $('#record-status').textContent = 'Audio recording is not supported in this browser.';
}
