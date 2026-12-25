import axios from 'axios'

// VITE_API_URL should include the /api suffix in deployed environments.
// During local development, Vite proxies /api to Flask (see vite.config.js).
const API_BASE_RAW = import.meta.env.VITE_API_URL || '/api'
const API_BASE = API_BASE_RAW.endsWith('/') ? API_BASE_RAW.slice(0, -1) : API_BASE_RAW


function csrfTokenFor(config) {
  const url = config.url || ''
  return url.includes('/auth/refresh') || url.includes('/auth/logout')
    ? csrfRefreshToken
    : csrfAccessToken
}

let csrfAccessToken = null
let csrfRefreshToken = null

export function setCsrfTokens(payload = {}) {
  csrfAccessToken = payload.csrf_access_token || null
  csrfRefreshToken = payload.csrf_refresh_token || null
}

let refreshPromise = null

const API = axios.create({
  baseURL: API_BASE,
  withCredentials: true,
  headers: { 'Content-Type': 'application/json' },
})

API.interceptors.request.use((config) => {
  const method = (config.method || 'get').toLowerCase()
  if (!['get', 'head', 'options'].includes(method)) {
    const csrfToken = csrfTokenFor(config)
    if (csrfToken) config.headers['X-CSRF-TOKEN'] = csrfToken
  }
  return config
})

API.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config
    const url = original?.url || ''
    const isAuthEndpoint = ['/auth/login', '/auth/signup', '/auth/refresh', '/auth/logout', '/auth/verify-email', '/auth/resend-verification', '/auth/forgot-password', '/auth/reset-password'].some(path => url.includes(path))
    const isSessionProbe = url.includes('/auth/me')
    const shouldRedirect = !isSessionProbe
      && window.location.pathname !== '/login'
      && window.location.pathname !== '/register'

    if (error.response?.status === 401 && original && !original._retry && !isAuthEndpoint) {
      original._retry = true
      const refreshCsrf = csrfRefreshToken
      if (refreshCsrf) {
        try {
          if (!refreshPromise) {
            refreshPromise = axios.post(
              `${API_BASE}/auth/refresh`,
              {},
              {
                withCredentials: true,
                headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': refreshCsrf },
              },
            ).finally(() => { refreshPromise = null })
          }
          const refreshed = await refreshPromise
          setCsrfTokens(refreshed.data)
          return API(original)
        } catch {
          if (shouldRedirect) window.location.assign('/login')
        }
      } else if (shouldRedirect) {
        window.location.assign('/login')
      }
    }
    return Promise.reject(error)
  }
)

export default API
