// Keep the selected image local until the user asks for a review.
(() => {
  const sheet = document.querySelector('#scan-sheet');
  const preview = sheet.querySelector('#scan-preview');
  const send = sheet.querySelector('#send-scan');
  const status = sheet.querySelector('#scan-status');
  const error = sheet.querySelector('#scan-error');
  const composer = document.querySelector('#composer');
  let mode;
  let pending;

  function openScan(next) {
    if (composer.classList.contains('htmx-request')) return;
    mode = next;
    sheet.querySelector('#scan-title').textContent = mode === 'meal' ? 'Scan meal' : 'Scan nutrition label';
    sheet.querySelector('#scan-hint').textContent = mode === 'meal'
      ? 'Fit the whole plate in the frame so you can check the estimated portions.'
      : 'Photograph the full nutrition table, including the serving size and column headings.';
    error.textContent = '';
    setBusy();
    sheet.showModal();
  }

  function setBusy(message = '') {
    for (const button of sheet.querySelectorAll('button:not(#close-scan)')) button.disabled = !!message;
    status.textContent = message || 'Tap Review macros to send the photo to Sarvam. FitSensAI saves the meal only after you confirm.';
  }

  function resetPhoto() {
    preview.hidden = true;
    preview.width = preview.height = 0;
    send.hidden = true;
  }

  for (const button of composer.querySelectorAll('[data-scan-mode]')) {
    button.onclick = () => openScan(button.dataset.scanMode);
  }
  sheet.querySelector('#close-scan').onclick = () => sheet.close();
  sheet.addEventListener('close', () => {
    pending?.abort();
    pending = null;
    resetPhoto();
  });

  async function showPhoto(file) {
    if (!file) return;
    const task = new AbortController();
    pending = task;
    resetPhoto();
    error.textContent = '';
    setBusy('Preparing photo…');
    let bitmap;
    try {
      if (file.size > 25 * 1024 * 1024) throw new Error('Choose a photo smaller than 25 MB.');
      bitmap = await createImageBitmap(file);
      if (task.signal.aborted) return;
      const scale = Math.min(1, 1800 / Math.max(bitmap.width, bitmap.height));
      preview.width = Math.round(bitmap.width * scale);
      preview.height = Math.round(bitmap.height * scale);
      const context = preview.getContext('2d');
      context.fillStyle = 'white';
      context.fillRect(0, 0, preview.width, preview.height);
      context.drawImage(bitmap, 0, 0, preview.width, preview.height);
      preview.hidden = false;
      send.hidden = false;
    } catch (problem) {
      if (!task.signal.aborted) error.textContent = problem.name === 'Error'
        ? problem.message : 'Couldn’t open this photo. Try a JPEG or PNG.';
    } finally {
      bitmap?.close();
      if (pending === task) {
        pending = null;
        setBusy();
      }
    }
  }

  for (const [button, picker] of [['#take-photo', '#scan-camera'], ['#pick-photo', '#scan-library']]) {
    const input = sheet.querySelector(picker);
    sheet.querySelector(button).onclick = () => input.click();
    input.onchange = () => {
      const file = input.files[0];
      input.value = '';
      showPhoto(file);
    };
  }

  send.onclick = async () => {
    if (pending || preview.hidden) return;
    const task = new AbortController();
    pending = task;
    error.textContent = '';
    setBusy('Preparing photo…');
    try {
      const image = await new Promise(resolve => preview.toBlob(resolve, 'image/jpeg', 0.88));
      if (!image) throw new Error('Choose another photo and try again.');
      if (task.signal.aborted) return;
      setBusy(mode === 'meal' ? 'Analysing your meal with Sarvam AI…' : 'Reading the label with Sarvam Document AI…');
      const day = composer.elements.day.value;
      const response = await fetch('/scan/' + mode + '?day=' + encodeURIComponent(day), {
        method: 'POST', body: image, signal: task.signal
      });
      if (response.redirected) throw new Error('Sign in again to scan a meal.');
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(data.error || 'Couldn’t scan this photo. Try again or type your meal.');
      }
      const html = await response.text();
      if (task.signal.aborted) return;
      const body = document.querySelector('#review-body');
      body.innerHTML = html;
      htmx.process(body);
      document.querySelector('#parse-error').replaceChildren();
      sheet.close();
      document.querySelector('#review').showModal();
    } catch (problem) {
      if (!task.signal.aborted) error.textContent = problem.name === 'Error'
        ? problem.message : 'Couldn’t reach FitSensAI. Check your connection and try again.';
    } finally {
      if (pending === task) {
        pending = null;
        setBusy();
      }
    }
  };
})();
