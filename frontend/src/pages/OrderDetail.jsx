import { useEffect, useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { orderApi } from '../api'
import styles from './OrderDetail.module.css'

const STATUSES = ['confirmed', 'processing', 'shipped', 'delivered']

export default function OrderDetail() {
  const { id } = useParams()
  const [order, setOrder] = useState(null)

  useEffect(() => {
    orderApi.get(`/orders/${id}`).then(r => setOrder(r.data))
  }, [id])

  if (!order) return <div className={styles.loading}>Loading...</div>

  const statusIndex = STATUSES.indexOf(order.status)

  return (
    <div className={styles.page}>
      <div className={styles.breadcrumb}>
        <Link to="/orders">Your orders</Link> / #{order.order_id.slice(0, 8).toUpperCase()}
      </div>

      <div className={styles.header}>
        <div>
          <h1 className={styles.title}>Order #{order.order_id.slice(0, 8).toUpperCase()}</h1>
          <p className={styles.date}>Placed on {new Date(order.created_at * 1000).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })}</p>
        </div>
        <span className={`${styles.status} ${styles[order.status]}`}>{order.status}</span>
      </div>

      {/* Status timeline */}
      {!['cancelled', 'refunded'].includes(order.status) && (
        <div className={styles.timeline}>
          {STATUSES.map((s, i) => (
            <div key={s} className={`${styles.timelineStep} ${i <= statusIndex ? styles.done : ''} ${i === statusIndex ? styles.current : ''}`}>
              <div className={styles.timelineDot}>
                {i < statusIndex ? '✓' : i + 1}
              </div>
              {i < STATUSES.length - 1 && <div className={`${styles.timelineLine} ${i < statusIndex ? styles.doneLine : ''}`} />}
              <p className={styles.timelineLabel}>{s.charAt(0).toUpperCase() + s.slice(1)}</p>
            </div>
          ))}
        </div>
      )}

      {order.tracking_number && (
        <div className={styles.tracking}>
          <span className={styles.trackingLabel}>Tracking number:</span>
          <span className={styles.trackingNumber}>{order.tracking_number}</span>
        </div>
      )}

      <div className={styles.layout}>
        <div className={styles.left}>
          <div className={styles.card}>
            <h2 className={styles.cardTitle}>Items ordered</h2>
            {order.items.map((item, i) => (
              <div key={i} className={styles.item}>
                {item.image_url && (
                  <div className={styles.itemImg}><img src={item.image_url} alt={item.name} /></div>
                )}
                <div className={styles.itemInfo}>
                  <p className={styles.itemName}>{item.name}</p>
                  <p className={styles.itemQty}>Qty: {item.quantity}</p>
                </div>
                <p className={styles.itemPrice}>£{(item.price * item.quantity / 100).toFixed(2)}</p>
              </div>
            ))}
          </div>
        </div>

        <div className={styles.right}>
          {order.address_snapshot && Object.keys(order.address_snapshot).length > 0 && (
            <div className={styles.card}>
              <h2 className={styles.cardTitle}>Delivery address</h2>
              <p className={styles.addrName}>{order.address_snapshot.full_name}</p>
              <p className={styles.addrLine}>{order.address_snapshot.line1}</p>
              {order.address_snapshot.line2 && <p className={styles.addrLine}>{order.address_snapshot.line2}</p>}
              <p className={styles.addrLine}>{order.address_snapshot.city}, {order.address_snapshot.postcode}</p>
              <p className={styles.addrLine}>{order.address_snapshot.country}</p>
            </div>
          )}

          <div className={styles.card}>
            <h2 className={styles.cardTitle}>Order summary</h2>
            <div className={styles.summaryRow}><span>Subtotal</span><span>£{(order.total / 100).toFixed(2)}</span></div>
            <div className={styles.summaryRow}><span>Delivery</span><span>{order.total >= 5000 ? 'Free' : '£4.99'}</span></div>
            <div className={`${styles.summaryRow} ${styles.summaryTotal}`}>
              <span>Total</span>
              <span>£{((order.total >= 5000 ? order.total : order.total + 499) / 100).toFixed(2)}</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
