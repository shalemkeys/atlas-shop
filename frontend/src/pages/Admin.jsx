import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { productApi, orderApi, adminApi } from '../api'
import { useAuth } from '../context/AuthContext'
import { authHeader } from '../api'
import styles from './Admin.module.css'

export default function Admin() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [tab, setTab] = useState('products')

  useEffect(() => {
    if (!user) { navigate('/login'); return }
    if (!user.is_admin) { navigate('/'); return }
  }, [user])

  if (!user?.is_admin) return null

  return (
    <div className={styles.page}>
      <div className={styles.header}>
        <h1 className={styles.title}>Admin Dashboard</h1>
        <div className={styles.tabs}>
          <button className={`${styles.tab} ${tab === 'products' ? styles.active : ''}`} onClick={() => setTab('products')}>Products</button>
          <button className={`${styles.tab} ${tab === 'orders' ? styles.active : ''}`} onClick={() => setTab('orders')}>Orders</button>
        </div>
      </div>
      {tab === 'products' && <ProductsAdmin />}
      {tab === 'orders' && <OrdersAdmin />}
    </div>
  )
}


function ProductsAdmin() {
  const { user } = useAuth()
  const [products, setProducts] = useState([])
  const [showForm, setShowForm] = useState(false)
  const [editProduct, setEditProduct] = useState(null)

  useEffect(() => { load() }, [])

  async function load() {
    const { data } = await adminApi.get('/products', authHeader(user.token))
    setProducts(data)
  }

  async function deleteProduct(id) {
    if (!confirm('Deactivate this product?')) return
    await adminApi.delete(`/products/${id}`, authHeader(user.token))
    load()
  }

  return (
    <div>
      <div className={styles.sectionHeader}>
        <p className={styles.sectionCount}>{products.length} products</p>
        <button className={styles.addBtn} onClick={() => { setEditProduct(null); setShowForm(true) }}>+ Add product</button>
      </div>

      {(showForm || editProduct) && (
        <ProductForm
          initial={editProduct}
          token={user.token}
          onSave={() => { setShowForm(false); setEditProduct(null); load() }}
          onCancel={() => { setShowForm(false); setEditProduct(null) }}
        />
      )}

      <div className={styles.table}>
        <div className={styles.tableHeader}>
          <span>Product</span><span>Category</span><span>Price</span><span>Stock</span><span>Rating</span><span>Actions</span>
        </div>
        {products.map(p => (
          <div key={p.product_id} className={styles.tableRow}>
            <div className={styles.productCell}>
              <img src={p.image_url} alt={p.name} className={styles.productThumb} />
              <div>
                <p className={styles.productName}>{p.name}</p>
                {p.is_featured && <span className={styles.featuredBadge}>Featured</span>}
              </div>
            </div>
            <span className={styles.cell}>{p.category}</span>
            <span className={styles.cell}>£{(p.price / 100).toFixed(2)}</span>
            <span className={`${styles.cell} ${p.stock < 5 ? styles.lowStock : ''}`}>{p.stock}</span>
            <span className={styles.cell}>{'★'.repeat(Math.round(p.avg_rating))} ({p.review_count})</span>
            <div className={styles.cellActions}>
              <button className={styles.editBtn} onClick={() => { setEditProduct(p); setShowForm(false) }}>Edit</button>
              <button className={styles.deleteBtn} onClick={() => deleteProduct(p.product_id)}>Remove</button>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}


function ProductForm({ initial, token, onSave, onCancel }) {
  const [form, setForm] = useState({
    name: initial?.name || '', description: initial?.description || '',
    price: initial ? initial.price / 100 : '', category: initial?.category || '',
    stock: initial?.stock || 0, image_url: initial?.image_url || '',
    brand: initial?.brand || '', sku: initial?.sku || '',
    is_featured: initial?.is_featured || false,
  })
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  function set(field) { return e => setForm(f => ({ ...f, [field]: e.target.value })) }

  async function submit(e) {
    e.preventDefault()
    setSaving(true)
    setError('')
    try {
      const body = { ...form, price: Math.round(parseFloat(form.price) * 100), stock: parseInt(form.stock) }
      if (initial) {
        await adminApi.put(`/products/${initial.product_id}`, body, authHeader(token))
      } else {
        await adminApi.post('/products', body, authHeader(token))
      }
      onSave()
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to save')
    } finally {
      setSaving(false)
    }
  }

  return (
    <form className={styles.form} onSubmit={submit}>
      <h3 className={styles.formTitle}>{initial ? 'Edit product' : 'Add product'}</h3>
      <div className={styles.formGrid}>
        <div className={styles.formGroup}><label>Name</label><input className={styles.input} value={form.name} onChange={set('name')} required /></div>
        <div className={styles.formGroup}><label>Category</label><input className={styles.input} value={form.category} onChange={set('category')} required /></div>
        <div className={styles.formGroup}><label>Price (£)</label><input className={styles.input} type="number" step="0.01" value={form.price} onChange={set('price')} required /></div>
        <div className={styles.formGroup}><label>Stock</label><input className={styles.input} type="number" value={form.stock} onChange={set('stock')} required /></div>
        <div className={styles.formGroup}><label>Brand</label><input className={styles.input} value={form.brand} onChange={set('brand')} /></div>
        <div className={styles.formGroup}><label>SKU</label><input className={styles.input} value={form.sku} onChange={set('sku')} /></div>
      </div>
      <div className={styles.formGroup}><label>Description</label><textarea className={styles.textarea} value={form.description} onChange={set('description')} rows={3} /></div>
      <div className={styles.formGroup}><label>Image URL</label><input className={styles.input} value={form.image_url} onChange={set('image_url')} /></div>
      <label className={styles.checkboxLabel}>
        <input type="checkbox" checked={form.is_featured} onChange={e => setForm(f => ({ ...f, is_featured: e.target.checked }))} />
        Featured product
      </label>
      {error && <p className={styles.error}>{error}</p>}
      <div className={styles.formActions}>
        <button className={styles.saveBtn} type="submit" disabled={saving}>{saving ? 'Saving...' : 'Save product'}</button>
        <button className={styles.cancelBtn} type="button" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  )
}


function OrdersAdmin() {
  const { user } = useAuth()
  const [orders, setOrders] = useState([])
  const [updating, setUpdating] = useState(null)

  useEffect(() => { load() }, [])

  async function load() {
    const { data } = await adminApi.get('/orders', authHeader(user.token))
    setOrders(data)
  }

  async function updateStatus(order_id, status) {
    setUpdating(order_id)
    await adminApi.patch(`/orders/${order_id}/status`, { status }, authHeader(user.token))
    load()
    setUpdating(null)
  }

  const STATUSES = ['confirmed', 'processing', 'shipped', 'delivered', 'cancelled']

  return (
    <div>
      <div className={styles.sectionHeader}>
        <p className={styles.sectionCount}>{orders.length} orders</p>
      </div>
      <div className={styles.table}>
        <div className={styles.tableHeader}>
          <span>Order ID</span><span>Date</span><span>Total</span><span>Items</span><span>Status</span>
        </div>
        {orders.map(o => (
          <div key={o.order_id} className={styles.tableRow}>
            <span className={styles.orderId}>#{o.order_id.slice(0, 8).toUpperCase()}</span>
            <span className={styles.cell}>{new Date(o.created_at * 1000).toLocaleDateString('en-GB')}</span>
            <span className={styles.cell}>£{(o.total / 100).toFixed(2)}</span>
            <span className={styles.cell}>{o.items.length} item{o.items.length !== 1 ? 's' : ''}</span>
            <div className={styles.cell}>
              <select
                className={styles.statusSelect}
                value={o.status}
                onChange={e => updateStatus(o.order_id, e.target.value)}
                disabled={updating === o.order_id}
              >
                {STATUSES.map(s => <option key={s} value={s}>{s}</option>)}
              </select>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
