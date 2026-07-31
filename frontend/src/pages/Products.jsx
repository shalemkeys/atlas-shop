import { useEffect, useState, useRef } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { productApi } from '../api'
import { useCart } from '../context/CartContext'
import styles from './Products.module.css'

export default function Products() {
  const [products, setProducts] = useState([])
  const [categories, setCategories] = useState([])
  const [loading, setLoading] = useState(true)
  const [searchParams, setSearchParams] = useSearchParams()
  const [inputVal, setInputVal] = useState(searchParams.get('q') || '')
  const [suggestions, setSuggestions] = useState([])
  const [showSuggestions, setShowSuggestions] = useState(false)
  const [allProducts, setAllProducts] = useState([]) // for suggestions
  const searchRef = useRef(null)
  const { add } = useCart()

  const activeCategory = searchParams.get('category') || 'all'
  const activeSearch = searchParams.get('q') || ''

  // Sync input when URL q param changes (e.g. from navbar)
  useEffect(() => {
    setInputVal(searchParams.get('q') || '')
  }, [searchParams])

  // Fetch all products once for suggestions
  useEffect(() => {
    productApi.get('').then(r => setAllProducts(r.data)).catch(() => {})
  }, [])

  // Fetch categories
  useEffect(() => {
    productApi.get('/categories').then(r => setCategories(r.data)).catch(() => {})
  }, [])

  // Fetch filtered products when URL params change
  useEffect(() => {
    setLoading(true)
    const params = new URLSearchParams()
    if (activeCategory !== 'all') params.set('category', activeCategory)
    if (activeSearch) params.set('q', activeSearch)
    const qs = params.toString()
    productApi.get(qs ? `?${qs}` : '')
      .then(r => setProducts(r.data))
      .catch(() => setProducts([]))
      .finally(() => setLoading(false))
  }, [activeCategory, activeSearch])

  // Build suggestions from allProducts as user types
  useEffect(() => {
    const q = inputVal.trim().toLowerCase()
    if (!q || q.length < 2) { setSuggestions([]); return }
    const matches = allProducts
      .filter(p => p.name.toLowerCase().includes(q) || p.category.toLowerCase().includes(q))
      .slice(0, 6)
    setSuggestions(matches)
  }, [inputVal, allProducts])

  // Close suggestions on outside click
  useEffect(() => {
    function handler(e) {
      if (searchRef.current && !searchRef.current.contains(e.target)) {
        setShowSuggestions(false)
      }
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [])

  function commitSearch(q) {
    setShowSuggestions(false)
    setInputVal(q)
    const next = new URLSearchParams()
    if (q.trim()) next.set('q', q.trim())
    if (activeCategory !== 'all') next.set('category', activeCategory)
    setSearchParams(next)
  }

  function handleSearchSubmit(e) {
    e.preventDefault()
    commitSearch(inputVal)
  }

  function selectCategory(cat) {
    // When switching category, preserve search but don't mix them incorrectly
    const next = new URLSearchParams()
    if (cat !== 'all') next.set('category', cat)
    if (activeSearch) next.set('q', activeSearch)
    setSearchParams(next)
  }

  function clearSearch() {
    setInputVal('')
    setSuggestions([])
    const next = new URLSearchParams()
    if (activeCategory !== 'all') next.set('category', activeCategory)
    setSearchParams(next)
  }

  return (
    <div className={styles.page}>
      <div className={styles.sidebar}>
        <h3 className={styles.sidebarTitle}>Category</h3>
        <ul className={styles.catList}>
          <li>
            <button
              className={`${styles.catBtn} ${activeCategory === 'all' ? styles.active : ''}`}
              onClick={() => selectCategory('all')}
            >
              All Products
            </button>
          </li>
          {categories.map(c => (
            <li key={c}>
              <button
                className={`${styles.catBtn} ${activeCategory === c ? styles.active : ''}`}
                onClick={() => selectCategory(c)}
              >
                {c.charAt(0).toUpperCase() + c.slice(1)}
              </button>
            </li>
          ))}
        </ul>
      </div>

      <div className={styles.main}>
        <div className={styles.topBar}>
          <h1 className={styles.title}>
            {activeCategory === 'all' ? 'All Products' : activeCategory.charAt(0).toUpperCase() + activeCategory.slice(1)}
            {!loading && <span className={styles.count}>{products.length}</span>}
          </h1>

          <div className={styles.searchWrap} ref={searchRef}>
            <form className={styles.searchForm} onSubmit={handleSearchSubmit}>
              <input
                className={styles.search}
                type="text"
                placeholder="Search products..."
                value={inputVal}
                onChange={e => { setInputVal(e.target.value); setShowSuggestions(true) }}
                onFocus={() => inputVal.length >= 2 && setShowSuggestions(true)}
                autoComplete="off"
              />
              {inputVal && (
                <button type="button" className={styles.clearBtn} onClick={clearSearch}>✕</button>
              )}
            </form>

            {showSuggestions && suggestions.length > 0 && (
              <div className={styles.suggestions}>
                {suggestions.map(p => (
                  <Link
                    key={p.product_id}
                    to={`/products/${p.product_id}`}
                    className={styles.suggestion}
                    onClick={() => setShowSuggestions(false)}
                  >
                    <div className={styles.suggestionImg}>
                      <img src={p.image_url} alt={p.name} />
                    </div>
                    <div className={styles.suggestionInfo}>
                      <span className={styles.suggestionName}>{p.name}</span>
                      <span className={styles.suggestionMeta}>{p.category} · £{(p.price / 100).toFixed(2)}</span>
                    </div>
                  </Link>
                ))}
                <button
                  className={styles.suggestionSearch}
                  onClick={() => commitSearch(inputVal)}
                >
                  Search for "<strong>{inputVal}</strong>"
                </button>
              </div>
            )}
          </div>
        </div>

        {activeSearch && (
          <p className={styles.searchInfo}>
            Results for "<strong>{activeSearch}</strong>"
            <button className={styles.clearSearchLink} onClick={clearSearch}>Clear</button>
          </p>
        )}

        {loading ? (
          <div className={styles.grid}>
            {[...Array(8)].map((_, i) => <div key={i} className={styles.skeleton} />)}
          </div>
        ) : products.length === 0 ? (
          <div className={styles.empty}>
            <p>No products found{activeSearch ? ` for "${activeSearch}"` : ''}.</p>
            {activeSearch && <button className={styles.catBtn} onClick={clearSearch}>Clear search</button>}
          </div>
        ) : (
          <div className={styles.grid}>
            {products.map(p => <ProductCard key={p.product_id} product={p} onAdd={add} />)}
          </div>
        )}
      </div>
    </div>
  )
}

function ProductCard({ product: p, onAdd }) {
  const [added, setAdded] = useState(false)
  const outOfStock = p.stock === 0

  function handleAdd(e) {
    e.preventDefault()
    if (outOfStock) return
    onAdd(p)
    setAdded(true)
    setTimeout(() => setAdded(false), 1500)
  }

  return (
    <Link to={`/products/${p.product_id}`} className={styles.card}>
      <div className={styles.imgWrap}>
        <img src={p.image_url} alt={p.name} loading="lazy" />
        {outOfStock && <div className={styles.outBadge}>Out of stock</div>}
        {p.is_featured && !outOfStock && <div className={styles.featuredBadge}>Featured</div>}
      </div>
      <div className={styles.body}>
        <p className={styles.category}>{p.category}</p>
        <h3 className={styles.name}>{p.name}</h3>
        {p.avg_rating > 0 && (
          <p className={styles.rating}>
            {'★'.repeat(Math.round(p.avg_rating))}{'☆'.repeat(5 - Math.round(p.avg_rating))}
            <span className={styles.ratingCount}>({p.review_count})</span>
          </p>
        )}
        <div className={styles.footer}>
          <span className={styles.price}>£{(p.price / 100).toFixed(2)}</span>
          <button
            className={`${styles.addBtn} ${added ? styles.added : ''}`}
            onClick={handleAdd}
            disabled={outOfStock}
          >
            {added ? '✓' : 'Add'}
          </button>
        </div>
      </div>
    </Link>
  )
}
