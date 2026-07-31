import { useState } from 'react'
import { useNavigate, useLocation, Link } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import styles from './Login.module.css'

const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID || ''

export default function Login() {
  const [mode, setMode] = useState('login')
  const [form, setForm] = useState({ username: '', password: '', email: '', full_name: '' })
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const { login, register } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()

  // Redirect back to where user came from, or home
  const from = location.state?.from || '/'

  function set(field) {
    return e => setForm(f => ({ ...f, [field]: e.target.value }))
  }

  async function submit(e) {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      if (mode === 'login') {
        await login(form.username, form.password)
      } else {
        if (form.password.length < 8) {
          setError('Password must be at least 8 characters')
          setLoading(false)
          return
        }
        await register(form.username, form.password, form.email, form.full_name)
      }
      navigate(from, { replace: true })
    } catch (err) {
      setError(err.response?.data?.detail || 'Something went wrong. Please try again.')
    } finally {
      setLoading(false)
    }
  }

  function googleLogin() {
    const params = new URLSearchParams({
      client_id: GOOGLE_CLIENT_ID,
      redirect_uri: `${window.location.origin}/auth/callback`,
      response_type: 'code',
      scope: 'openid email profile',
      access_type: 'offline',
    })
    window.location.href = `https://accounts.google.com/o/oauth2/v2/auth?${params}`
  }

  return (
    <div className={styles.page}>
      <div className={styles.card}>
        <Link to="/" className={styles.logo}>Atlas<span>Shop</span></Link>
        <h1 className={styles.title}>{mode === 'login' ? 'Sign in' : 'Create account'}</h1>
        <p className={styles.sub}>
          {mode === 'login' ? 'Welcome back.' : 'Join Atlas Shop today.'}
        </p>

        {GOOGLE_CLIENT_ID && (
          <>
            <button className={styles.googleBtn} onClick={googleLogin} type="button">
              <svg width="18" height="18" viewBox="0 0 24 24">
                <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"/>
                <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"/>
                <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"/>
                <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"/>
              </svg>
              Continue with Google
            </button>
            <div className={styles.divider}><span>or</span></div>
          </>
        )}

        <form onSubmit={submit} className={styles.form}>
          {mode === 'register' && (
            <>
              <div className={styles.formGroup}>
                <label>Full name</label>
                <input className={styles.input} placeholder="Alice Smith" value={form.full_name} onChange={set('full_name')} required />
              </div>
              <div className={styles.formGroup}>
                <label>Email</label>
                <input className={styles.input} type="email" placeholder="alice@example.com" value={form.email} onChange={set('email')} required />
              </div>
            </>
          )}
          <div className={styles.formGroup}>
            <label>Username</label>
            <input className={styles.input} placeholder="alice" value={form.username} onChange={set('username')} required autoFocus />
          </div>
          <div className={styles.formGroup}>
            <label>Password</label>
            <input className={styles.input} type="password" placeholder="••••••••" value={form.password} onChange={set('password')} required />
            {mode === 'register' && <p className={styles.hint}>At least 8 characters</p>}
          </div>
          {error && <p className={styles.error}>{error}</p>}
          <button className={styles.submitBtn} type="submit" disabled={loading}>
            {loading ? 'Please wait...' : mode === 'login' ? 'Sign in' : 'Create account'}
          </button>
        </form>

        <p className={styles.toggle}>
          {mode === 'login' ? "Don't have an account? " : 'Already have an account? '}
          <button className={styles.toggleBtn} onClick={() => { setMode(m => m === 'login' ? 'register' : 'login'); setError('') }}>
            {mode === 'login' ? 'Register' : 'Sign in'}
          </button>
        </p>

        {mode === 'login' && (
          <p className={styles.demo}>Demo: <code>alice</code> / <code>password123</code></p>
        )}
      </div>
    </div>
  )
}
