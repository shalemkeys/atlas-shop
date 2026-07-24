import { Link } from 'react-router-dom'

export default function NotFound() {
  return (
    <div style={{ textAlign: 'center', padding: '8rem 2rem' }}>
      <p style={{ fontSize: '5rem', fontWeight: 700, color: 'var(--border)', letterSpacing: '-4px' }}>404</p>
      <h1 style={{ fontSize: '1.5rem', fontWeight: 700, marginBottom: '0.5rem' }}>Page not found</h1>
      <p style={{ color: 'var(--text2)', marginBottom: '2rem' }}>The page you're looking for doesn't exist.</p>
      <Link to="/" style={{ background: 'var(--accent)', color: '#fff', padding: '0.75rem 1.8rem', borderRadius: '980px', textDecoration: 'none', fontSize: '0.95rem' }}>
        Back to home
      </Link>
    </div>
  )
}
