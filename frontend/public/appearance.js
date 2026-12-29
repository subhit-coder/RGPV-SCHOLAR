// Apply the saved palette before first paint, even if the main bundle is still loading.
(() => {
  let theme
  try {
    theme = localStorage.getItem('scholar-theme')
  } catch {
    // Storage can be blocked by the browser.
  }
  if (theme !== 'dark' && theme !== 'light') {
    theme = matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
  }
  document.documentElement.dataset.theme = theme
})()
