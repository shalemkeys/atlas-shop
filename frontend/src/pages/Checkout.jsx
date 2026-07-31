import { useEffect, useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { userApi, orderApi, recoApi } from '../api'
import { useCart } from '../context/CartContext'
import { useAuth } from '../context/AuthContext'
import { authHeader } from '../api'
import styles from './Checkout.module.css'

const EMPTY_ADDR = {
  label: 'Home', full_name: '', line1: '', line2: '',
  city: '', county: '', postcode: '', country: 'United Kingdom', phone: '',
}

export default function Checkout() {
  const { items, clear, total } = useCart()
  const { user } = useAuth()
  const navigate = useNavigate()

  const [addresses, setAddresses] = useState([])
  const [selectedAddr, setSelectedAddr] = useState(null)
  const [changingAddr, setChangingAddr] = useState(false)  // show address picker
  const [addingAddr, setAddingAddr] = useState(false)       // show new address form
  const [newAddr, setNewAddr] = useState(EMPTY_ADDR)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!user) { navigate('/login', { state: { from: '/checkout' } }); return }
    if (!items.length) { navigate('/cart'); return }
    userApi.get(`/${user.user_id}/addresses`, authHeader(user.token))
      .then(r => {
        console.log('addresses:', r.data)
        setAddresses(r.data)
        const def = r.data.find(a => a.is_default) || r.data[0]
        console.log('default addr:', def)
        if (def) {
          setSelectedAddr(def)
        } else {
          setAddingAddr(true)
        }
      })
      .catch(e => { console.log('addr fetch error:', e); setAddingAddr(true) })
  }, [user])

  const delivery = total >= 5000 ? 0 : 499
  const grandTotal = total + delivery

  function set(field) { return e => setNewAddr(a => ({ ...a, [field]: e.target.value })) }

  async function saveNewAddress() {
    if (!newAddr.full_name || !newAddr.line1 || !newAddr.city || !newAddr.postcode) {
      setError('Please fill in all required fields')
      return
    }
    try {
      const { data } = await userApi.post(
        `/${user.user_id}/addresses`,
        { ...newAddr, is_default: addresses.length === 0 },
        authHeader(user.token)
      )
      setAddresses(prev => [...prev, data])
      setSelectedAddr(data)
      setAddingAddr(false)
      setChangingAddr(false)
      setError('')
    } catch {
      setSelectedAddr(newAddr)
      setAddingAddr(false)
      setChangingAddr(false)
    }
  }

  async function placeOrder() {
    setError('')
    if (!selectedAddr) { setError('Please add a delivery address'); return }
    setLoading(true)
    try {
      for (const item of items) {
        await orderApi.post(`/cart/${user.user_id}/items`, {
          product_id: item.product_id, quantity: item.quantity,
        })
      }
      const { data: order } = await orderApi.post('/orders/checkout', {
        user_id: user.user_id,
        payment_token: 'tok_test',
        email: user.email || '',
        address_snapshot: selectedAddr,
      })
      recoApi.post('/recommendations/purchase', {
        user_id: user.user_id,
        product_ids: items.map(i => i.product_id),
      }).catch(() => {})
      clear()
      navigate(`/order-confirmation?order_id=${order.order_id}`)
    } catch (e) {
      const detail = e.response?.data?.detail
      setError(typeof detail === 'string' ? detail : `Order failed. Please try again.`)
    } finally {
      setLoading(false)
    }
  }

  const canProceed = !!selectedAddr && !changingAddr && !addingAddr

  return (
    <div className={styles.page}>
      <div className={styles.header}>
        <Link to="/" className={styles.logo}>Atlas<span>Shop</span></Link>
        <div className={styles.steps}>
          <span className={styles.stepDone}>Cart</span>
          <span className={styles.stepArrow}>›</span>
          <span className={styles.stepActive}>Checkout</span>
          <span className={styles.stepArrow}>›</span>
          <span className={styles.stepPending}>Confirmation</span>
        </div>
      </div>

      <div className={styles.layout}>
        <div className={styles.left}>

          {/* ── Delivery address ── */}
          <div className={styles.section}>
            <div className={styles.sectionHeader}>
              <h2 className={styles.sectionTitle}>
                <span className={styles.stepNum}>1</span> Delivery address
              </h2>
              {selectedAddr && !changingAddr && !addingAddr && (
                <button className={styles.changeBtn} onClick={() => setChangingAddr(true)}>Change</button>
              )}
            </div>

            {/* Confirmed address — shown when not changing */}
            {selectedAddr && !changingAddr && !addingAddr && (
              <div className={styles.confirmedAddr}>
                <p className={styles.confirmedName}>{selectedAddr.full_name}</p>
                <p className={styles.confirmedLine}>{selectedAddr.line1}{selectedAddr.line2 ? `, ${selectedAddr.line2}` : ''}</p>
                <p className={styles.confirmedLine}>{selectedAddr.city}{selectedAddr.county ? `, ${selectedAddr.county}` : ''}, {selectedAddr.postcode}</p>
                <p className={styles.confirmedLine}>{selectedAddr.country}</p>
                {selectedAddr.phone && <p className={styles.confirmedLine}>{selectedAddr.phone}</p>}
              </div>
            )}

            {/* Address picker — shown when changing */}
            {changingAddr && !addingAddr && (
              <div className={styles.addrPicker}>
                {addresses.map(addr => (
                  <label
                    key={addr.address_id}
                    className={`${styles.addrOption} ${selectedAddr?.address_id === addr.address_id ? styles.selected : ''}`}
                  >
                    <input
                      type="radio"
                      name="address"
                      checked={selectedAddr?.address_id === addr.address_id}
                      onChange={() => { setSelectedAddr(addr); setChangingAddr(false) }}
                    />
                    <div className={styles.addrInfo}>
                      <p className={styles.addrName}>
                        {addr.full_name}
                        <span className={styles.addrLabel}>{addr.label}</span>
                        {addr.is_default && <span className={styles.defaultBadge}>Default</span>}
                      </p>
                      <p className={styles.addrText}>{addr.line1}{addr.line2 ? `, ${addr.line2}` : ''}, {addr.city}, {addr.postcode}</p>
                    </div>
                  </label>
                ))}
                <button className={styles.addAddrBtn} onClick={() => { setAddingAddr(true); setChangingAddr(false) }}>
                  + Add a new address
                </button>
              </div>
            )}

            {/* New address form */}
            {addingAddr && (
              <div className={styles.newAddrForm}>
                <div className={styles.formRow}>
                  <div className={styles.formGroup}>
                    <label>Full name <span className={styles.req}>*</span></label>
                    <input className={styles.input} value={newAddr.full_name} onChange={set('full_name')} placeholder="John Smith" />
                  </div>
                  <div className={styles.formGroup}>
                    <label>Phone</label>
                    <input className={styles.input} value={newAddr.phone} onChange={set('phone')} placeholder="+44 7700 900000" />
                  </div>
                </div>
                <div className={styles.formGroup}>
                  <label>Address line 1 <span className={styles.req}>*</span></label>
                  <input className={styles.input} value={newAddr.line1} onChange={set('line1')} placeholder="123 High Street" />
                </div>
                <div className={styles.formGroup}>
                  <label>Address line 2 <span className={styles.opt}>(optional)</span></label>
                  <input className={styles.input} value={newAddr.line2} onChange={set('line2')} placeholder="Flat 4B" />
                </div>
                <div className={styles.formRow}>
                  <div className={styles.formGroup}>
                    <label>City <span className={styles.req}>*</span></label>
                    <input className={styles.input} value={newAddr.city} onChange={set('city')} placeholder="London" />
                  </div>
                  <div className={styles.formGroup}>
                    <label>Postcode <span className={styles.req}>*</span></label>
                    <input className={styles.input} value={newAddr.postcode} onChange={set('postcode')} placeholder="SW1A 1AA" />
                  </div>
                </div>
                <div className={styles.formGroup}>
                  <label>Country</label>
                  <input className={styles.input} value={newAddr.country} onChange={set('country')} />
                </div>
                <div className={styles.formActions}>
                  <button className={styles.useAddrBtn} onClick={saveNewAddress}>Use this address</button>
                  {(addresses.length > 0 || selectedAddr) && (
                    <button className={styles.cancelAddrBtn} onClick={() => { setAddingAddr(false); setChangingAddr(false) }}>Cancel</button>
                  )}
                </div>
              </div>
            )}
          </div>

          {/* ── Order items ── */}
          <div className={styles.section}>
            <h2 className={styles.sectionTitle}>
              <span className={styles.stepNum}>2</span> Review items ({items.reduce((s, i) => s + i.quantity, 0)})
            </h2>
            {items.map(item => (
              <div key={item.product_id} className={styles.item}>
                <div className={styles.itemImg}>
                  <img src={item.image_url} alt={item.name} />
                </div>
                <div className={styles.itemInfo}>
                  <p className={styles.itemName}>{item.name}</p>
                  <p className={styles.itemQty}>Qty: {item.quantity} · £{(item.price / 100).toFixed(2)} each</p>
                </div>
                <p className={styles.itemPrice}>£{(item.price * item.quantity / 100).toFixed(2)}</p>
              </div>
            ))}
          </div>
        </div>

        {/* ── Order summary ── */}
        <div className={styles.right}>
          <div className={styles.summary}>
            <h2 className={styles.summaryTitle}>Order summary</h2>
            <div className={styles.summaryRow}>
              <span>Items ({items.reduce((s, i) => s + i.quantity, 0)})</span>
              <span>£{(total / 100).toFixed(2)}</span>
            </div>
            <div className={styles.summaryRow}>
              <span>Delivery</span>
              <span className={delivery === 0 ? styles.free : ''}>{delivery === 0 ? 'FREE' : `£${(delivery / 100).toFixed(2)}`}</span>
            </div>
            {delivery > 0 && (
              <p className={styles.deliveryNote}>Add £{((5000 - total) / 100).toFixed(2)} more for free delivery</p>
            )}
            <div className={styles.divider} />
            <div className={`${styles.summaryRow} ${styles.summaryTotal}`}>
              <span>Order total</span>
              <span>£{(grandTotal / 100).toFixed(2)}</span>
            </div>

            {error && <div className={styles.error}><strong>⚠ {error}</strong></div>}

            <button
              className={styles.placeOrderBtn}
              onClick={placeOrder}
              disabled={loading || !canProceed}
            >
              {loading ? 'Placing order...' : 'Place your order'}
            </button>

            <p className={styles.terms}>
              By placing your order you agree to our <a href="#">conditions of use</a>. No real payment is taken.
            </p>
          </div>
        </div>
      </div>
    </div>
  )
}
