import axios from 'axios'

// In dev: Vite proxies /api/* -> http://localhost:8000
// In prod: set VITE_API_URL to your deployed gateway URL
const API_BASE = import.meta.env.VITE_API_URL || ''

const gateway = axios.create({ baseURL: API_BASE })

// Attach token automatically
gateway.interceptors.request.use(cfg => {
  try {
    const stored = localStorage.getItem('atlas_user')
    if (stored) {
      const { token } = JSON.parse(stored)
      if (token) cfg.headers.Authorization = `Bearer ${token}`
    }
  } catch {}
  return cfg
})

function buildApi(prefix) {
  return {
    get:    (path, cfg)       => gateway.get(prefix + path, cfg),
    post:   (path, data, cfg) => gateway.post(prefix + path, data, cfg),
    put:    (path, data, cfg) => gateway.put(prefix + path, data, cfg),
    patch:  (path, data, cfg) => gateway.patch(prefix + path, data, cfg),
    delete: (path, cfg)       => gateway.delete(prefix + path, cfg),
  }
}

export const userApi    = buildApi('/api/users')
export const productApi = buildApi('/api/products')
export const orderApi   = buildApi('/api')
export const recoApi    = buildApi('/api/recommendations')
export const adminApi   = buildApi('/api/admin')

export function authHeader(token) {
  return { headers: { Authorization: `Bearer ${token}` } }
}
