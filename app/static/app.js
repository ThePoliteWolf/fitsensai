// ---------------------------------------------------------------------------
// FitSensAI front-end. Plain JS, no build step. Sections:
//   1. Draft  - keep what the user typed until a meal is saved
//   2. Composer - chips, Enter to send
//   3. Review sheet - open/close, stepper, live totals
//   4. Errors - never fail silently
//   5. Meals list - starts closed; stays open across a delete
//   6. Meal reaction - the praise/roast banner after "Add to log"
//   7. Info buttons - the small "i" next to a setting shows/hides its explanation
//   8. Voice input - record a meal, Saaras transcribes it
//   9. Listen - the coach reads its meal ideas aloud (Sarvam Translate + Bulbul)
// ---------------------------------------------------------------------------

const $ = (selector, root = document) => root.querySelector(selector);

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
  if (!box.value) box.value = readDraft();
  box.addEventListener('input', () => writeDraft(box.value));
});

// The server sends this event only after a meal was really saved.
document.addEventListener('mealSaved', function (event) {
  clearDraft();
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

// Quantity changed: scale grams and macros by the same ratio.
function scaleRow(input) {
  const previous = parseFloat(input.dataset.prev);
  const next = parseFloat(input.value);
  if (!(previous > 0) || !(next > 0)) return;
  const ratio = next / previous;
  input.closest('[data-item]').querySelectorAll('[data-scale]').forEach(function (el) {
    const value = parseFloat(el.value);
    if (!isNaN(value)) el.value = Math.round(value * ratio * 10) / 10;
  });
  input.dataset.prev = next;
}

// Re-draw the read-only summary (kcal, chips, total) from the real input values.
function refreshReview(form) {
  let total = 0;
  form.querySelectorAll('[data-item]').forEach(function (row) {
    const field = (name) => row.querySelector('[name="' + name + '"]');
    const number = (name) => parseFloat(field(name).value) || 0;
    const bind = (name, text) => { row.querySelector('[data-bind="' + name + '"]').textContent = text; };

    bind('name', field('name').value);
    bind('amount', trim(number('quantity'), 2) + ' ' + field('unit').value + ' \u00b7 ' + trim(number('grams'), 0) + ' g');
    bind('calories', Math.round(number('calories')).toLocaleString());
    ['protein_g', 'carbs_g', 'fat_g'].forEach((name) => bind(name, trim(number(name), 0)));
    total += number('calories');
  });
  $('[data-total]', form).textContent = Math.round(total).toLocaleString();
  $('[data-submit]', form).disabled = !$('[data-item]', form);
}

document.addEventListener('input', function (event) {
  const form = event.target.closest('[data-review]');
  if (!form) return;
  if (event.target.matches('[data-qty]')) scaleRow(event.target);
  refreshReview(form);
});

document.addEventListener('click', function (event) {
  const form = event.target.closest('[data-review]');
  if (!form) return;

  const stepper = event.target.closest('[data-step]');
  if (stepper) {
    const input = $('[data-qty]', stepper.closest('[data-item]'));
    const next = Math.max(0.5, (parseFloat(input.value) || 1) + Number(stepper.dataset.step) * 0.5);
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

// --- Goals page: show only the height unit in use --------------------------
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
  if (event.detail.target.id === 'targets') event.detail.target.scrollIntoView({ behavior: 'smooth', block: 'center' });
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


// --- 8. Voice input --------------------------------------------------------
const recordButton = $('#record-meal');
if (recordButton && navigator.mediaDevices?.getUserMedia && window.MediaRecorder) {
  const mealField = $('#meal-field');
  const recordStatus = $('#record-status');
  const recordLabel = $('#record-label');
  const recordTimer = $('#record-timer');
  const micIcon = $('#record-mic');
  const stopIcon = $('#record-stop');
  const textField = $('#text');
  const macroButton = $('[data-send]', recordButton.form);
  const maxRecordingSeconds = 30;
  let recorder;
  let stream;
  let stopTimer;
  let clockTimer;
  let voiceBusy = false;

  const setVoiceBusy = (busy) => {
    voiceBusy = busy;
    macroButton.disabled = busy;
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
    recordLabel.textContent = recording ? 'Stop & review' : 'Record meal';
  };

  const releaseMicrophone = () => {
    clearTimeout(stopTimer);
    clearInterval(clockTimer);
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
  recordButton.addEventListener('click', async () => {
    if (recorder?.state === 'recording') {
      recordButton.disabled = true;
      recorder.stop();
      return;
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
        recordStatus.textContent = 'Transcribing…';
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
            throw new Error('Shorten your meal description before adding another recording.');
          }
          textField.value = description;
          textField.dispatchEvent(new Event('input', { bubbles: true }));
          recordStatus.textContent = '';
        } catch (error) {
          recordStatus.textContent = error.message || 'Could not transcribe. Try again.';
          return;
        } finally {
          finishVoiceInput();
        }
        textField.form.requestSubmit(macroButton);
      }, { once: true });
      recorder.start();
      recordButton.disabled = false;
      showRecordingControls(true);
      recordStatus.textContent = 'Listening…';
      const startedAt = performance.now();
      const updateClock = () => {
        const elapsed = Math.min(maxRecordingSeconds, Math.floor((performance.now() - startedAt) / 1000));
        recordTimer.textContent = `00:${String(elapsed).padStart(2, '0')} / 00:${maxRecordingSeconds}`;
      };
      updateClock();
      clockTimer = setInterval(updateClock, 250);
      stopTimer = setTimeout(() => {
        if (recorder?.state === 'recording') {
          recordButton.disabled = true;
          recorder.stop();
        }
      }, maxRecordingSeconds * 1000);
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

// --- 9. Listen --------------------------------------------------------------
// Each meal card has data-meal-id. The server speaks catalog meals only, at /coach/listen/<id>?lang=<Sarvam code>.
// One <audio> plays the ideas in turn. The first starts inside the tap, because Safari only lets a tap start sound.
const LISTEN_LANGUAGE_KEY = 'fitsensai-listen-language';
const LISTEN_FAILED = "Couldn't play the meal ideas. Tap Listen to try again.";
let listening = null; // { button, audio } while the meal ideas are being read out

const clipUrl = (id, lang) => `/coach/listen/${encodeURIComponent(id)}?lang=${encodeURIComponent(lang)}`;

function restoreListenLanguage() {
  const select = $('[data-listen-language]');
  let saved = null;
  try { saved = localStorage.getItem(LISTEN_LANGUAGE_KEY); } catch (e) { /* private mode: starts in English */ }
  if (select && [...select.options].some((option) => option.value === saved)) select.value = saved;
}

function stopListening(message = '') {
  const status = $('[data-listen-status]');
  if (status) status.textContent = message;
  if (!listening) return;
  listening.audio.pause();
  listening.audio.removeAttribute('src');
  listening.button.querySelector('[data-listen-label]').textContent = 'Listen';
  listening = null;
}

// The error event says nothing useful, so ask the server why (it answers {"error": "..."}, e.g. the hourly limit).
async function explainClipFailure(url) {
  try { return (await (await fetch(url)).json()).error || LISTEN_FAILED; } catch (e) { return LISTEN_FAILED; }
}

function readMealIdeas(button) {
  const lang = $('[data-listen-language]').value;
  const urls = [...document.querySelectorAll('[data-meal-id]')].map((card) => clipUrl(card.dataset.mealId, lang));
  const status = $('[data-listen-status]');
  const audio = new Audio();
  const session = listening = { button, audio };
  let index = 0;
  const playNext = () => {
    if (index === urls.length) { stopListening(); return; }
    status.textContent = `Getting meal idea ${index + 1} of ${urls.length}…`;
    audio.src = urls[index++];
    audio.play().catch((error) => { // AbortError just means Stop was pressed
      if (listening === session && error.name === 'NotAllowedError') stopListening(LISTEN_FAILED);
    });
  };
  audio.addEventListener('playing', () => { status.textContent = `Playing meal idea ${index} of ${urls.length}`; });
  audio.addEventListener('ended', playNext);
  audio.addEventListener('error', async () => {
    if (listening !== session || !audio.getAttribute('src')) return;
    const message = await explainClipFailure(urls[index - 1]);
    if (listening === session) stopListening(message);
  });
  button.querySelector('[data-listen-label]').textContent = 'Stop';
  playNext();
  // Let the server make the other clips while the first one plays. It keeps them, so each starts straight away.
  urls.slice(1).forEach((url) => fetch(url).catch(() => {}));
}

document.addEventListener('DOMContentLoaded', restoreListenLanguage);
document.addEventListener('htmx:afterSwap', function () {
  if (listening && !listening.button.isConnected) stopListening(); // new meal ideas replaced the old ones
  restoreListenLanguage();
});
document.addEventListener('change', function (event) {
  if (!event.target.matches('[data-listen-language]')) return;
  try { localStorage.setItem(LISTEN_LANGUAGE_KEY, event.target.value); } catch (e) { /* just not remembered */ }
  stopListening();
});
document.addEventListener('click', function (event) {
  const button = event.target.closest('[data-listen]');
  if (!button) return;
  if (listening) stopListening();
  else readMealIdeas(button);
});
