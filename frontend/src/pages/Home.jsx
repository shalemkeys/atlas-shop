import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { productApi } from '../api'
import { useCart } from '../context/CartContext'
import styles from './Home.module.css'

export default function Home() {
  const [featured, setFeatured] = useState([])
  const [allProducts, setAllProducts] = useState([])
  const [categories, setCategories] = useState([])
  const [loading, setLoading] = useState(true)
  const { add } = useCart()
  const navigate = useNavigate()

  useEffect(() => {
    Promise.all([
      productApi.get('').catch(() => ({ data: [] })),
      productApi.get('/categories').catch(() => ({ data: [] })),
    ]).then(([prodRes, catRes]) => {
      const products = prodRes.data || []
      setAllProducts(products)
      const feat = products.filter(p => p.is_featured)
      setFeatured(feat.length >= 4 ? feat.slice(0, 4) : products.slice(0, 4))
      setCategories(catRes.data || [])
    }).finally(() => setLoading(false))
  }, [])

  const CATEGORY_ICONS = {
    electronics: '⌨️',
    accessories: '🖱️',
    furniture: '🪑',
    clothing: '👕',
    books: '📚',
    sports: '⚽',
  }

  return (
    <div>
      {/* Hero */}
      <section className={styles.hero}>
        <div className={styles.heroContent}>
          <p className={styles.heroEyebrow}>Free delivery on orders over £50</p>
          <h1 className={styles.heroTitle}>Built for the way<br />you work.</h1>
          <p className={styles.heroSub}>Premium tech accessories, thoughtfully designed for modern professionals.</p>
          <div className={styles.heroCtas}>
            <Link to="/products" className={styles.ctaPrimary}>Shop now</Link>
            <Link to="/products?category=electronics" className={styles.ctaSecondary}>View electronics →</Link>
          </div>
        </div>
        <div className={styles.heroStats}>
          <div className={styles.stat}><span className={styles.statNum}>10k+</span><span className={styles.statLabel}>Products</span></div>
          <div className={styles.statDivider} />
          <div className={styles.stat}><span className={styles.statNum}>4.9★</span><span className={styles.statLabel}>Avg rating</span></div>
          <div className={styles.statDivider} />
          <div className={styles.stat}><span className={styles.statNum}>Free</span><span className={styles.statLabel}>Returns</span></div>
        </div>
      </section>

      {/* Categories */}
      {categories.length > 0 && (
        <section className={styles.section}>
          <div className={styles.sectionInner}>
            <div className={styles.sectionHeader}>
              <h2 className={styles.sectionTitle}>Shop by category</h2>
            </div>
            <div className={styles.catGrid}>
              {categories.map(c => (
                <Link key={c} to={`/products?category=${c}`} className={styles.catCard}>
                  <span className={styles.catEmoji}>{CATEGORY_ICONS[c] || '🛍️'}</span>
                  <span className={styles.catLabel}>{c.charAt(0).toUpperCase() + c.slice(1)}</span>
                  <span className={styles.catArrow}>→</span>
                </Link>
              ))}
            </div>
          </div>
        </section>
      )}

      {/* Featured products */}
      <section className={styles.section}>
        <div className={styles.sectionInner}>
          <div className={styles.sectionHeader}>
            <h2 className={styles.sectionTitle}>Featured products</h2>
            <Link to="/products" className={styles.seeAll}>See all →</Link>
          </div>
          {loading ? (
            <div className={styles.grid}>
              {[...Array(4)].map((_, i) => <div key={i} className={styles.skeleton} />)}
            </div>
          ) : (
            <div className={styles.grid}>
              {featured.map(p => <ProductCard key={p.product_id} product={p} onAdd={add} />)}
            </div>
          )}
        </div>
      </section>

      {/* Value props */}
      <section className={styles.valueProps}>
        <div className={styles.sectionInner}>
          <div className={styles.valueGrid}>
            {[
              { icon: '🚚', title: 'Free delivery', desc: 'On all orders over £50' },
              { icon: '↩️', title: 'Free returns', desc: 'Within 14 days, no questions asked' },
              { icon: '🔒', title: 'Secure checkout', desc: 'Your data is always protected' },
              { icon: '💬', title: '24/7 support', desc: 'We\'re here when you need us' },
            ].map(v => (
              <div key={v.title} className={styles.valueProp}>
                <span className={styles.valueIcon}>{v.icon}</span>
                <div>
                  <p className={styles.valueTitle}>{v.title}</p>
                  <p className={styles.valueDesc}>{v.desc}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* All products preview */}
      {allProducts.length > 4 && (
        <section className={styles.section}>
          <div className={styles.sectionInner}>
            <div className={styles.sectionHeader}>
              <h2 className={styles.sectionTitle}>New arrivals</h2>
              <Link to="/products" className={styles.seeAll}>View all {allProducts.length} products →</Link>
            </div>
            <div className={styles.grid}>
              {allProducts.slice(4, 8).map(p => <ProductCard key={p.product_id} product={p} onAdd={add} />)}
            </div>
          </div>
        </section>
      )}

      {/* Banner CTA */}
      <section className={styles.banner}>
        <div className={styles.bannerInner}>
          <h2>Ready to upgrade your setup?</h2>
          <p>Browse our full range of premium tech accessories.</p>
          <Link to="/products" className={styles.ctaPrimary}>Shop all products</Link>
        </div>
      </section>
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
      <div className={styles.cardImg}>
        <img src={p.image_url} alt={p.name} loading="lazy" />
        {outOfStock && <div className={styles.outBadge}>Out of stock</div>}
        {p.is_featured && !outOfStock && <div className={styles.featBadge}>Featured</div>}
      </div>
      <div className={styles.cardBody}>
        <p className={styles.cardCategory}>{p.category}</p>
        <h3 className={styles.cardName}>{p.name}</h3>
        {p.avg_rating > 0 && (
          <p className={styles.cardRating}>
            {'★'.repeat(Math.round(p.avg_rating))}{'☆'.repeat(5 - Math.round(p.avg_rating))}
            <span> ({p.review_count})</span>
          </p>
        )}
        <div className={styles.cardFooter}>
          <span className={styles.cardPrice}>£{(p.price / 100).toFixed(2)}</span>
          <button
            className={`${styles.addBtn} ${added ? styles.added : ''}`}
            onClick={handleAdd}
            disabled={outOfStock}
          >
            {added ? '✓ Added' : outOfStock ? 'Out of stock' : 'Add to bag'}
          </button>
        </div>
      </div>
    </Link>
  )
}
