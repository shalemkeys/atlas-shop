import { useEffect, useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { productApi, recoApi, userApi } from '../api'
import { useCart } from '../context/CartContext'
import { useAuth } from '../context/AuthContext'
import { authHeader } from '../api'
import styles from './ProductDetail.module.css'

export default function ProductDetail() {
  const { id } = useParams()
  const [product, setProduct] = useState(null)
  const [recos, setRecos] = useState([])
  const [added, setAdded] = useState(false)
  const [qty, setQty] = useState(1)
  const [wishlisted, setWishlisted] = useState(false)
  const [reviewForm, setReviewForm] = useState({ rating: 5, title: '', body: '' })
  const [reviews, setReviews] = useState([])
  const [submittingReview, setSubmittingReview] = useState(false)
  const { add } = useCart()
  const { user } = useAuth()

  useEffect(() => {
    productApi.get(`/${id}`).then(r => setProduct(r.data))
    productApi.get(`/${id}/reviews`).then(r => setReviews(r.data)).catch(() => {})
    if (user) {
      recoApi.get(`/${user.user_id}`)
        .then(r => {
          const ids = r.data.recommendations?.map(x => x.product_id) || []
          return Promise.all(ids.slice(0, 3).map(pid => productApi.get(`/${pid}`)))
        })
        .then(results => setRecos(results.map(r => r.data)))
        .catch(() => {})
      userApi.get(`/${user.user_id}/wishlist`, authHeader(user.token))
        .then(r => setWishlisted(r.data.some(i => i.product_id === id)))
        .catch(() => {})
    }
  }, [id, user])

  if (!product) return <div className={styles.loading}>Loading...</div>

  async function toggleWishlist() {
    if (!user) return
    if (wishlisted) {
      await userApi.delete(`/${user.user_id}/wishlist/${id}`, authHeader(user.token))
      setWishlisted(false)
    } else {
      await userApi.post(`/${user.user_id}/wishlist/${id}`, {}, authHeader(user.token))
      setWishlisted(true)
    }
  }

  async function submitReview(e) {
    e.preventDefault()
    if (!user) return
    setSubmittingReview(true)
    try {
      await productApi.post(`/${id}/reviews`, { ...reviewForm, username: user.username }, authHeader(user.token))
      const r = await productApi.get(`/${id}/reviews`)
      setReviews(r.data)
      setReviewForm({ rating: 5, title: '', body: '' })
    } finally {
      setSubmittingReview(false)
    }
  }

  function handleAdd() {
    for (let i = 0; i < qty; i++) add(product)
    setAdded(true)
    setTimeout(() => setAdded(false), 1500)
  }

  const outOfStock = product.stock === 0

  return (
    <div className={styles.page}>
      <div className={styles.breadcrumb}>
        <Link to="/products">Store</Link> / {product.name}
      </div>

      <div className={styles.detail}>
        <div className={styles.imgWrap}>
          <img src={product.image_url} alt={product.name} />
        </div>

        <div className={styles.info}>
          <p className={styles.category}>{product.category}</p>
          <h1 className={styles.name}>{product.name}</h1>
          <p className={styles.price}>£{(product.price / 100).toFixed(2)}</p>
          <p className={styles.description}>{product.description}</p>

          <div className={styles.stock}>
            {outOfStock
              ? <span className={styles.outOfStock}>Out of stock</span>
              : product.stock < 5
                ? <span className={styles.lowStock}>Only {product.stock} left</span>
                : <span className={styles.inStock}>In stock</span>
            }
          </div>

          {!outOfStock && (
            <div className={styles.qtyRow}>
              <button className={styles.qtyBtn} onClick={() => setQty(q => Math.max(1, q - 1))}>−</button>
              <span className={styles.qtyVal}>{qty}</span>
              <button className={styles.qtyBtn} onClick={() => setQty(q => Math.min(product.stock, q + 1))}>+</button>
            </div>
          )}

          <button
            className={`${styles.addBtn} ${added ? styles.added : ''}`}
            onClick={handleAdd}
            disabled={outOfStock}
          >
            {added ? '✓ Added to bag' : 'Add to bag'}
          </button>

          {user && (
            <button className={`${styles.wishlistBtn} ${wishlisted ? styles.wishlisted : ''}`} onClick={toggleWishlist}>
              {wishlisted ? '♥ Saved to wishlist' : '♡ Save to wishlist'}
            </button>
          )}
        </div>
      </div>

      {/* Reviews */}
      <div className={styles.reviews}>
        <h2 className={styles.reviewsTitle}>Customer reviews</h2>
        {reviews.length === 0 ? (
          <p className={styles.noReviews}>No reviews yet. Be the first!</p>
        ) : (
          <div className={styles.reviewList}>
            {reviews.map(r => (
              <div key={r.review_id} className={styles.review}>
                <div className={styles.reviewHeader}>
                  <span className={styles.reviewStars}>{'★'.repeat(r.rating)}{'☆'.repeat(5 - r.rating)}</span>
                  <span className={styles.reviewUser}>{r.username}</span>
                  <span className={styles.reviewDate}>{new Date(r.created_at).toLocaleDateString('en-GB')}</span>
                </div>
                {r.title && <p className={styles.reviewTitle}>{r.title}</p>}
                {r.body && <p className={styles.reviewBody}>{r.body}</p>}
              </div>
            ))}
          </div>
        )}

        {user && (
          <form className={styles.reviewForm} onSubmit={submitReview}>
            <h3 className={styles.reviewFormTitle}>Write a review</h3>
            <div className={styles.ratingPicker}>
              {[1,2,3,4,5].map(n => (
                <button key={n} type="button"
                  className={`${styles.starBtn} ${n <= reviewForm.rating ? styles.starOn : ''}`}
                  onClick={() => setReviewForm(f => ({ ...f, rating: n }))}
                >★</button>
              ))}
            </div>
            <input className={styles.reviewInput} placeholder="Title (optional)" value={reviewForm.title} onChange={e => setReviewForm(f => ({ ...f, title: e.target.value }))} />
            <textarea className={styles.reviewTextarea} placeholder="Share your thoughts..." rows={3} value={reviewForm.body} onChange={e => setReviewForm(f => ({ ...f, body: e.target.value }))} />
            <button className={styles.reviewSubmit} type="submit" disabled={submittingReview}>
              {submittingReview ? 'Submitting...' : 'Submit review'}
            </button>
          </form>
        )}
      </div>

      {recos.length > 0 && (
        <div className={styles.recos}>
          <h2 className={styles.recosTitle}>You might also like</h2>
          <div className={styles.recosGrid}>
            {recos.map(p => (
              <Link key={p.product_id} to={`/products/${p.product_id}`} className={styles.recoCard}>
                <img src={p.image_url} alt={p.name} />
                <p className={styles.recoName}>{p.name}</p>
                <p className={styles.recoPrice}>£{(p.price / 100).toFixed(2)}</p>
              </Link>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
