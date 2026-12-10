import { useState } from 'react'
import { Link } from 'react-router-dom'
import { motion } from 'framer-motion'
import { ArrowLeft, Mail, Send } from 'lucide-react'
import API from '../api/api'
import toast from 'react-hot-toast'

export default function ForgotPassword() {
  const [email, setEmail] = useState('')
  const [loading, setLoading] = useState(false)
  const [sent, setSent] = useState(false)

  const submit = async event => {
    event.preventDefault()
    setLoading(true)
    try {
      const response = await API.post('/auth/forgot-password', { email })
      setSent(true)
      toast.success(response.data.message)
    } catch (error) {
      toast.error(error.response?.data?.message || 'Please try again later.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <main style={{ minHeight:'75vh', display:'grid', placeItems:'center', padding:'48px 20px', background:'#f7f8fc' }}>
      <motion.section initial={{ opacity:0, y:18 }} animate={{ opacity:1, y:0 }} style={{ width:'100%', maxWidth:440, background:'#fff', borderRadius:22, padding:32, boxShadow:'0 18px 55px rgba(10,22,40,.08)' }}>
        <div style={{ width:48, height:48, borderRadius:14, background:'#fff7e6', display:'grid', placeItems:'center', marginBottom:22 }}><Mail color="#c3912f"/></div>
        <h1 className="font-display" style={{ color:'#0a1628', fontSize:'1.8rem', marginBottom:8 }}>Forgot password?</h1>
        <p style={{ color:'#8694aa', fontSize:'.9rem', lineHeight:1.6, marginBottom:24 }}>Enter your account email. If it exists, we'll send a secure reset link.</p>
        {sent ? (
          <div role="status" style={{ padding:16, borderRadius:12, background:'#f0fdf4', color:'#166534', lineHeight:1.6 }}>
            If an account exists for that email, password reset instructions are on their way. Check your inbox.
          </div>
        ) : (
          <form onSubmit={submit} style={{ display:'grid', gap:14 }}>
            <label className="lbl" htmlFor="reset-email">Email address</label>
            <input id="reset-email" className="inp" type="email" required autoComplete="email" placeholder="you@example.com" value={email} onChange={e=>setEmail(e.target.value)} style={{ padding:13, borderRadius:12 }}/>
            <button className="btn btn-primary" type="submit" disabled={loading} style={{ padding:14, borderRadius:12, justifyContent:'center' }}>{loading ? 'Sending…' : <>Send reset link <Send size={15}/></>}</button>
          </form>
        )}
        <Link to="/login" style={{ display:'inline-flex', alignItems:'center', gap:8, marginTop:24, color:'#9a742b', textDecoration:'none', fontWeight:700, fontSize:'.88rem' }}><ArrowLeft size={15}/> Back to sign in</Link>
      </motion.section>
    </main>
  )
}
