// Public demos use fixed examples. They never submit meals or start a recording.
(() => {
  const qty = document.getElementById('qty');
  const minus = document.getElementById('minus');
  const plus = document.getElementById('plus');
  const totals = document.querySelectorAll('.totals b');

  function changePortion(delta) {
    const count = Math.min(10, Math.max(0, Number(qty.value) + delta));
    qty.value = count;
    minus.disabled = count === 0;
    plus.disabled = count === 10;
    // One plate of paneer and one katori of dal stay fixed.
    totals[0].textContent = 344 + 164 + 107 * count;
    document.getElementById('sample-kcal').textContent = totals[0].textContent;
    totals[1].textContent = (43 + 3.5 * count) + ' g';
    totals[2].textContent = (30 + 21 * count) + ' g';
    totals[3].textContent = (24 + count) + ' g';
  }
  minus.onclick = () => changePortion(-1);
  plus.onclick = () => changePortion(1);

  const words = document.getElementById('words');
  const languages = document.querySelectorAll('.langs button');
  for (const button of languages) {
    button.onclick = () => {
      words.lang = button.dataset.code;
      words.textContent = '“' + button.dataset.quote + '”';
      languages.forEach(item => item.setAttribute('aria-pressed', item === button));
    };
  }

  // Only fetch the player and its model when the visitor reaches the workout demo.
  const moduleURL = document.currentScript.dataset.player;
  const canvas = document.getElementById('canvas');
  const status = document.getElementById('status');
  const muscles = document.getElementById('muscles');
  const play = document.getElementById('play');
  const exercises = document.querySelectorAll('[data-slug]');
  let player;
  let generation = 0;
  let visible = false;
  let wantsMotion = !matchMedia('(prefers-reduced-motion: reduce)').matches;

  function updatePlayback() {
    if (!player) return;
    if (visible && !document.hidden && wantsMotion) player.play();
    else player.pause();
    play.textContent = wantsMotion ? 'Pause' : 'Play';
  }

  function unavailable() {
    generation++;
    player?.dispose();
    player = null;
    canvas.classList.add('failed');
    canvas.removeAttribute('aria-busy');
    status.textContent = '3D unavailable. Choose an exercise to retry.';
    play.disabled = true;
  }

  async function select(button) {
    const request = ++generation;
    status.textContent = 'Loading guide…';
    canvas.classList.remove('failed');
    canvas.setAttribute('aria-busy', 'true');
    play.disabled = true;
    exercises.forEach(item => item.setAttribute('aria-pressed', item === button));
    muscles.textContent = button.textContent;
    try {
      const { ExercisePlayer, catalog } = await import(moduleURL);
      if (request !== generation) return;
      const slug = button.dataset.slug;
      const targets = catalog[slug].muscles;
      player ??= new ExercisePlayer(canvas, {
        data: new URL('.', new URL(moduleURL, document.baseURI)).href,
        accent: 0xb53450
      });
      updatePlayback();
      await player.load(slug, 'male', targets.map(muscle => muscle.share));
      if (request !== generation) return;
      canvas.setAttribute('aria-label', 'Interactive 3D ' + button.textContent);
      canvas.removeAttribute('aria-busy');
      muscles.textContent = 'Muscles shown · ' + targets.slice(0, 3).map(muscle => muscle.name).join(', ');
      status.textContent = '';
      play.disabled = false;
      updatePlayback();
    } catch {
      if (request === generation) unavailable();
    }
  }

  canvas.addEventListener('webglcontextlost', unavailable);
  play.onclick = () => {
    wantsMotion = !wantsMotion;
    updatePlayback();
  };
  exercises.forEach(button => button.onclick = () => select(button));
  document.addEventListener('visibilitychange', updatePlayback);
  new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    if (visible && !generation) select(exercises[0]);
    else updatePlayback();
  }).observe(canvas);
})();
