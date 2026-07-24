import { useEffect, useState } from 'react'
import { useSearchParams, Link } from 'react-router-dom'
import { orderApi } from '../api'
import { useAuth } from '../context/AuthContext'
import styles from './OrderConfirmation.module.css'

export default function OrderConfirmation() {
  const [searchParams] = useSearchParams()
  const orderId = searchParams.get('order_id')
  const { user } = useAuth()
  const [order, setOrder] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    // Try sessionStorage first — set by Checkout before navigating
    const cached = sessionStorage.getItem('last_order')
    if (cached) {
      try {
        const parsed = JSON.parse(cached)
        if (!orderId || parsed.order_id === orderId) {
          setOrder(parsed)
          setLoading(false)
          sessionStorage.removeItem('last_order')
          return
        }
      } catch {}
    }

    // Fall back to API fetch
    if (!orderId) { setLoading(false); return }
    orderApi.get(`/orders/${orderId}`)
      .then(r => setOrder(r.data))
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [orderId])

  if (loading) {
    return (
      <div className={styles.page}>
        <div className={styles.spinner}>
          <div className={styles.spinnerDot} />
          <p>Loading your order...</p>
        </div>
      </div>
    )
  }

  if (!order && !orderId) {
    return (
      <div className={styles.page}>
        <div className={styles.card}>
          <h1 className={styles.title}>No order found</h1>
          <Link to="/orders" className={styles.primaryBtn}>View your orders</Link>
        </div>
      </div>
    )
  }

  const delivery = order ? (order.total >= 5000 ? 0 : 499) : 499
  const grandTotal = order ? order.total + delivery : 0
  const estimatedDelivery = new Date(Date.now() + 4 * 24 * 60 * 60 * 1000)
    .toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })

  return (
    <div className={styles.page}>
      {/* Top banner */}
      <div className={styles.banner}>
        <div className={styles.bannerInner}>
          <div className={styles.checkWrap}>
            <svg className={styles.checkIcon} viewBox="0 0 52 52">
              <circle className={styles.checkCircle} cx="26" cy="26" r="25" fill="none" />
              <path className={styles.checkMark} fill="none" d="M14.1 27.2l7.1 7.2 16.7-16.8" />
            </svg>
          </div>
          <div className={styles.bannerText}>
            <h1 className={styles.bannerTitle}>
              Order placed{user?.full_name ? `, ${user.full_name.split(' ')[0]}` : ''}!
            </h1>
            <p className={styles.bannerSub}>
              {user?.email
                ? <>Confirmation sent to <strong>{user.email}</strong></>
                : 'Your order has been confirmed.'
              }
            </p>
          </div>
          {order && (
            <div className={styles.orderNumBadge}>
              <span className={styles.orderNumLabel}>Order</span>
              <span className={styles.orderNumVal}>#{order.order_id.slice(0, 8).toUpperCase()}</span>
            </div>
          )}
        </div>
      </div>

      <div className={styles.body}>
        <div className={styles.main}>

          {/* Delivery estimate */}
          <div className={styles.deliveryCard}>
            <div className={styles.deliveryIcon}>🚚</div>
            <div>
              <p className={styles.deliveryLabel}>Estimated delivery</p>
              <p className={styles.deliveryDate}>{estimatedDelivery}</p>
              <p className={styles.deliveryNote}>Standard delivery · {delivery === 0 ? 'Free' : '£4.99'}</p>
            </div>
          </div>

          {/* Items */}
          {order && (
            <div className={styles.section}>
              <h2 className={styles.sectionTitle}>Items ordered</h2>
              <div className={styles.items}>
                {order.items.map((item, i) => (
                  <div key={i} className={styles.item}>
                    {item.image_url && (
                      <div className={styles.itemImg}>
                        <img src={item.image_url} alt={item.name} />
                      </div>
                    )}
                    <div className={styles.itemInfo}>
                      <p className={styles.itemName}>{item.name}</p>
                      <p className={styles.itemMeta}>Qty: {item.quantity}</p>
                      <p className={styles.itemMeta}>£{(item.price / 100).toFixed(2)} each</p>
                    </div>
                    <p className={styles.itemPrice}>£{(item.price * item.quantity / 100).toFixed(2)}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Delivery address */}
          {order?.address_snapshot && Object.keys(order.address_snapshot).length > 0 && (
            <div className={styles.section}>
              <h2 className={styles.sectionTitle}>Delivering to</h2>
              <div className={styles.address}>
                <p className={styles.addrName}>{order.address_snapshot.full_name}</p>
                <p>{order.address_snapshot.line1}{order.address_snapshot.line2 ? `, ${order.address_snapshot.line2}` : ''}</p>
                <p>{order.address_snapshot.city}, {order.address_snapshot.postcode}</p>
                <p>{order.address_snapshot.country}</p>
              </div>
            </div>
          )}
        </div>

        {/* Sidebar summary */}
        <div className={styles.sidebar}>
          {order && (
            <div className={styles.summaryCard}>
              <h2 className={styles.summaryTitle}>Order summary</h2>
              <div className={styles.summaryRow}>
                <span>Items ({order.items.reduce((s, i) => s + i.quantity, 0)})</span>
                <span>£{(order.total / 100).toFixed(2)}</span>
              </div>
              <div className={styles.summaryRow}>
                <span>Delivery</span>
                <span>{delivery === 0 ? 'FREE' : '£4.99'}</span>
              </div>
              <div className={styles.summaryDivider} />
              <div className={`${styles.summaryRow} ${styles.summaryTotal}`}>
                <span>Order total</span>
                <span>£{(grandTotal / 100).toFixed(2)}</span>
              </div>
            </div>
          )}

          <div className={styles.actions}>
            <Link
              to={order ? `/orders/${order.order_id}` : '/orders'}
              className={styles.primaryBtn}
            >
              Track your order
            </Link>
            <Link to="/orders" className={styles.secondaryBtn}>
              View all orders
            </Link>
            <Link to="/products" className={styles.secondaryBtn}>
              Continue shopping
            </Link>
          </div>
        </div>
      </div>
    </div>
  )
}
