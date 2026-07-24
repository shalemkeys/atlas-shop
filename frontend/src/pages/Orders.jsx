import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { orderApi } from '../api'
import { useAuth } from '../context/AuthContext'
import styles from './Orders.module.css'

export default function Orders() {
  const { user } = useAuth()
  const [orders, setOrders] = useState([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    if (!user) { setLoading(false); return }
    orderApi.get(`/orders/user/${user.user_id}`)
      .then(r => setOrders(r.data))
      .catch(() => setOrders([]))
      .finally(() => setLoading(false))
  }, [user])

  if (!user) {
    return (
      <div className={styles.empty}>
        <div className={styles.emptyIcon}>📦</div>
        <h2>Sign in to view your orders</h2>
        <p>Track your orders and view your purchase history.</p>
        <Link to="/login" className={styles.btn}>Sign in</Link>
      </div>
    )
  }

  return (
    <div className={styles.page}>
      <h1 className={styles.title}>Your Orders</h1>

      {loading ? (
        <div className={styles.loading}>Loading your orders...</div>
      ) : orders.length === 0 ? (
        <div className={styles.empty}>
          <div className={styles.emptyIcon}>📦</div>
          <h2>No orders yet</h2>
          <p>When you place an order, it will appear here.</p>
          <Link to="/products" className={styles.btn}>Start shopping</Link>
        </div>
      ) : (
        <div className={styles.list}>
          {orders.map(order => (
            <div key={order.order_id} className={styles.order}>
              <div className={styles.orderHeader}>
                <div className={styles.orderMeta}>
                  <span className={styles.orderId}>#{order.order_id.slice(0, 8).toUpperCase()}</span>
                  <span className={styles.orderDate}>
                    {new Date(order.created_at * 1000).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })}
                  </span>
                </div>
                <div className={styles.orderRight}>
                  <span className={`${styles.status} ${styles[order.status]}`}>{order.status}</span>
                  <Link to={`/orders/${order.order_id}`} className={styles.viewBtn}>View details →</Link>
                </div>
              </div>

              <div className={styles.orderItems}>
                {order.items.map((item, i) => (
                  <div key={i} className={styles.orderItem}>
                    <span className={styles.orderItemName}>{item.name}</span>
                    <span className={styles.orderItemQty}>× {item.quantity}</span>
                    <span className={styles.orderItemPrice}>£{(item.price * item.quantity / 100).toFixed(2)}</span>
                  </div>
                ))}
              </div>

              <div className={styles.orderFooter}>
                <span className={styles.orderTotal}>
                  Total: £{((order.total >= 5000 ? order.total : order.total + 499) / 100).toFixed(2)}
                </span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
