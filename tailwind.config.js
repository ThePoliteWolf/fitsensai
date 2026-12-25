// Tailwind v3 settings for app/static/tailwind.css. Rebuild with scripts/build_css.sh after changing classes.
module.exports = {
  // Every file that can contain a class name: templates, the front-end script, and Python (macro colours etc.).
  content: ['./app/templates/**/*.html', './app/static/*.js', './app/**/*.py'],
  darkMode: 'class',  // theme.js adds/removes the `dark` class on <html>
  theme: {
    extend: {
      fontFamily: { sans: ['"Plus Jakarta Sans"', 'ui-sans-serif', 'system-ui', 'sans-serif'] },
      // The palette lives in app.css (--brand-*). Re-theme the whole site by editing it there.
      colors: {
        brand: Object.fromEntries([50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 950]
          .map((shade) => [shade, `rgb(var(--brand-${shade}) / <alpha-value>)`])),
      },
    },
  },
};
