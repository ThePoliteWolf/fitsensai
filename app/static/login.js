(() => {
  const languages = document.querySelector('#languages');
  document.addEventListener('click', event => {
    if (!languages.contains(event.target)) languages.open = false;
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && languages.open) {
      languages.open = false;
      languages.querySelector('summary').focus();
    }
  });

  const examples = document.querySelector('.login-examples');
  const nextExample = examples.querySelector('button');
  nextExample.hidden = false;
  nextExample.addEventListener('click', () => examples.classList.toggle('show-meal'));

  const viewer = document.querySelector('#screen-viewer');
  if (!viewer.showModal) return;

  const links = [...document.querySelectorAll('.preview-link')];
  const image = viewer.querySelector('img');
  let current = 0;
  function show(index) {
    current = (index + links.length) % links.length;
    const link = links[current];
    image.src = link.href;
    image.alt = link.querySelector('img').alt;
    viewer.querySelector('h2').textContent = link.textContent.trim();
    viewer.querySelector('footer span').textContent = (current + 1) + ' / ' + links.length;
  }
  links.forEach((link, index) => {
    link.setAttribute('aria-haspopup', 'dialog');
    link.addEventListener('click', event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      show(index);
      viewer.showModal();
    });
  });
  viewer.addEventListener('click', event => {
    if (event.target === viewer) viewer.close();
    const button = event.target.closest('[data-step]');
    if (button) show(current + Number(button.dataset.step));
  });
  viewer.addEventListener('keydown', event => {
    if (event.key === 'ArrowLeft') show(current - 1);
    if (event.key === 'ArrowRight') show(current + 1);
  });
})();
