import { createContext, useContext, useState } from 'react'
import axios from 'axios'
import { userApi } from '../api'

const AuthContext = createContext(null)

function isTokenExpired(token) {
  try {
    const payload = JSON.parse(atob(token.split('.')[1]))
    return payload.exp && Date.now() / 1000 > payload.exp
  } catch {
    return true
  }
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    try {
      const s = localStorage.getItem('atlas_user')
      if (!s) return null
      const parsed = JSON.parse(s)
      // Clear sessions missing required fields (stale from before JWT fix)
      if (!parsed?.user_id || !parsed?.token) {
        localStorage.removeItem('atlas_user')
        return null
      }
      // Clear expired sessions
      if (isTokenExpired(parsed.token)) {
        localStorage.removeItem('atlas_user')
        return null
      }
      return parsed
    } catch {
      localStorage.removeItem('atlas_user')
      return null
    }
  })

  function _save(data) {
    setUser(data)
    localStorage.setItem('atlas_user', JSON.stringify(data))
  }

  async function login(username, password) {
    const { data } = await userApi.post('/login', { username, password })
    _save(data)
    return data
  }

  async function register(username, password, email, full_name) {
    await userApi.post('/register', { username, password, email, full_name })
    return login(username, password)
  }

  async function loginWithGoogle(code) {
    const { data } = await axios.post('/api/auth/google/callback', { code })
    _save(data)
    return data
  }

  async function refreshProfile() {
    if (!user) return
    const { data } = await userApi.get(`/${user.user_id}`)
    _save({ ...user, ...data })
  }

  function updateLocal(patch) {
    _save({ ...user, ...patch })
  }

  function logout() {
    setUser(null)
    localStorage.removeItem('atlas_user')
  }

  return (
    <AuthContext.Provider value={{ user, login, register, loginWithGoogle, logout, refreshProfile, updateLocal }}>
      {children}
    </AuthContext.Provider>
  )
}

export const useAuth = () => useContext(AuthContext)
