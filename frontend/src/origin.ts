export function apiOrigin(configured: string | undefined, local = import.meta.env.DEV) {
  if (!configured) return local ? 'http://127.0.0.1:8000' : ''
  const url = new URL(configured)
  const loopback = ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname)
  if (
    (url.protocol !== 'https:' && !(loopback && url.protocol === 'http:')) ||
    url.username ||
    url.password ||
    url.pathname !== '/' ||
    url.search ||
    url.hash
  ) {
    throw new Error('Invalid public API origin')
  }
  return url.origin
}
