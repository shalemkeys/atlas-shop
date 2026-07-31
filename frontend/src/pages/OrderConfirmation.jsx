import { useEffect, useState } from 'react'
import { useSearchParams, Link } from 'react-router-dom'
import { orderApi } from '../api'
import styles from './OrderConfirmation.module.css'

export default function OrderConfirmation() {
  const [searchParams] = useSearchParams()
  const orderId = searchParams.get('order_id')
  const [order, setOrder] = useState(null)
  const [show, setShow] = useState(false)

  useEffect(() => {
    // Trigger animation
    setTimeout(() => setShow(true), 100)

    if (orderId) {
      orderApi.get(`/orders/${orderId}`).then(r => setOrder(r.data)).catch(() => {})
    }
  }, [orderId])

  return (
    <div className={styles.page}>
      <div className={`${styles.card} ${show ? styles.visible : ''}`}>

        {/* Green tick */}
        <div className={styles.iconWrap}>
          <svg className={styles.tick} viewBox="0 0 52 52">
            <circle className={styles.tickCircle} cx="26" cy="26" r="25" fill="none"/>
            <path className={styles.tickCheck} fill="none" d="M14.1 27.2l7.1 7.2 16.7-16.8"/>
          </svg>
        </div>

        <h1 className={styles.title}>Order confirmed!</h1>
        <p className={styles.sub}>Thank you for your order. We'll send you a confirmation email shortly.</p>

        {order && (
          <div className={styles.orderBox}>
            <p className={styles.orderLabel}>Order number</p>
            <p className={styles.orderId}>#{order.order_id.slice(0, 8).toUpperCase()}</p>
            <div className={styles.items}>
              {order.items?.map((item, i) => (
                <div key={i} className={styles.item}>
                  <span>{item.name}</span>
                  <span>× {item.quantity}</span>
                  <span>£{(item.price * item.quantity / 100).toFixed(2)}</span>
                </div>
              ))}
            </div>
            <div className={styles.total}>
              <span>Total</span>
              <span>£{(order.total / 100).toFixed(2)}</span>
            </div>
          </div>
        )}

        <div className={styles.actions}>
          <Link to="/orders" className={styles.ordersBtn}>View your orders</Link>
          <Link to="/products" className={styles.shopBtn}>Continue shopping</Link>
        </div>
      </div>
    </div>
  )
}
