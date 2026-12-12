import { useState, useEffect } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { motion, AnimatePresence } from 'framer-motion'
import { Building2, Heart, Eye, Plus, Trash2, Pencil, LogOut, LayoutDashboard, ChevronRight, AlertTriangle, Check, User, Phone, Mail, Lock, MessageSquare, Calendar } from 'lucide-react'
import API from '../api/api'
import { useAuth } from '../context/AuthContext'
import { fmtPrice, fmtDate } from '../utils/format'
import toast from 'react-hot-toast'

const TABS = [{ key:'overview',label:'Overview' },{ key:'listings',label:'My Listings' },{ key:'saved',label:'Saved' },{ key:'inquiries',label:'Inquiries' },{ key:'appointments',label:'Visits' },{ key:'profile',label:'Profile' }]

export default function Dashboard() {
  const { user, logout, updateUser } = useAuth()
  const navigate = useNavigate()
  const [tab, setTab]       = useState('overview')
  const [listings, setListings] = useState([])
  const [archivedListings, setArchivedListings] = useState([])
  const [loadArchived, setLoadArchived] = useState(false)
  const [restoringId, setRestoringId] = useState(null)
  const [saved, setSaved]   = useState([])
  const [inbox, setInbox] = useState([])
  const [sentInquiries, setSentInquiries] = useState([])
  const [inquiryMode, setInquiryMode] = useState('received')
  const [loadI, setLoadI] = useState(false)
  const [inquiriesLoaded, setInquiriesLoaded] = useState(false)
  const [appointments, setAppointments] = useState([])
  const [sentAppointments, setSentAppointments] = useState([])
  const [appointmentMode, setAppointmentMode] = useState('received')
  const [appointmentsLoaded, setAppointmentsLoaded] = useState(false)
  const [loadA, setLoadA] = useState(false)
  const [loadL, setLoadL]   = useState(false)
  const [loadS, setLoadS]   = useState(false)
  const [removingSavedId, setRemovingSavedId] = useState(null)
  const [delId, setDelId]   = useState(null)
  const [pForm, setPForm]   = useState({ username:user?.username||'', phone:user?.phone||'', bio:user?.bio||'' })
  const [pLoad, setPLoad]   = useState(false)
  const [avatarFile, setAvatarFile] = useState(null)
  const [avatarPreview, setAvatarPreview] = useState(user?.avatar || "")
  const [pw, setPw]         = useState({ old_password:'', new_password:'', confirm:'' })
  const [pwLoad, setPwLoad] = useState(false)

  // Keep the preview in sync when the authenticated profile loads or changes.
  useEffect(() => {
    if (!avatarFile) setAvatarPreview(user?.avatar || '')
  }, [user?.avatar, avatarFile])

  // Release temporary object URLs when a new preview replaces them or the page unmounts.
  useEffect(() => () => {
    if (avatarPreview.startsWith('blob:')) URL.revokeObjectURL(avatarPreview)
  }, [avatarPreview])

  useEffect(() => {
    if (tab==='listings' && !archivedListings.length) {
      setLoadArchived(true)
      API.get('/properties/my-listings/archived').then(r=>setArchivedListings(r.data)).catch(()=>toast.error('Could not load archived listings')).finally(()=>setLoadArchived(false))
    }
    if ((tab==='listings' || tab==='overview') && !listings.length) {
      setLoadL(true)
      API.get('/properties/my-listings').then(r=>setListings(r.data)).catch(()=>{}).finally(()=>setLoadL(false))
    }
    if ((tab==='saved' || tab==='overview') && !saved.length) {
      setLoadS(true)
      API.get('/properties/saved').then(r=>setSaved(r.data)).catch(()=>{}).finally(()=>setLoadS(false))
    }
    if (tab==='appointments' && !appointmentsLoaded) {
      setLoadA(true)
      Promise.all([API.get('/appointments/inbox'), API.get('/appointments/sent')])
        .then(([received, sent]) => { setAppointments(received.data); setSentAppointments(sent.data); setAppointmentsLoaded(true) })
        .catch(() => toast.error('Could not load visit requests'))
        .finally(() => setLoadA(false))
    }
    if (tab==='inquiries' && !inquiriesLoaded) {
      setLoadI(true)
      Promise.all([API.get('/inquiries/inbox'), API.get('/inquiries/sent')])
        .then(([received, sent]) => { setInbox(received.data); setSentInquiries(sent.data); setInquiriesLoaded(true) })
        .catch(() => toast.error('Could not load inquiries'))
        .finally(() => setLoadI(false))
    }
  }, [tab])

  const doDelete = async id => {
    const listing = listings.find(item => item.id === id)
    try {
      await API.delete(`/properties/delete/${id}`)
      setListings(items => items.filter(item => item.id !== id))
      if (listing) setArchivedListings(items => [listing, ...items.filter(item => item.id !== id)])
      toast.success('Listing archived')
    } catch { toast.error('Failed to archive listing') }
    setDelId(null)
  }

  const restoreListing = async id => {
    setRestoringId(id)
    try {
      const response = await API.post(`/properties/restore/${id}`)
      setArchivedListings(items => items.filter(item => item.id !== id))
      setListings(items => [response.data.property, ...items.filter(item => item.id !== id)])
      toast.success('Listing restored and visible again')
    } catch (error) {
      toast.error(error.response?.data?.message || 'Could not restore listing')
    } finally {
      setRestoringId(null)
    }
  }

  const removeSavedProperty = async id => {
    setRemovingSavedId(id)
    try {
      const response = await API.post(`/properties/save/${id}`)
      if (response.data.saved === false) {
        setSaved(items => items.filter(item => item.id !== id))
        toast.success('Removed from saved properties')
      } else {
        toast.error('Could not remove saved property')
      }
    } catch (error) {
      toast.error(error.response?.data?.message || 'Could not remove saved property')
    } finally {
      setRemovingSavedId(null)
    }
  }

  const saveProfile = async () => {
    setPLoad(true)
    try {
      const payload = { ...pForm }
      if (avatarFile) {
        const formData = new FormData()
        formData.append('image', avatarFile)
        formData.append('purpose', 'avatar')
        const uploaded = await API.post('/uploads/image', formData, { headers: { 'Content-Type': undefined } })
        payload.avatar_asset_id = uploaded.data.image.asset_id
      }
      const res = await API.put('/users/profile', payload)
      updateUser(res.data.user)
      setAvatarFile(null)
      setAvatarPreview(res.data.user.avatar || '')
      toast.success('Profile updated!')
    } catch (error) {
      toast.error(error.response?.data?.message || 'Profile update failed')
    } finally { setPLoad(false) }
  }

  const updateInquiryStatus = async (id, status) => {
    try {
      const res = await API.patch(`/inquiries/${id}/status`, { status })
      setInbox(items => items.map(item => item.id === id ? res.data.inquiry : item))
      toast.success('Inquiry updated')
    } catch (error) {
      toast.error(error.response?.data?.message || 'Could not update inquiry')
    }
  }

  const updateAppointment = async (id, action, proposedAt) => {
    try {
      const payload = { action }
      if (proposedAt) payload.proposed_at = proposedAt
      const response = await API.patch('/appointments/' + id, payload)
      setAppointments(items => items.map(item => item.id === id ? response.data.appointment : item))
      setSentAppointments(items => items.map(item => item.id === id ? response.data.appointment : item))
      toast.success('Visit request updated')
    } catch (error) { toast.error(error.response?.data?.message || 'Could not update visit request') }
  }
  const proposeNewVisitTime = id => {
    const value = window.prompt('Enter new date and time, for example 2026-12-20T15:00')
    if (!value) return
    const date = new Date(value)
    if (Number.isNaN(date.getTime()) || date <= new Date()) { toast.error('Enter a valid future date and time'); return }
    updateAppointment(id, 'propose_reschedule', date.toISOString())
  }
  const changePw = async () => {
    if (pw.new_password!==pw.confirm) { toast.error("Passwords don't match"); return }
    if (pw.new_password.length<8) { toast.error('Password must be at least 8 characters'); return }
    setPwLoad(true)
    try {
      await API.put('/users/change-password',{ old_password:pw.old_password, new_password:pw.new_password })
      setPw({ old_password:'', new_password:'', confirm:'' })
      await logout()
      toast.success('Password updated. Please sign in again.')
      navigate('/login')
    }
    catch(ex) { toast.error(ex.response?.data?.message||'Failed') } finally { setPwLoad(false) }
  }

  const stats = [
    { label:'Total Listings', value:user?.total_properties||0, color:'#f5c842', Icon:Building2 },
    { label:'Saved',          value:saved.length,              color:'#f43f5e', Icon:Heart },
    { label:'Total Views',    value:listings.reduce((a,b)=>a+(b.views||0),0), color:'#3b82f6', Icon:Eye },
  ]

  return (
    <div style={{ background:'#f7f8fc', minHeight:'100vh', paddingTop:72 }}>
      <div style={{ maxWidth:1280, margin:'0 auto', padding:'36px 24px' }}>

        {/* Header */}
        <div style={{ display:'flex', alignItems:'center', justifyContent:'space-between', flexWrap:'wrap', gap:14, marginBottom:32 }}>
          <div>
            <span className="eyebrow" style={{ marginBottom:6, display:'inline-flex' }}>Dashboard</span>
            <h1 className="font-display" style={{ fontSize:'clamp(1.6rem,3vw,2.2rem)', fontWeight:700, color:'#0a1628' }}>
              Welcome back, {user?.username?.split(' ')[0]} 👋
            </h1>
          </div>
          <Link to="/add-property" style={{ textDecoration:'none' }}>
            <motion.button whileHover={{ scale:1.02 }} whileTap={{ scale:0.97 }}
              className="btn btn-primary" style={{ padding:'11px 22px', borderRadius:14, border:'none', cursor:'pointer', gap:8, fontSize:'0.875rem' }}>
              <Plus size={15} /> New Listing
            </motion.button>
          </Link>
        </div>

        {/* Tabs */}
        <div style={{ display:'flex', gap:4, padding:6, background:'#fff', border:'1px solid #1e1e2c', borderRadius:18, width:'fit-content', marginBottom:32 }}>
          {TABS.map(t => (
            <button key={t.key} onClick={() => setTab(t.key)}
              style={{ padding:'9px 20px', borderRadius:13, fontSize:'0.875rem', fontWeight:500, background:tab===t.key?'linear-gradient(135deg,#ffe566,#f5c842)':'transparent', color:tab===t.key?'#f7f8fc':'#8694aa', border:'none', cursor:'pointer', transition:'all 0.25s' }}>
              {t.label}
            </button>
          ))}
        </div>

        {/* OVERVIEW */}
        {tab==='overview' && (
          <motion.div initial={{ opacity:0 }} animate={{ opacity:1 }}>
            <div style={{ display:'grid', gridTemplateColumns:'repeat(auto-fit,minmax(200px,1fr))', gap:16, marginBottom:24 }}>
              {stats.map((s,i) => (
                <motion.div key={s.label} initial={{ opacity:0, y:16 }} animate={{ opacity:1, y:0 }} transition={{ delay:i*0.07 }}
                  className="card" style={{ borderRadius:20, padding:'24px 20px' }}>
                  <div style={{ width:40, height:40, borderRadius:12, background:`${s.color}18`, border:`1px solid ${s.color}28`, display:'flex', alignItems:'center', justifyContent:'center', marginBottom:16 }}>
                    <s.Icon size={18} style={{ color:s.color }} />
                  </div>
                  <p style={{ fontFamily:'Cormorant Garamond,serif', fontSize:'2.4rem', fontWeight:700, color:s.color, lineHeight:1 }}>{s.value}</p>
                  <p style={{ fontSize:'0.82rem', color:'#8694aa', marginTop:4 }}>{s.label}</p>
                </motion.div>
              ))}
            </div>

            {/* Profile card */}
            <div className="card" style={{ borderRadius:20, padding:'20px 22px', display:'flex', alignItems:'center', justifyContent:'space-between', flexWrap:'wrap', gap:16, marginBottom:20 }}>
              <div style={{ display:'flex', alignItems:'center', gap:14 }}>
                <div style={{ width:54, height:54, borderRadius:14, overflow:'hidden', background:'linear-gradient(135deg,#ffe566,#f5c842)', display:'flex', alignItems:'center', justifyContent:'center', fontFamily:'Cormorant Garamond,serif', fontSize:'1.6rem', fontWeight:700, color:'#f7f8fc', flexShrink:0 }}>
                  {user?.avatar ? <img src={user.avatar} alt="" style={{ width:'100%', height:'100%', objectFit:'cover' }} /> : user?.username?.[0]?.toUpperCase()}
                </div>
                <div>
                  <p style={{ fontWeight:600, color:'#0a1628' }}>{user?.username}</p>
                  <p style={{ fontSize:'0.82rem', color:'#8694aa' }}>{user?.email}</p>
                  {user?.phone && <p style={{ fontSize:'0.78rem', color:'#cdd3e0', marginTop:2 }}>{user.phone}</p>}
                </div>
              </div>
              <button onClick={()=>setTab('profile')} style={{ display:'flex', alignItems:'center', gap:5, background:'none', border:'none', cursor:'pointer', color:'#d4a843', fontSize:'0.85rem', fontWeight:500 }}>
                Edit Profile <ChevronRight size={13} />
              </button>
            </div>

            {/* Quick actions */}
            <div style={{ display:'grid', gridTemplateColumns:'repeat(auto-fill,minmax(140px,1fr))', gap:12 }}>
              {[
                { label:'Add Listing',   Icon:Plus,          action:()=>navigate('/add-property'), color:'#f5c842' },
                { label:'My Listings',   Icon:Building2,     action:()=>setTab('listings'),         color:'#a78bfa' },
                { label:'Saved',         Icon:Heart,         action:()=>setTab('saved'),            color:'#f43f5e' },
                { label:'Inquiries',    Icon:MessageSquare, action:()=>setTab('inquiries'),       color:'#0ea5e9' },
                { label:'Sign Out',      Icon:LogOut,        action:()=>{ logout(); navigate('/') }, color:'#f43f5e', danger:true },
              ].map(item => (
                <motion.button key={item.label} whileHover={{ scale:1.02 }} whileTap={{ scale:0.97 }} onClick={item.action}
                  style={{ padding:'18px 12px', borderRadius:18, background:item.danger?'rgba(244,63,94,0.06)':'rgba(255,255,255,0.03)', border:item.danger?'1px solid rgba(244,63,94,0.18)':'1px solid #1e1e2c', cursor:'pointer', display:'flex', flexDirection:'column', alignItems:'center', gap:10 }}>
                  <div style={{ width:36, height:36, borderRadius:11, background:`${item.color}18`, display:'flex', alignItems:'center', justifyContent:'center' }}>
                    <item.Icon size={17} style={{ color:item.color }} />
                  </div>
                  <span style={{ fontSize:'0.78rem', fontWeight:500, color:item.danger?'#f43f5e':'#4a5568' }}>{item.label}</span>
                </motion.button>
              ))}
            </div>
          </motion.div>
        )}

        {/* LISTINGS */}
        {tab==='listings' && (
          <motion.div initial={{ opacity:0 }} animate={{ opacity:1 }}>
            {loadL ? (
              <div style={{ display:'flex', flexDirection:'column', gap:10 }}>
                {[1,2,3].map(i => <div key={i} className="skel" style={{ height:72, borderRadius:16 }} />)}
              </div>
            ) : listings.length===0 ? (
              <div style={{ textAlign:'center', padding:'80px 0' }}>
                <Building2 size={48} style={{ color:'#cdd3e0', margin:'0 auto 14px' }} />
                <h3 className="font-display" style={{ fontSize:'1.4rem', color:'#0a1628', marginBottom:10 }}>No listings yet</h3>
                <p style={{ color:'#8694aa', marginBottom:20 }}>Start listing your first property today.</p>
                <Link to="/add-property"><button className="btn btn-primary" style={{ padding:'11px 24px', borderRadius:14, border:'none', cursor:'pointer' }}>Add Property</button></Link>
              </div>
            ) : (
              <div style={{ display:'flex', flexDirection:'column', gap:10 }}>
                {listings.map((l,i) => (
                  <motion.div key={l.id} initial={{ opacity:0, y:10 }} animate={{ opacity:1, y:0 }} transition={{ delay:i*0.04 }}
                    className="card" style={{ borderRadius:18, padding:'16px 18px', display:'flex', alignItems:'center', gap:14 }}>
                    <div style={{ width:44, height:44, borderRadius:12, background:'rgba(245,200,66,0.08)', border:'1px solid rgba(245,200,66,0.15)', display:'flex', alignItems:'center', justifyContent:'center', flexShrink:0 }}>
                      <Building2 size={18} style={{ color:'#f5c842' }} />
                    </div>
                    <div style={{ flex:1, minWidth:0 }}>
                      <p style={{ fontWeight:500, fontSize:'0.875rem', color:'#0a1628', overflow:'hidden', textOverflow:'ellipsis', whiteSpace:'nowrap' }}>{l.title}</p>
                      <p style={{ fontSize:'0.75rem', color:'#8694aa', marginTop:2 }}>
                        {l.city} · {l.property_type} · <span style={{ color:'#d4a843' }}>{fmtPrice(l.price)}</span>
                      </p>
                    </div>
                    <div style={{ display:'flex', alignItems:'center', gap:5, fontSize:'0.75rem', color:'#cdd3e0', flexShrink:0 }}>
                      <Eye size={12} /> {l.views}
                    </div>
                    <div style={{ display:'flex', gap:8, flexShrink:0 }}>
                      <Link to={`/properties/${l.id}`}>
                        <motion.button whileTap={{ scale:0.9 }} style={{ width:34, height:34, borderRadius:10, background:'rgba(255,255,255,0.04)', border:'1px solid #1e1e2c', cursor:'pointer', display:'flex', alignItems:'center', justifyContent:'center', color:'#8694aa' }}>
                          <Eye size={14} />
                        </motion.button>
                      </Link>
                      <Link to={`/edit-property/${l.id}`} aria-label={`Edit ${l.title}`}>
                        <motion.button whileTap={{ scale:0.9 }} style={{ width:34, height:34, borderRadius:10, background:'rgba(245,200,66,0.08)', border:'1px solid rgba(245,200,66,0.2)', cursor:'pointer', display:'flex', alignItems:'center', justifyContent:'center', color:'#d4a843' }}>
                          <Pencil size={14} />
                        </motion.button>
                      </Link>
                      <motion.button whileTap={{ scale:0.9 }} onClick={() => setDelId(l.id)}
                        style={{ width:34, height:34, borderRadius:10, background:'rgba(244,63,94,0.08)', border:'1px solid rgba(244,63,94,0.2)', cursor:'pointer', display:'flex', alignItems:'center', justifyContent:'center', color:'#f43f5e' }}>
                        <Trash2 size={14} />
                      </motion.button>
                    </div>
                  </motion.div>
                ))}
              </div>
            )}
          </motion.div>
        )}

        {/* ARCHIVED LISTINGS */}
        {tab==='listings' && (
          <section style={{ marginTop:28 }}>
            <div style={{ display:'flex', alignItems:'center', justifyContent:'space-between', gap:12, marginBottom:14 }}>
              <div>
                <h2 className="font-display" style={{ fontSize:'1.35rem', color:'#0a1628' }}>Archived Listings</h2>
                <p style={{ color:'#8694aa', fontSize:'.8rem', marginTop:3 }}>Only you can see these. Restore a listing to make it public again.</p>
              </div>
              <span style={{ color:'#8694aa', fontSize:'.8rem' }}>{archivedListings.length} archived</span>
            </div>
            {loadArchived ? (
              <div className="skel" style={{ height:70, borderRadius:16 }} />
            ) : archivedListings.length === 0 ? (
              <p style={{ color:'#8694aa', fontSize:'.85rem', padding:'14px 0' }}>No archived listings.</p>
            ) : (
              <div style={{ display:'flex', flexDirection:'column', gap:10 }}>
                {archivedListings.map(item => (
                  <div key={item.id} className="card" style={{ borderRadius:16, padding:'14px 18px', display:'flex', alignItems:'center', justifyContent:'space-between', gap:14, flexWrap:'wrap' }}>
                    <div style={{ minWidth:0, flex:1 }}>
                      <p style={{ color:'#0a1628', fontWeight:600, overflow:'hidden', textOverflow:'ellipsis', whiteSpace:'nowrap' }}>{item.title}</p>
                      <p style={{ color:'#8694aa', fontSize:'.78rem', marginTop:3 }}>{item.city} · {item.property_type} · {fmtPrice(item.price)}</p>
                    </div>
                    {item.can_restore === false ? (
                      <span style={{ color:'#b45309', fontSize:'.78rem' }}>Unavailable by administrator — contact support</span>
                    ) : (
                      <button onClick={() => restoreListing(item.id)} disabled={restoringId===item.id}
                        className="btn btn-outline-amber" style={{ padding:'8px 13px', borderRadius:10, cursor:restoringId===item.id?'wait':'pointer', opacity:restoringId===item.id ? 0.6 : 1 }}>
                        {restoringId===item.id ? 'Restoring…' : 'Restore Listing'}
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>
        )}

        {/* SAVED */}
        {tab==='saved' && (
          <motion.div initial={{ opacity:0 }} animate={{ opacity:1 }}>
            {loadS ? (
              <div style={{ display:'grid', gridTemplateColumns:'repeat(auto-fill,minmax(280px,1fr))', gap:14 }}>
                {[1,2].map(i => <div key={i} className="skel" style={{ height:80, borderRadius:16 }} />)}
              </div>
            ) : saved.length===0 ? (
              <div style={{ textAlign:'center', padding:'80px 0' }}>
                <Heart size={48} style={{ color:'#cdd3e0', margin:'0 auto 14px' }} />
                <h3 className="font-display" style={{ fontSize:'1.4rem', color:'#0a1628', marginBottom:10 }}>Nothing saved yet</h3>
                <p style={{ color:'#8694aa', marginBottom:20 }}>Browse properties and save your favourites.</p>
                <Link to="/properties"><button className="btn btn-primary" style={{ padding:'11px 24px', borderRadius:14, border:'none', cursor:'pointer' }}>Browse Properties</button></Link>
              </div>
            ) : (
              <div style={{ display:'grid', gridTemplateColumns:'repeat(auto-fill,minmax(280px,1fr))', gap:14 }}>
                {saved.map((p,i) => (
                  <motion.div key={p.id} initial={{ opacity:0, y:10 }} animate={{ opacity:1, y:0 }} transition={{ delay:i*0.05 }}
                    className="card" style={{ borderRadius:18, padding:'16px 18px', display:'flex', alignItems:'center', gap:12 }}>
                    <div style={{ width:40, height:40, borderRadius:11, background:'rgba(244,63,94,0.08)', border:'1px solid rgba(244,63,94,0.15)', display:'flex', alignItems:'center', justifyContent:'center', flexShrink:0 }}>
                      <Heart size={17} style={{ color:'#f43f5e' }} fill="#f43f5e" />
                    </div>
                    <div style={{ flex:1, minWidth:0 }}>
                      <p style={{ fontWeight:500, fontSize:'0.875rem', color:'#0a1628', overflow:'hidden', textOverflow:'ellipsis', whiteSpace:'nowrap' }}>{p.title}</p>
                      <p style={{ fontSize:'0.75rem', color:'#8694aa', marginTop:2 }}>{p.city} · <span style={{ color:'#d4a843' }}>{fmtPrice(p.price)}</span></p>
                    </div>
                    <Link to={`/properties/${p.id}`}>
                      <button style={{ padding:'6px 12px', borderRadius:10, background:'rgba(255,255,255,0.04)', border:'1px solid #1e1e2c', cursor:'pointer', color:'#4a5568', fontSize:'0.78rem' }}>View</button>
                    </Link>
                    <button onClick={() => removeSavedProperty(p.id)} disabled={removingSavedId===p.id}
                      style={{ padding:'6px 10px', borderRadius:10, background:'rgba(244,63,94,0.08)', border:'1px solid rgba(244,63,94,0.2)', cursor:removingSavedId===p.id?'wait':'pointer', color:'#e11d48', fontSize:'0.78rem', opacity:removingSavedId===p.id?0.6:1 }}>
                      {removingSavedId===p.id ? 'Removing…' : 'Remove'}
                    </button>
                  </motion.div>
                ))}
              </div>
            )}
          </motion.div>
        )}

        {/* INQUIRIES */}
        {tab==='inquiries' && (
          <motion.div initial={{ opacity:0 }} animate={{ opacity:1 }}>
            <div style={{ display:'flex', gap:8, marginBottom:20 }}>
              {[['received','Received'],['sent','Sent']].map(([key,label]) => (
                <button key={key} onClick={() => setInquiryMode(key)}
                  style={{ padding:'10px 18px', borderRadius:12, border:'1px solid #e4e8f0', cursor:'pointer',
                    background:inquiryMode===key?'#0a1628':'#fff', color:inquiryMode===key?'#fff':'#4a5568' }}>
                  {label} {key==='received' ? `(${inbox.length})` : `(${sentInquiries.length})`}
                </button>
              ))}
            </div>
            {loadI ? (
              <div className="skel" style={{ height:100, borderRadius:16 }} />
            ) : (inquiryMode==='received' ? inbox : sentInquiries).length===0 ? (
              <div style={{ textAlign:'center', padding:'64px 0' }}>
                <MessageSquare size={42} style={{ color:'#cdd3e0', margin:'0 auto 14px' }} />
                <h3 className="font-display" style={{ fontSize:'1.3rem', color:'#0a1628', marginBottom:8 }}>No inquiries yet</h3>
                <p style={{ color:'#8694aa' }}>{inquiryMode==='received' ? 'Messages from interested buyers will appear here.' : 'Your property enquiries will appear here.'}</p>
              </div>
            ) : (
              <div style={{ display:'flex', flexDirection:'column', gap:12 }}>
                {(inquiryMode==='received' ? inbox : sentInquiries).map(item => (
                  <div key={item.id} className="card" style={{ borderRadius:18, padding:20 }}>
                    <div style={{ display:'flex', justifyContent:'space-between', alignItems:'flex-start', gap:12, flexWrap:'wrap', marginBottom:10 }}>
                      <div>
                        <p style={{ fontWeight:700, color:'#0a1628' }}>{item.property?.title || 'Property enquiry'}</p>
                        <p style={{ fontSize:'0.78rem', color:'#8694aa', marginTop:3 }}>
                          {inquiryMode==='received' ? `From ${item.buyer?.username}` : `To ${item.seller?.username}`} · {fmtDate(item.created_at)}
                        </p>
                      </div>
                      <span style={{ fontSize:'0.72rem', textTransform:'capitalize', borderRadius:20, padding:'5px 10px', background:'#f1f5f9', color:'#475569' }}>{item.status}</span>
                    </div>
                    <p style={{ color:'#4a5568', lineHeight:1.7, whiteSpace:'pre-wrap', overflowWrap:'anywhere' }}>{item.message}</p>
                    {inquiryMode==='received' && item.status!=='closed' && (
                      <div style={{ display:'flex', gap:8, marginTop:14 }}>
                        {item.status==='new' && <button onClick={() => updateInquiryStatus(item.id,'contacted')} className="btn btn-primary" style={{ padding:'8px 14px', borderRadius:10 }}>Mark Contacted</button>}
                        <button onClick={() => updateInquiryStatus(item.id,'closed')} className="btn btn-outline-amber" style={{ padding:'8px 14px', borderRadius:10 }}>Close Inquiry</button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </motion.div>
        )}


        {/* PROPERTY VISITS */}
        {tab==='appointments' && (
          <motion.div initial={{ opacity:0 }} animate={{ opacity:1 }}>
            <div style={{ display:'flex', gap:8, marginBottom:20 }}>
              <button onClick={() => setAppointmentMode('received')} className="btn btn-outline-amber">Received ({appointments.length})</button>
              <button onClick={() => setAppointmentMode('sent')} className="btn btn-outline-amber">Requested by me ({sentAppointments.length})</button>
            </div>
            {loadA ? <div className="skel" style={{ height:100, borderRadius:16 }} /> : (
              <div style={{ display:'flex', flexDirection:'column', gap:12 }}>
                {(appointmentMode==='received' ? appointments : sentAppointments).length === 0 ? (
                  <div className="card" style={{ textAlign:'center', padding:40, borderRadius:18 }}>
                    <Calendar size={36} style={{ color:'#cdd3e0', margin:'0 auto 12px' }} />
                    <h3 style={{ color:'#0a1628' }}>No visit requests yet</h3>
                  </div>
                ) : (appointmentMode==='received' ? appointments : sentAppointments).map(item => (
                  <div key={item.id} className="card" style={{ borderRadius:18, padding:20 }}>
                    <div style={{ display:'flex', justifyContent:'space-between', gap:12, flexWrap:'wrap' }}>
                      <div>
                        <strong style={{ color:'#0a1628' }}>{item.property?.title || 'Property visit'}</strong>
                        <p style={{ color:'#8694aa', fontSize:13, marginTop:5 }}>
                          {appointmentMode==='received' ? 'From ' + item.buyer?.username : 'Owner: ' + item.seller?.username} · {item.property?.city} · {fmtDate(item.scheduled_at)}
                        </p>
                      </div>
                      <span style={{ color:'#475569', background:'#f1f5f9', borderRadius:20, padding:'5px 10px', fontSize:12 }}>{item.status.replaceAll('_',' ')}</span>
                    </div>
                    {item.note && <p style={{ color:'#4a5568', marginTop:10 }}>{item.note}</p>}
                    {item.proposed_at && <p style={{ color:'#b78b27', marginTop:10 }}>Suggested time: {fmtDate(item.proposed_at)}</p>}
                    <div style={{ display:'flex', gap:8, flexWrap:'wrap', marginTop:14 }}>
                      {appointmentMode==='received' && item.status==='requested' && item.property?.is_available !== false && <>
                        <button onClick={() => updateAppointment(item.id,'accept')} className="btn btn-primary">Accept</button>
                        <button onClick={() => updateAppointment(item.id,'reject')} className="btn btn-outline-amber">Decline</button>
                        <button onClick={() => proposeNewVisitTime(item.id)} className="btn btn-outline-amber">Suggest another time</button>
                      </>}
                      {appointmentMode==='received' && item.status==='requested' && item.property?.is_available === false && <>
                        <p style={{ color:'#b45309', fontSize:13, marginTop:8 }}>This listing is archived. You can decline this pending visit, but cannot accept or reschedule it.</p>
                        <button onClick={() => updateAppointment(item.id,'reject')} className="btn btn-outline-amber">Decline</button>
                      </>}
                      {appointmentMode==='sent' && item.status==='reschedule_proposed' && item.property?.is_available !== false && <button onClick={() => updateAppointment(item.id,'accept_proposal')} className="btn btn-primary">Accept new time</button>}
                      {appointmentMode==='sent' && item.status==='reschedule_proposed' && item.property?.is_available === false && <p style={{ color:'#b45309', fontSize:13, marginTop:8 }}>This listing is archived. The proposed visit time can no longer be accepted.</p>}
                      {appointmentMode==='sent' && ['requested','accepted','reschedule_proposed'].includes(item.status) && <button onClick={() => updateAppointment(item.id,'cancel')} className="btn btn-outline-amber">Cancel visit</button>}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </motion.div>
        )}

        {/* PROFILE */}
        {tab==='profile' && (
          <motion.div initial={{ opacity:0 }} animate={{ opacity:1 }} style={{ maxWidth:480, display:'flex', flexDirection:'column', gap:20 }}>
            <div className="card" style={{ borderRadius:22, padding:28 }}>
              <h2 className="font-display" style={{ fontSize:'1.35rem', fontWeight:700, color:'#0a1628', marginBottom:20 }}>Edit Profile</h2>
              <div style={{ display:'flex', flexDirection:'column', gap:14 }}>
                {[
                  { label:'Full Name', key:'username', Icon:User,  placeholder:'Your name' },
                  { label:'Phone',     key:'phone',    Icon:Phone, placeholder:'+91 98765 43210' },
                ].map(({label,key,Icon,placeholder}) => (
                  <div key={key}>
                    <label className="lbl">{label}</label>
                    <div style={{ position:'relative' }}>
                      <Icon size={14} style={{ position:'absolute', left:13, top:'50%', transform:'translateY(-50%)', color:'#cdd3e0' }} />
                      <input type="text" placeholder={placeholder} value={pForm[key]}
                        onChange={e => setPForm(p=>({...p,[key]:e.target.value}))}
                        className="inp" style={{ padding:'12px 14px 12px 38px', borderRadius:14 }} />
                    </div>
                  </div>
                ))}
                <div>
                  <label className="lbl">Bio</label>
                  <textarea placeholder="Tell something about yourself…" value={pForm.bio}
                    onChange={e => setPForm(p=>({...p,bio:e.target.value}))} rows={3}
                    className="inp" style={{ padding:'12px 14px', borderRadius:14, resize:'none' }} />
                </div>
                <div>
                  <label className="lbl">Profile Photo</label>
                  <div style={{ display:'flex', alignItems:'center', gap:14, marginBottom:10 }}>
                    <div style={{ width:64, height:64, borderRadius:16, overflow:'hidden', background:'linear-gradient(135deg,#ffe566,#f5c842)', display:'flex', alignItems:'center', justifyContent:'center', color:'#fff', fontSize:'1.5rem', fontWeight:700 }}>
                      {avatarPreview ? <img src={avatarPreview} alt="Profile preview" style={{ width:'100%', height:'100%', objectFit:'cover' }} /> : user?.username?.[0]?.toUpperCase()}
                    </div>
                    <input type="file" accept="image/jpeg,image/png,image/webp" onChange={e => {
                      const file = e.target.files?.[0]
                      if (!file) return
                      if (file.size > 5 * 1024 * 1024) { toast.error('Image must be 5 MB or smaller'); e.target.value = ''; return }
                      setAvatarFile(file)
                      setAvatarPreview(URL.createObjectURL(file))
                    }} />
                  </div>
                  <p style={{ fontSize:'0.75rem', color:'#8694aa' }}>JPEG, PNG or WebP · Maximum 5 MB.</p>
                </div>
                <div style={{ display:'flex', alignItems:'center', gap:8, fontSize:'0.78rem', color:'#cdd3e0' }}>
                  <Mail size={12} /> {user?.email} (cannot be changed)
                </div>
                <motion.button whileHover={{ scale:1.01 }} whileTap={{ scale:0.98 }} onClick={saveProfile} disabled={pLoad}
                  className="btn btn-primary" style={{ padding:'12px', borderRadius:14, border:'none', cursor:'pointer', gap:8, opacity:pLoad?0.7:1 }}>
                  {pLoad?<div style={{ width:16,height:16,borderRadius:'50%',border:'2px solid rgba(0,0,0,0.25)',borderTopColor:'#f7f8fc',animation:'spin 0.8s linear infinite' }}/>:<><Check size={14}/> Save Changes</>}
                </motion.button>
              </div>
            </div>

            <div className="card" style={{ borderRadius:22, padding:28 }}>
              <h2 className="font-display" style={{ fontSize:'1.35rem', fontWeight:700, color:'#0a1628', marginBottom:20 }}>Change Password</h2>
              <div style={{ display:'flex', flexDirection:'column', gap:14 }}>
                {[['Current Password','old_password'],['New Password','new_password'],['Confirm New Password','confirm']].map(([l,k]) => (
                  <div key={k}>
                    <label className="lbl">{l}</label>
                    <div style={{ position:'relative' }}>
                      <Lock size={14} style={{ position:'absolute', left:13, top:'50%', transform:'translateY(-50%)', color:'#cdd3e0' }} />
                      <input type="password" placeholder="••••••••" value={pw[k]}
                        onChange={e => setPw(p=>({...p,[k]:e.target.value}))}
                        className="inp" style={{ padding:'12px 14px 12px 38px', borderRadius:14 }} />
                    </div>
                  </div>
                ))}
                <motion.button whileHover={{ scale:1.01 }} onClick={changePw} disabled={pwLoad}
                  className="btn btn-outline-amber" style={{ padding:'12px', borderRadius:14, cursor:'pointer', opacity:pwLoad?0.7:1 }}>
                  {pwLoad?'Updating…':'Update Password'}
                </motion.button>
              </div>
            </div>
          </motion.div>
        )}
      </div>

      {/* Delete Modal */}
      <AnimatePresence>
        {delId && (
          <motion.div initial={{ opacity:0 }} animate={{ opacity:1 }} exit={{ opacity:0 }}
            style={{ position:'fixed', inset:0, zIndex:800, display:'flex', alignItems:'center', justifyContent:'center', padding:24, background:'rgba(0,0,0,0.75)', backdropFilter:'blur(6px)' }}
            onClick={() => setDelId(null)}>
            <motion.div initial={{ scale:0.88, opacity:0 }} animate={{ scale:1, opacity:1 }} exit={{ scale:0.88, opacity:0 }}
              style={{ background:'#fff', border:'1px solid #1e1e2c', borderRadius:24, padding:36, maxWidth:360, width:'100%', textAlign:'center' }}
              onClick={e=>e.stopPropagation()}>
              <div style={{ width:52, height:52, borderRadius:16, background:'rgba(244,63,94,0.12)', border:'1px solid rgba(244,63,94,0.25)', display:'flex', alignItems:'center', justifyContent:'center', margin:'0 auto 18px' }}>
                <AlertTriangle size={24} style={{ color:'#f43f5e' }} />
              </div>
              <h3 className="font-display" style={{ fontSize:'1.3rem', fontWeight:700, color:'#0a1628', marginBottom:8 }}>Remove Listing?</h3>
              <p style={{ fontSize:'0.85rem', color:'#8694aa', marginBottom:24, lineHeight:1.6 }}>The listing will be hidden from public search and your active listings. Existing inquiries and moderation history will be preserved.</p>
              <div style={{ display:'flex', gap:10 }}>
                <button onClick={()=>setDelId(null)} style={{ flex:1, padding:'12px', borderRadius:14, background:'rgba(255,255,255,0.05)', border:'1px solid #1e1e2c', cursor:'pointer', color:'#4a5568', fontSize:'0.875rem' }}>Cancel</button>
                <button onClick={()=>doDelete(delId)} style={{ flex:1, padding:'12px', borderRadius:14, background:'rgba(244,63,94,0.14)', border:'1px solid rgba(244,63,94,0.3)', cursor:'pointer', color:'#f43f5e', fontSize:'0.875rem', fontWeight:600 }}>Delete</button>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}
