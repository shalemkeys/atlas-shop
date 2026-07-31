import { Link, useNavigate } from 'react-router-dom'
import { useCart } from '../context/CartContext'
import { useAuth } from '../context/AuthContext'
import styles from './Cart.module.css'

export default function Cart() {
  const { items, increment, decrement, remove, total } = useCart()
  const { user } = useAuth()
  const navigate = useNavigate()

  const delivery = total > 0 && total < 5000 ? 499 : 0
  const grandTotal = total + delivery

  if (!items.length) {
    return (
      <div className={styles.empty}>
        <div className={styles.emptyIcon}>🛍️</div>
        <h2>Your bag is empty</h2>
        <p>Looks like you haven't added anything yet.</p>
        <Link to="/products" className={styles.shopBtn}>Start shopping</Link>
      </div>
    )
  }

  return (
    <div className={styles.page}>
      <h1 className={styles.title}>Your Bag <span className={styles.itemCount}>({items.reduce((s, i) => s + i.quantity, 0)} items)</span></h1>

      <div className={styles.layout}>
        <div className={styles.items}>
          {items.map(item => (
            <div key={item.product_id} className={styles.item}>
              <div className={styles.itemImg}>
                <img src={item.image_url} alt={item.name} />
              </div>
              <div className={styles.itemInfo}>
                <Link to={`/products/${item.product_id}`} className={styles.itemName}>{item.name}</Link>
                <p className={styles.itemUnit}>£{(item.price / 100).toFixed(2)} each</p>
                <div className={styles.qtyControls}>
                  <button className={styles.qtyBtn} onClick={() => decrement(item.product_id)}>−</button>
                  <span className={styles.qtyValue}>{item.quantity}</span>
                  <button className={styles.qtyBtn} onClick={() => increment(item.product_id)}>+</button>
                </div>
              </div>
              <div className={styles.itemRight}>
                <span className={styles.itemPrice}>£{(item.price * item.quantity / 100).toFixed(2)}</span>
                <button className={styles.removeBtn} onClick={() => remove(item.product_id)}>Remove</button>
              </div>
            </div>
          ))}
        </div>

        <div className={styles.summary}>
          <h2 className={styles.summaryTitle}>Order Summary</h2>
          <div className={styles.summaryRow}>
            <span>Subtotal</span>
            <span>£{(total / 100).toFixed(2)}</span>
          </div>
          <div className={styles.summaryRow}>
            <span>Delivery</span>
            <span>{delivery === 0 ? 'Free' : '£4.99'}</span>
          </div>
          {delivery === 0 && total > 0 && (
            <p className={styles.freeDeliveryNote}>✓ You qualify for free delivery</p>
          )}
          {delivery > 0 && (
            <p className={styles.freeDeliveryNote}>Add £{((5000 - total) / 100).toFixed(2)} more for free delivery</p>
          )}
          <div className={`${styles.summaryRow} ${styles.summaryTotal}`}>
            <span>Total</span>
            <span>£{(grandTotal / 100).toFixed(2)}</span>
          </div>
          <button
            className={styles.checkoutBtn}
            onClick={() => user ? navigate('/checkout') : navigate('/login')}
          >
            {user ? 'Checkout' : 'Sign in to checkout'}
          </button>
          {!user && (
            <p className={styles.loginNote}>
              Already have an account? <Link to="/login">Sign in</Link>
            </p>
          )}
        </div>
      </div>
    </div>
  )
}
