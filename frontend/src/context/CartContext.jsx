import { createContext, useContext, useState } from 'react'

const CartContext = createContext(null)

export function CartProvider({ children }) {
  const [items, setItems] = useState(() => {
    try {
      const stored = localStorage.getItem('atlas_cart')
      return stored ? JSON.parse(stored) : []
    } catch {
      return []
    }
  })

  function save(next) {
    setItems(next)
    localStorage.setItem('atlas_cart', JSON.stringify(next))
  }

  function add(product) {
    setItems(prev => {
      const existing = prev.find(i => i.product_id === product.product_id)
      const next = existing
        ? prev.map(i => i.product_id === product.product_id ? { ...i, quantity: i.quantity + 1 } : i)
        : [...prev, { ...product, quantity: 1 }]
      localStorage.setItem('atlas_cart', JSON.stringify(next))
      return next
    })
  }

  function increment(product_id) {
    save(items.map(i => i.product_id === product_id ? { ...i, quantity: i.quantity + 1 } : i))
  }

  function decrement(product_id) {
    const item = items.find(i => i.product_id === product_id)
    if (!item) return
    if (item.quantity <= 1) {
      save(items.filter(i => i.product_id !== product_id))
    } else {
      save(items.map(i => i.product_id === product_id ? { ...i, quantity: i.quantity - 1 } : i))
    }
  }

  function remove(product_id) {
    save(items.filter(i => i.product_id !== product_id))
  }

  function clear() {
    save([])
  }

  const count = items.reduce((s, i) => s + i.quantity, 0)
  const total = items.reduce((s, i) => s + i.price * i.quantity, 0)

  return (
    <CartContext.Provider value={{ items, add, increment, decrement, remove, clear, count, total }}>
      {children}
    </CartContext.Provider>
  )
}

export const useCart = () => useContext(CartContext)
