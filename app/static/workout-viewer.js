// The viewer only exists while an exercise guide is open. Both the library and
// guided sessions replace their DOM between exercises, so disconnect owns cleanup.
(() => {
  'use strict';
  const moduleURL = document.currentScript.dataset.player;
  const dataURL = new URL('.', new URL(moduleURL, document.baseURI)).href;
  let body = 'male';
  let speed = '1';

  class MotionGuide extends HTMLElement {
    connectedCallback() {
      this.button = this.querySelector('.motion-toggle');
      this.message = this.querySelector('.motion-message');
      this.fallback = this.querySelector('.motion-fallback');
      this.view = this.querySelector('.motion-view');
      this.button.hidden = false;
      this.button.onclick = () => this.active ? this.close() : this.open();
    }

    disconnectedCallback() {
      this.close();
    }

    close(message = '') {
      this.active = null;
      clearTimeout(this.timeout);
      this.events?.abort();
      this.player?.dispose();
      this.player = null;
      this.view.replaceChildren();
      this.view.hidden = true;
      this.fallback.hidden = false;
      this.message.textContent = message;
      this.button.textContent = message ? 'Retry 3D' : 'View in 3D';
      this.button.setAttribute('aria-expanded', 'false');
    }

    async open() {
      // A slow import or previous body selection must never replace a newer view.
      this.close();
      const request = this.active = {};
      this.events = new AbortController();
      const fail = () => {
        if (this.active === request) this.close('3D unavailable. You can still use the guide below.');
      };
      this.button.textContent = 'Cancel 3D';
      this.button.setAttribute('aria-expanded', 'true');
      this.fallback.querySelector('video')?.pause();
      this.message.textContent = 'Loading 3D movement…';
      this.timeout = setTimeout(fail, 30000);
      try {
        const { ExercisePlayer, catalog } = await import(moduleURL);
        if (this.active !== request) return;
        const slug = this.dataset.slug;
        const { muscles, mistakes } = catalog[slug];
        this.view.append(document.getElementById('motion-controls').content.cloneNode(true));
        const find = cls => this.view.querySelector('.motion-' + cls);
        const canvas = document.createElement('canvas');
        canvas.setAttribute('role', 'img');
        canvas.setAttribute('aria-label', this.dataset.name + ' · 3D movement');
        canvas.addEventListener('webglcontextlost', fail, {signal:this.events.signal});
        find('surface').append(canvas);
        const highlight = find('muscle');
        const player = this.player = new ExercisePlayer(canvas, {
          data:dataURL, accent:0xb53450,
          onMuscle: index => {
            if (highlight.disabled) return;
            highlight.value = String(index);
            player.select(index);
          }
        });
        if (matchMedia('(prefers-reduced-motion: reduce)').matches) player.pause();
        player.speed = Number(speed);
        await player.load(slug, body, muscles.map(m => m.share));
        if (this.active !== request) return;
        clearTimeout(this.timeout);
        this.fallback.hidden = true;
        this.view.hidden = false;
        this.button.textContent = 'Close 3D';
        this.message.textContent = '';

        const play = find('play');
        const updatePlay = () => { play.textContent = player.playing ? 'Pause' : 'Play'; };
        play.onclick = () => {
          if (player.playing) player.pause();
          else player.play();
          updatePlay();
        };
        updatePlay();
        document.addEventListener('visibilitychange', () => {
          if (document.hidden) {
            player.pause();
            updatePlay();
          }
        }, {signal:this.events.signal});
        find('speed').value = speed;
        find('speed').onchange = event => {
          speed = event.target.value;
          player.speed = Number(speed);
        };
        find('model').value = body;
        find('model').onchange = event => {
          body = event.target.value;
          this.open();
        };
        muscles.forEach((m,i) => highlight.add(new Option(m.name, String(i+1))));
        highlight.onchange = () => player.select(Number(highlight.value));

        const form = find('form');
        const warning = find('warning');
        const compare = find('compare');
        mistakes.forEach(m => form.add(new Option(m.label, m.id)));
        form.parentElement.hidden = !mistakes.length;
        let wrong = false;
        const show = mistakeMode => {
          const mistake = mistakes.find(m => m.id === form.value);
          wrong = Boolean(mistake && mistakeMode);
          player.compare(mistake || null, wrong);
          highlight.disabled = Boolean(mistake);
          warning.hidden = !mistake;
          find('caption').textContent = wrong ? 'Common mistake · ' + mistake.label :
            mistake ? 'Correct form' : 'Drag to rotate · Pinch to zoom';
          find('caption').classList.toggle('is-wrong', wrong);
          canvas.setAttribute('aria-label', this.dataset.name + (wrong ? ' · Mistake · ' + mistake.label : ' · Correct form'));
          if (!mistake) return;
          warning.classList.toggle('is-wrong', wrong);
          warning.querySelector('strong').textContent = wrong ? 'Mistake · ' + mistake.label : 'Correct form';
          compare.textContent = wrong ? 'Show correct form' : 'Show mistake';
        };
        form.onchange = () => show(true);
        compare.onclick = () => show(!wrong);
      } catch {
        fail();
      }
    }
  }

  customElements.define('fit-motion', MotionGuide);
})();
