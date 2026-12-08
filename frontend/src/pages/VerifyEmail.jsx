import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { motion } from 'framer-motion'
import { CheckCircle2, MailCheck } from 'lucide-react'
import API from '../api/api'

export default function VerifyEmail() {
  const [params] = useSearchParams()
  const token = params.get('token')
  const [status, setStatus] = useState(token ? 'loading' : 'idle')
  const verificationRequest = useRef(null)
  const [email, setEmail] = useState('')
  const [sending, setSending] = useState(false)

  useEffect(() => {
    if (!token) return
    let active = true
    // React StrictMode replays effects in development. Share the same request
    // promise across the replay so the single-use token is not consumed twice
    // and the second effect can still update the UI.
    if (!verificationRequest.current || verificationRequest.current.token !== token) {
      verificationRequest.current = {
        token,
        promise: API.post('/auth/verify-email', { token }),
      }
    }
    verificationRequest.current.promise
      .then(() => { if (active) setStatus('success') })
      .catch(error => { if (active) setStatus(error.response?.data?.message || 'invalid') })
    return () => { active = false }
  }, [token])

  const resend = async event => {
    event.preventDefault()
    setSending(true)
    try {
      const response = await API.post('/auth/resend-verification', { email })
      setStatus(response.data.message)
    } catch (error) {
      setStatus(error.response?.data?.message || 'Email service is temporarily unavailable.')
    } finally {
      setSending(false)
    }
  }

  return (
    <main style={{ minHeight:'75vh', display:'grid', placeItems:'center', padding:'48px 20px', background:'#f7f8fc' }}>
      <motion.section initial={{ opacity:0, y:18 }} animate={{ opacity:1, y:0 }} style={{ width:'100%', maxWidth:460, background:'#fff', borderRadius:22, padding:32, boxShadow:'0 18px 55px rgba(10,22,40,.08)' }}>
        <div style={{ width:52, height:52, borderRadius:16, background:'#fff7e6', display:'grid', placeItems:'center', marginBottom:22 }}><MailCheck color="#c3912f" size={25}/></div>
        <h1 className="font-display" style={{ color:'#0a1628', fontSize:'1.8rem', marginBottom:10 }}>Email verification</h1>
        {status === 'loading' && <p style={{ color:'#8694aa' }}>Checking your secure verification link…</p>}
        {status === 'success' && <div role="status" style={{ color:'#166534', lineHeight:1.7 }}><CheckCircle2 size={22}/> Your email is verified. You can now sign in to EstateX.</div>}
        {status !== 'loading' && status !== 'success' && (
          <>
            <p style={{ color:'#8694aa', lineHeight:1.7, marginBottom:20 }}>{token ? String(status) : 'Enter the email address you used to create your account and we can send another verification link.'}</p>
            <form onSubmit={resend} style={{ display:'grid', gap:12 }}>
              <label className="lbl" htmlFor="verify-email">Email address</label>
              <input id="verify-email" className="inp" type="email" required autoComplete="email" value={email} onChange={e=>setEmail(e.target.value)} placeholder="you@example.com" style={{ padding:13, borderRadius:12 }}/>
              <button className="btn btn-primary" type="submit" disabled={sending} style={{ padding:14, borderRadius:12, justifyContent:'center' }}>{sending ? 'Sending…' : 'Resend verification email'}</button>
            </form>
          </>
        )}
        <Link to="/login" style={{ display:'inline-block', marginTop:24, color:'#9a742b', textDecoration:'none', fontWeight:700 }}>Continue to sign in →</Link>
      </motion.section>
    </main>
  )
}
