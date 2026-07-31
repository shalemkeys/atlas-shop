import { Link } from 'react-router-dom'
import styles from './Footer.module.css'

export default function Footer() {
  return (
    <footer className={styles.footer}>
      <div className={styles.inner}>
        <div className={styles.cols}>
          <div className={styles.col}>
            <p className={styles.brand}>Atlas<span>Shop</span></p>
            <p className={styles.tagline}>Premium tech accessories, thoughtfully designed for modern professionals.</p>
          </div>
          <div className={styles.col}>
            <p className={styles.heading}>Shop</p>
            <Link to="/products">All products</Link>
            <Link to="/products?category=electronics">Electronics</Link>
            <Link to="/products?category=accessories">Accessories</Link>
            <Link to="/products?category=furniture">Furniture</Link>
          </div>
          <div className={styles.col}>
            <p className={styles.heading}>Account</p>
            <Link to="/profile">Your profile</Link>
            <Link to="/orders">Your orders</Link>
            <Link to="/wishlist">Wishlist</Link>
            <Link to="/login">Sign in</Link>
          </div>
          <div className={styles.col}>
            <p className={styles.heading}>Help</p>
            <p>Free delivery over £50</p>
            <p>Free returns within 14 days</p>
            <p>support@atlasshop.dev</p>
          </div>
        </div>
        <div className={styles.bottom}>
          <p>© {new Date().getFullYear()} Atlas Shop · Demo store · No real payments taken</p>
        </div>
      </div>
    </footer>
  )
}
