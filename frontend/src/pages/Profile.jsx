import { useEffect, useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { userApi, orderApi } from '../api'
import { useAuth } from '../context/AuthContext'
import styles from './Profile.module.css'

export default function Profile() {
  const { user, logout, updateLocal } = useAuth()
  const navigate = useNavigate()
  const [tab, setTab] = useState('profile')

  if (!user) {
    navigate('/login')
    return null
  }

  return (
    <div className={styles.page}>
      <div className={styles.sidebar}>
        <div className={styles.avatar}>
          <div className={styles.avatarCircle}>{user.username?.[0]?.toUpperCase()}</div>
          <div>
            <p className={styles.avatarName}>{user.full_name || user.username}</p>
            <p className={styles.avatarEmail}>{user.email}</p>
          </div>
        </div>

        <nav className={styles.nav}>
          {[
            { id: 'profile',   label: 'Personal info' },
            { id: 'addresses', label: 'Addresses' },
            { id: 'orders',    label: 'Order history' },
            { id: 'security',  label: 'Login & security' },
          ].map(item => (
            <button
              key={item.id}
              className={`${styles.navBtn} ${tab === item.id ? styles.active : ''}`}
              onClick={() => setTab(item.id)}
            >
              {item.label}
            </button>
          ))}
          <button className={styles.signOutBtn} onClick={() => { logout(); navigate('/') }}>
            Sign out
          </button>
        </nav>
      </div>

      <div className={styles.content}>
        {tab === 'profile'   && <PersonalInfo />}
        {tab === 'addresses' && <Addresses />}
        {tab === 'orders'    && <OrderHistory />}
        {tab === 'security'  && <Security />}
      </div>
    </div>
  )
}


// ── Personal Info ──────────────────────────────────────────────

function PersonalInfo() {
  const { user, updateLocal } = useAuth()
  const [editing, setEditing] = useState(null)
  const [form, setForm] = useState({ full_name: user.full_name || '', phone: user.phone || '' })
  const [saving, setSaving] = useState(false)
  const [msg, setMsg] = useState('')

  async function save(field) {
    setSaving(true)
    try {
      const { data } = await userApi.patch(`/${user.user_id}`, { [field]: form[field] }, {
        headers: { Authorization: `Bearer ${user.token}` }
      })
      updateLocal(data)
      setEditing(null)
      setMsg('Saved')
      setTimeout(() => setMsg(''), 2000)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div>
      <h1 className={styles.title}>Personal info</h1>
      <p className={styles.subtitle}>Manage your name, phone number and email address.</p>

      {msg && <div className={styles.successMsg}>{msg}</div>}

      <div className={styles.infoList}>
        <InfoRow
          label="Name"
          value={user.full_name || '—'}
          editing={editing === 'full_name'}
          onEdit={() => setEditing('full_name')}
          onCancel={() => setEditing(null)}
          onSave={() => save('full_name')}
          saving={saving}
        >
          <input
            className={styles.input}
            value={form.full_name}
            onChange={e => setForm(f => ({ ...f, full_name: e.target.value }))}
            placeholder="Your full name"
          />
        </InfoRow>

        <InfoRow label="Username" value={user.username} readonly />
        <InfoRow label="Email" value={user.email} readonly />

        <InfoRow
          label="Phone"
          value={user.phone || '—'}
          editing={editing === 'phone'}
          onEdit={() => setEditing('phone')}
          onCancel={() => setEditing(null)}
          onSave={() => save('phone')}
          saving={saving}
        >
          <input
            className={styles.input}
            value={form.phone}
            onChange={e => setForm(f => ({ ...f, phone: e.target.value }))}
            placeholder="+44 7700 900000"
          />
        </InfoRow>

        <InfoRow
          label="Member since"
          value={user.created_at ? new Date(user.created_at).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' }) : '—'}
          readonly
        />
      </div>
    </div>
  )
}

function InfoRow({ label, value, editing, onEdit, onCancel, onSave, saving, readonly, children }) {
  return (
    <div className={styles.infoRow}>
      <div className={styles.infoLeft}>
        <p className={styles.infoLabel}>{label}</p>
        {editing ? children : <p className={styles.infoValue}>{value}</p>}
      </div>
      {!readonly && (
        <div className={styles.infoActions}>
          {editing ? (
            <>
              <button className={styles.saveBtn} onClick={onSave} disabled={saving}>{saving ? '...' : 'Save'}</button>
              <button className={styles.cancelBtn} onClick={onCancel}>Cancel</button>
            </>
          ) : (
            <button className={styles.editBtn} onClick={onEdit}>Edit</button>
          )}
        </div>
      )}
    </div>
  )
}


// ── Addresses ──────────────────────────────────────────────────

function Addresses() {
  const { user } = useAuth()
  const [addresses, setAddresses] = useState([])
  const [showForm, setShowForm] = useState(false)
  const [editAddr, setEditAddr] = useState(null)

  useEffect(() => { load() }, [])

  async function load() {
    const { data } = await userApi.get(`/${user.user_id}/addresses`, {
      headers: { Authorization: `Bearer ${user.token}` }
    })
    setAddresses(data)
  }

  async function setDefault(address_id) {
    await userApi.patch(`/${user.user_id}/addresses/${address_id}/default`, {}, {
      headers: { Authorization: `Bearer ${user.token}` }
    })
    load()
  }

  async function deleteAddr(address_id) {
    await userApi.delete(`/${user.user_id}/addresses/${address_id}`, {
      headers: { Authorization: `Bearer ${user.token}` }
    })
    load()
  }

  return (
    <div>
      <div className={styles.sectionHeader}>
        <div>
          <h1 className={styles.title}>Your addresses</h1>
          <p className={styles.subtitle}>Manage delivery addresses for your orders.</p>
        </div>
        <button className={styles.addBtn} onClick={() => { setEditAddr(null); setShowForm(true) }}>+ Add address</button>
      </div>

      {(showForm || editAddr) && (
        <AddressForm
          initial={editAddr}
          userId={user.user_id}
          token={user.token}
          onSave={() => { setShowForm(false); setEditAddr(null); load() }}
          onCancel={() => { setShowForm(false); setEditAddr(null) }}
        />
      )}

      <div className={styles.addrGrid}>
        {addresses.map(addr => (
          <div key={addr.address_id} className={`${styles.addrCard} ${addr.is_default ? styles.defaultCard : ''}`}>
            {addr.is_default && <span className={styles.defaultBadge}>Default</span>}
            <p className={styles.addrLabel}>{addr.label}</p>
            <p className={styles.addrName}>{addr.full_name}</p>
            <p className={styles.addrLine}>{addr.line1}</p>
            {addr.line2 && <p className={styles.addrLine}>{addr.line2}</p>}
            <p className={styles.addrLine}>{addr.city}{addr.county ? `, ${addr.county}` : ''}</p>
            <p className={styles.addrLine}>{addr.postcode}</p>
            <p className={styles.addrLine}>{addr.country}</p>
            {addr.phone && <p className={styles.addrPhone}>{addr.phone}</p>}
            <div className={styles.addrActions}>
              <button className={styles.editBtn} onClick={() => { setEditAddr(addr); setShowForm(false) }}>Edit</button>
              {!addr.is_default && <button className={styles.editBtn} onClick={() => setDefault(addr.address_id)}>Set default</button>}
              <button className={styles.deleteBtn} onClick={() => deleteAddr(addr.address_id)}>Remove</button>
            </div>
          </div>
        ))}

        {!addresses.length && !showForm && (
          <div className={styles.emptyAddresses}>
            <p>No addresses saved yet.</p>
            <button className={styles.addBtn} onClick={() => setShowForm(true)}>Add your first address</button>
          </div>
        )}
      </div>
    </div>
  )
}

function AddressForm({ initial, userId, token, onSave, onCancel }) {
  const [form, setForm] = useState({
    label: initial?.label || 'Home',
    full_name: initial?.full_name || '',
    line1: initial?.line1 || '',
    line2: initial?.line2 || '',
    city: initial?.city || '',
    county: initial?.county || '',
    postcode: initial?.postcode || '',
    country: initial?.country || 'United Kingdom',
    phone: initial?.phone || '',
    is_default: initial?.is_default || false,
  })
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  function set(field) { return e => setForm(f => ({ ...f, [field]: e.target.value })) }

  async function submit(e) {
    e.preventDefault()
    setSaving(true)
    setError('')
    try {
      if (initial) {
        await userApi.put(`/${userId}/addresses/${initial.address_id}`, form, {
          headers: { Authorization: `Bearer ${token}` }
        })
      } else {
        await userApi.post(`/${userId}/addresses`, form, {
          headers: { Authorization: `Bearer ${token}` }
        })
      }
      onSave()
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to save address')
    } finally {
      setSaving(false)
    }
  }

  return (
    <form className={styles.addrForm} onSubmit={submit}>
      <h3 className={styles.formTitle}>{initial ? 'Edit address' : 'Add a new address'}</h3>

      <div className={styles.formRow}>
        <div className={styles.formGroup}>
          <label>Label</label>
          <select className={styles.input} value={form.label} onChange={set('label')}>
            <option>Home</option>
            <option>Work</option>
            <option>Other</option>
          </select>
        </div>
        <div className={styles.formGroup}>
          <label>Full name</label>
          <input className={styles.input} value={form.full_name} onChange={set('full_name')} required placeholder="John Smith" />
        </div>
      </div>

      <div className={styles.formGroup}>
        <label>Address line 1</label>
        <input className={styles.input} value={form.line1} onChange={set('line1')} required placeholder="123 High Street" />
      </div>

      <div className={styles.formGroup}>
        <label>Address line 2 <span className={styles.optional}>(optional)</span></label>
        <input className={styles.input} value={form.line2} onChange={set('line2')} placeholder="Flat 4B" />
      </div>

      <div className={styles.formRow}>
        <div className={styles.formGroup}>
          <label>City</label>
          <input className={styles.input} value={form.city} onChange={set('city')} required placeholder="London" />
        </div>
        <div className={styles.formGroup}>
          <label>County <span className={styles.optional}>(optional)</span></label>
          <input className={styles.input} value={form.county} onChange={set('county')} placeholder="Greater London" />
        </div>
      </div>

      <div className={styles.formRow}>
        <div className={styles.formGroup}>
          <label>Postcode</label>
          <input className={styles.input} value={form.postcode} onChange={set('postcode')} required placeholder="SW1A 1AA" />
        </div>
        <div className={styles.formGroup}>
          <label>Country</label>
          <input className={styles.input} value={form.country} onChange={set('country')} required />
        </div>
      </div>

      <div className={styles.formGroup}>
        <label>Phone <span className={styles.optional}>(optional)</span></label>
        <input className={styles.input} value={form.phone} onChange={set('phone')} placeholder="+44 7700 900000" />
      </div>

      <label className={styles.checkboxLabel}>
        <input type="checkbox" checked={form.is_default} onChange={e => setForm(f => ({ ...f, is_default: e.target.checked }))} />
        Set as default address
      </label>

      {error && <p className={styles.error}>{error}</p>}

      <div className={styles.formActions}>
        <button className={styles.saveBtn} type="submit" disabled={saving}>{saving ? 'Saving...' : 'Save address'}</button>
        <button className={styles.cancelBtn} type="button" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  )
}


// ── Order History ──────────────────────────────────────────────

function OrderHistory() {
  const { user } = useAuth()
  const [orders, setOrders] = useState([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    orderApi.get(`/orders/user/${user.user_id}`)
      .then(r => setOrders(r.data))
      .catch(() => setOrders([]))
      .finally(() => setLoading(false))
  }, [])

  return (
    <div>
      <h1 className={styles.title}>Order history</h1>
      <p className={styles.subtitle}>All your past orders in one place.</p>

      {loading ? <p className={styles.loading}>Loading...</p> : orders.length === 0 ? (
        <div className={styles.emptyOrders}>
          <p>No orders yet.</p>
          <Link to="/products" className={styles.shopLink}>Start shopping →</Link>
        </div>
      ) : (
        <div className={styles.orderList}>
          {orders.map(o => (
            <div key={o.order_id} className={styles.orderCard}>
              <div className={styles.orderTop}>
                <div>
                  <p className={styles.orderLabel}>Order placed</p>
                  <p className={styles.orderDate}>{new Date(o.created_at * 1000).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })}</p>
                </div>
                <div>
                  <p className={styles.orderLabel}>Total</p>
                  <p className={styles.orderTotal}>£{(o.total / 100).toFixed(2)}</p>
                </div>
                <div>
                  <p className={styles.orderLabel}>Order ID</p>
                  <p className={styles.orderId}>#{o.order_id.slice(0, 8).toUpperCase()}</p>
                </div>
                <span className={`${styles.orderStatus} ${styles[o.status]}`}>{o.status}</span>
              </div>
              <div className={styles.orderItems}>
                {o.items.map((item, i) => (
                  <div key={i} className={styles.orderItem}>
                    <span className={styles.orderItemName}>{item.name}</span>
                    <span className={styles.orderItemQty}>× {item.quantity}</span>
                    <span className={styles.orderItemPrice}>£{(item.price * item.quantity / 100).toFixed(2)}</span>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}


// ── Security ──────────────────────────────────────────────────

function Security() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [form, setForm] = useState({ current_password: '', new_password: '', confirm: '' })
  const [saving, setSaving] = useState(false)
  const [msg, setMsg] = useState('')
  const [error, setError] = useState('')

  function set(field) { return e => setForm(f => ({ ...f, [field]: e.target.value })) }

  async function changePassword(e) {
    e.preventDefault()
    if (form.new_password !== form.confirm) { setError('New passwords do not match'); return }
    if (form.new_password.length < 8) { setError('Password must be at least 8 characters'); return }
    setSaving(true)
    setError('')
    try {
      await userApi.post(`/${user.user_id}/change-password`, {
        current_password: form.current_password,
        new_password: form.new_password,
      }, { headers: { Authorization: `Bearer ${user.token}` } })
      setMsg('Password updated successfully')
      setForm({ current_password: '', new_password: '', confirm: '' })
      setTimeout(() => setMsg(''), 3000)
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to update password')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div>
      <h1 className={styles.title}>Login & security</h1>
      <p className={styles.subtitle}>Update your password and manage account security.</p>

      <div className={styles.securityCard}>
        <h3 className={styles.securityCardTitle}>Change password</h3>
        {msg && <div className={styles.successMsg}>{msg}</div>}
        <form onSubmit={changePassword}>
          <div className={styles.formGroup}>
            <label>Current password</label>
            <input className={styles.input} type="password" value={form.current_password} onChange={set('current_password')} required />
          </div>
          <div className={styles.formGroup}>
            <label>New password</label>
            <input className={styles.input} type="password" value={form.new_password} onChange={set('new_password')} required />
          </div>
          <div className={styles.formGroup}>
            <label>Confirm new password</label>
            <input className={styles.input} type="password" value={form.confirm} onChange={set('confirm')} required />
          </div>
          {error && <p className={styles.error}>{error}</p>}
          <button className={styles.saveBtn} type="submit" disabled={saving}>{saving ? 'Updating...' : 'Update password'}</button>
        </form>
      </div>

      <div className={styles.securityCard} style={{ marginTop: '1.5rem' }}>
        <h3 className={styles.securityCardTitle}>Sign out everywhere</h3>
        <p className={styles.subtitle} style={{ marginBottom: '1rem' }}>Sign out of your account on this device.</p>
        <button className={styles.deleteBtn} onClick={() => { logout(); navigate('/') }}>Sign out</button>
      </div>
    </div>
  )
}
