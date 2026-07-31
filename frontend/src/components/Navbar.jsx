import { Link, useNavigate } from 'react-router-dom'
import { useState, useEffect, useRef } from 'react'
import { useAuth } from '../context/AuthContext'
import { useCart } from '../context/CartContext'
import { productApi } from '../api'
import styles from './Navbar.module.css'

export default function Navbar() {
  const { user, logout } = useAuth()
  const { count } = useCart()
  const navigate = useNavigate()
  const [search, setSearch] = useState('')
  const [suggestions, setSuggestions] = useState([])
  const [showSuggestions, setShowSuggestions] = useState(false)
  const [allProducts, setAllProducts] = useState([])
  const [menuOpen, setMenuOpen] = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)
  const dropdownRef = useRef(null)
  const searchRef = useRef(null)

  // Load all products once for suggestions
  useEffect(() => {
    productApi.get('').then(r => setAllProducts(r.data)).catch(() => {})
  }, [])

  // Build suggestions as user types
  useEffect(() => {
    const q = search.trim().toLowerCase()
    if (!q || q.length < 2) { setSuggestions([]); return }
    const matches = allProducts
      .filter(p => p.name.toLowerCase().includes(q) || p.category.toLowerCase().includes(q))
      .slice(0, 6)
    setSuggestions(matches)
  }, [search, allProducts])

  // Close dropdown on outside click
  useEffect(() => {
    function handler(e) {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target)) setMenuOpen(false)
      if (searchRef.current && !searchRef.current.contains(e.target)) setShowSuggestions(false)
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [])

  function handleSearch(e) {
    e.preventDefault()
    if (!search.trim()) return
    setShowSuggestions(false)
    navigate(`/products?q=${encodeURIComponent(search.trim())}`)
    setSearch('')
    setMobileOpen(false)
  }

  function selectSuggestion(product) {
    setShowSuggestions(false)
    setSearch('')
    navigate(`/products/${product.product_id}`)
  }

  return (
    <nav className={styles.nav}>
      <div className={styles.inner}>
        <Link to="/" className={styles.brand}>Atlas<span>Shop</span></Link>

        <div className={styles.searchWrap} ref={searchRef}>
          <form className={styles.searchForm} onSubmit={handleSearch}>
            <input
              className={styles.searchInput}
              type="text"
              placeholder="Search products..."
              value={search}
              onChange={e => { setSearch(e.target.value); setShowSuggestions(true) }}
              onFocus={() => search.length >= 2 && setShowSuggestions(true)}
              autoComplete="off"
            />
            <button type="submit" className={styles.searchBtn} aria-label="Search">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <circle cx="11" cy="11" r="8"/><path d="m21 21-4.35-4.35"/>
              </svg>
            </button>
          </form>

          {showSuggestions && suggestions.length > 0 && (
            <div className={styles.suggestions}>
              {suggestions.map(p => (
                <button
                  key={p.product_id}
                  className={styles.suggestion}
                  onClick={() => selectSuggestion(p)}
                >
                  <div className={styles.suggestionImg}>
                    <img src={p.image_url} alt={p.name} />
                  </div>
                  <div className={styles.suggestionInfo}>
                    <span className={styles.suggestionName}>{p.name}</span>
                    <span className={styles.suggestionMeta}>{p.category} · £{(p.price / 100).toFixed(2)}</span>
                  </div>
                </button>
              ))}
              <button className={styles.suggestionAll} onClick={handleSearch}>
                See all results for "<strong>{search}</strong>"
              </button>
            </div>
          )}
        </div>

        <div className={styles.actions}>
          {user && (
            <Link to="/wishlist" className={styles.iconBtn} title="Wishlist">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
                <path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"/>
              </svg>
            </Link>
          )}

          <Link to="/cart" className={styles.iconBtn} title="Cart">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
              <path d="M6 2L3 6v14a2 2 0 002 2h14a2 2 0 002-2V6l-3-4z"/>
              <line x1="3" y1="6" x2="21" y2="6"/>
              <path d="M16 10a4 4 0 01-8 0"/>
            </svg>
            {count > 0 && <span className={styles.badge}>{count}</span>}
          </Link>

          {user ? (
            <div className={styles.userMenu} ref={dropdownRef}>
              <button className={styles.avatarBtn} onClick={() => setMenuOpen(o => !o)} aria-label="Account menu">
                {user.avatar_url
                  ? <img src={user.avatar_url} className={styles.avatarImg} alt="" />
                  : <div className={styles.avatarCircle}>{user.username?.[0]?.toUpperCase()}</div>
                }
              </button>
              {menuOpen && (
                <div className={styles.dropdown}>
                  <div className={styles.dropdownHeader}>
                    <p className={styles.dropdownName}>{user.full_name || user.username}</p>
                    <p className={styles.dropdownEmail}>{user.email}</p>
                  </div>
                  <Link to="/profile" className={styles.dropdownItem} onClick={() => setMenuOpen(false)}>Your account</Link>
                  <Link to="/orders" className={styles.dropdownItem} onClick={() => setMenuOpen(false)}>Your orders</Link>
                  <Link to="/wishlist" className={styles.dropdownItem} onClick={() => setMenuOpen(false)}>Wishlist</Link>
                  {user.is_admin && <Link to="/admin" className={styles.dropdownItem} onClick={() => setMenuOpen(false)}>Admin dashboard</Link>}
                  <div className={styles.dropdownDivider} />
                  <button className={styles.dropdownSignOut} onClick={() => { logout(); setMenuOpen(false); navigate('/') }}>Sign out</button>
                </div>
              )}
            </div>
          ) : (
            <Link to="/login" className={styles.signInBtn}>Sign in</Link>
          )}

          <button className={styles.hamburger} onClick={() => setMobileOpen(o => !o)} aria-label="Menu">
            <span /><span /><span />
          </button>
        </div>
      </div>

      {mobileOpen && (
        <div className={styles.mobileMenu}>
          <form className={styles.mobileSearch} onSubmit={handleSearch}>
            <input
              className={styles.searchInput}
              type="text"
              placeholder="Search products..."
              value={search}
              onChange={e => setSearch(e.target.value)}
              autoFocus
            />
          </form>
          <Link to="/products" className={styles.mobileLink} onClick={() => setMobileOpen(false)}>Products</Link>
          <Link to="/cart" className={styles.mobileLink} onClick={() => setMobileOpen(false)}>Cart {count > 0 && `(${count})`}</Link>
          {user ? (
            <>
              <Link to="/orders" className={styles.mobileLink} onClick={() => setMobileOpen(false)}>Orders</Link>
              <Link to="/profile" className={styles.mobileLink} onClick={() => setMobileOpen(false)}>Account</Link>
              {user.is_admin && <Link to="/admin" className={styles.mobileLink} onClick={() => setMobileOpen(false)}>Admin</Link>}
              <button className={styles.mobileSignOut} onClick={() => { logout(); setMobileOpen(false); navigate('/') }}>Sign out</button>
            </>
          ) : (
            <Link to="/login" className={styles.mobileLink} onClick={() => setMobileOpen(false)}>Sign in</Link>
          )}
        </div>
      )}
    </nav>
  )
}
