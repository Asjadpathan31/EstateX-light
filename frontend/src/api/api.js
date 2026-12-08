import axios from 'axios'

// VITE_API_URL should include the /api suffix in deployed environments.
// During local development, Vite proxies /api to Flask (see vite.config.js).
const API_BASE = (import.meta.env.VITE_API_URL || '/api').replace(/\/+$/, '')

const API = axios.create({
  baseURL: API_BASE,
  headers: { 'Content-Type': 'application/json' },
})

API.interceptors.request.use((config) => {
  const token = localStorage.getItem('token')
  if (token && !config.headers.Authorization) config.headers.Authorization = `Bearer ${token}`
  return config
})

API.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config
    if (error.response?.status === 401 && original && !original._retry) {
      original._retry = true
      const refreshToken = localStorage.getItem('refresh_token')
      if (refreshToken) {
        try {
          const response = await axios.post(`${API_BASE}/auth/refresh`, {}, {
            headers: { Authorization: `Bearer ${refreshToken}` },
          })
          localStorage.setItem('token', response.data.access_token)
          if (response.data.refresh_token) localStorage.setItem('refresh_token', response.data.refresh_token)
          original.headers = original.headers || {}
          original.headers.Authorization = `Bearer ${response.data.access_token}`
          return API(original)
        } catch {
          localStorage.removeItem('token')
          localStorage.removeItem('refresh_token')
          if (window.location.pathname !== '/login') window.location.assign('/login')
        }
      }
    }
    return Promise.reject(error)
  }
)

export default API
