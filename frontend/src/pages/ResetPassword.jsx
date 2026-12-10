import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { motion } from 'framer-motion'
import { LockKeyhole } from 'lucide-react'
import API from '../api/api'

export default function ResetPassword() {
  const [params] = useSearchParams()
  const token = params.get('token') || ''
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [status, setStatus] = useState('')
  const [loading, setLoading] = useState(false)

  const submit = async event => {
    event.preventDefault()
    if (password !== confirm) { setStatus('Passwords do not match.'); return }
    setLoading(true)
    try {
      const response = await API.post('/auth/reset-password', { token, new_password: password })
      setStatus(response.data.message)
    } catch (error) {
      setStatus(error.response?.data?.message || 'This reset link is invalid or expired.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <main style={{ minHeight:'75vh', display:'grid', placeItems:'center', padding:'48px 20px', background:'#f7f8fc' }}>
      <motion.section initial={{ opacity:0, y:18 }} animate={{ opacity:1, y:0 }} style={{ width:'100%', maxWidth:440, background:'#fff', borderRadius:22, padding:32, boxShadow:'0 18px 55px rgba(10,22,40,.08)' }}>
        <div style={{ width:48, height:48, borderRadius:14, background:'#fff7e6', display:'grid', placeItems:'center', marginBottom:22 }}><LockKeyhole color="#c3912f"/></div>
        <h1 className="font-display" style={{ color:'#0a1628', fontSize:'1.8rem', marginBottom:8 }}>Set a new password</h1>
        <p style={{ color:'#8694aa', fontSize:'.9rem', lineHeight:1.6, marginBottom:24 }}>Choose a strong password. This link can only be used once.</p>
        {status.startsWith('Password reset successfully') ? (
          <div role="status" style={{ color:'#166534', lineHeight:1.7 }}>{status}</div>
        ) : (
          <form onSubmit={submit} style={{ display:'grid', gap:13 }}>
            <label className="lbl" htmlFor="new-password">New password</label>
            <input id="new-password" className="inp" type="password" required minLength={8} autoComplete="new-password" value={password} onChange={e=>setPassword(e.target.value)} style={{ padding:13, borderRadius:12 }}/>
            <label className="lbl" htmlFor="confirm-password">Confirm new password</label>
            <input id="confirm-password" className="inp" type="password" required autoComplete="new-password" value={confirm} onChange={e=>setConfirm(e.target.value)} style={{ padding:13, borderRadius:12 }}/>
            {status && <p role="alert" style={{ color:'#b91c1c', fontSize:'.82rem' }}>{status}</p>}
            <button className="btn btn-primary" type="submit" disabled={loading || !token} style={{ padding:14, borderRadius:12, justifyContent:'center' }}>{loading ? 'Updating…' : 'Reset password'}</button>
          </form>
        )}
        <Link to="/login" style={{ display:'inline-block', marginTop:24, color:'#9a742b', textDecoration:'none', fontWeight:700 }}>Back to sign in →</Link>
      </motion.section>
    </main>
  )
}
