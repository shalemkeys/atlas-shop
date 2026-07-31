import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { userApi, productApi } from '../api'
import { useAuth } from '../context/AuthContext'
import { useCart } from '../context/CartContext'
import { authHeader } from '../api'
import styles from './Wishlist.module.css'

export default function Wishlist() {
  const { user } = useAuth()
  const { add } = useCart()
  const navigate = useNavigate()
  const [products, setProducts] = useState([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    if (!user) { navigate('/login'); return }
    load()
  }, [user])

  async function load() {
    const { data } = await userApi.get(`/${user.user_id}/wishlist`, authHeader(user.token))
    const details = await Promise.all(
      data.map(item => productApi.get(`/${item.product_id}`).then(r => r.data).catch(() => null))
    )
    setProducts(details.filter(Boolean))
    setLoading(false)
  }

  async function remove(product_id) {
    await userApi.delete(`/${user.user_id}/wishlist/${product_id}`, authHeader(user.token))
    setProducts(p => p.filter(x => x.product_id !== product_id))
  }

  if (loading) return <div className={styles.loading}>Loading...</div>

  return (
    <div className={styles.page}>
      <h1 className={styles.title}>Wishlist <span className={styles.count}>{products.length}</span></h1>

      {products.length === 0 ? (
        <div className={styles.empty}>
          <div className={styles.emptyIcon}>♡</div>
          <h2>Your wishlist is empty</h2>
          <p>Save items you love and come back to them later.</p>
          <Link to="/products" className={styles.shopBtn}>Browse products</Link>
        </div>
      ) : (
        <div className={styles.grid}>
          {products.map(p => (
            <div key={p.product_id} className={styles.card}>
              <Link to={`/products/${p.product_id}`} className={styles.imgWrap}>
                <img src={p.image_url} alt={p.name} />
              </Link>
              <div className={styles.body}>
                <p className={styles.category}>{p.category}</p>
                <Link to={`/products/${p.product_id}`} className={styles.name}>{p.name}</Link>
                <p className={styles.price}>£{(p.price / 100).toFixed(2)}</p>
                <div className={styles.actions}>
                  <button className={styles.addBtn} onClick={() => { add(p); remove(p.product_id) }} disabled={p.stock === 0}>
                    {p.stock === 0 ? 'Out of stock' : 'Move to bag'}
                  </button>
                  <button className={styles.removeBtn} onClick={() => remove(p.product_id)}>Remove</button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
