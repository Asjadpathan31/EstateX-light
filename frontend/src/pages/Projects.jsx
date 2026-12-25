import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { motion } from 'framer-motion'
import { Building2, MapPin, Search, ShieldCheck, CalendarDays, RefreshCw, ArrowRight } from 'lucide-react'
import API from '../api/api'

const STATUSES = [
  ['under_construction', 'Under construction'],
  ['ready', 'Ready to move'],
  ['new_launch', 'New launch'],
  ['pre_launch', 'Pre-launch'],
  ['completed', 'Completed'],
]
const OFFERS = [['sale', 'For sale'], ['rent', 'For rent'], ['prebooking', 'Pre-booking']]

function money(value) {
  if (value === null || value === undefined || value === '') return 'Price on request'
  return new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 }).format(value)
}
function dateLabel(value) {
  if (!value) return 'Not disclosed'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? 'Not disclosed' : date.toLocaleDateString('en-IN', { month: 'short', year: 'numeric' })
}
function dateTimeLabel(value) {
  if (!value) return 'Unknown date'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? 'Unknown date' : date.toLocaleDateString('en-IN', { day:'numeric', month:'short', year:'numeric' })
}
function statusLabel(value) {
  return STATUSES.find(([key]) => key === value)?.[1] || 'Status not confirmed'
}

function Offer({ offer }) {
  const available = offer.availability_status === 'available'
  const unavailable = offer.availability_status === 'unavailable'
  const availability = available ? 'Availability confirmed' : unavailable ? 'Reported unavailable' : 'Availability not confirmed'
  return (
    <div style={{ borderTop:'1px solid #edf0f5', paddingTop:13, marginTop:13 }}>
      <div style={{ display:'flex', justifyContent:'space-between', alignItems:'center', gap:8, flexWrap:'wrap' }}>
        <span style={{ fontSize:'.78rem', fontWeight:700, color:'#162d55' }}>
          {offer.offer_type === 'sale' ? 'Sale' : offer.offer_type === 'rent' ? 'Rental' : 'Pre-booking'} · {offer.configuration}
        </span>
        <span className={available ? 'badge badge-green' : 'badge badge-navy'}>{availability}</span>
      </div>
      <p className="price" style={{ fontSize:'1.1rem', marginTop:8 }}>
        {offer.offer_type === 'rent'
          ? (offer.monthly_rent ? money(offer.monthly_rent) + ' / month' : 'Rent on request')
          : offer.price_min || offer.price_max
            ? offer.price_min && offer.price_max && offer.price_min !== offer.price_max
              ? money(offer.price_min) + ' – ' + money(offer.price_max)
              : money(offer.price_min || offer.price_max)
            : 'Price on request'}
      </p>
      {offer.availability_is_stale && offer.availability_checked_at && <p style={{ color:'#8694aa', fontSize:'.72rem', marginTop:4 }}>Availability check is older than 7 days. Confirm directly before making a decision.</p>}
      {offer.availability_is_stale && !offer.availability_checked_at && <p style={{ color:'#8694aa', fontSize:'.72rem', marginTop:4 }}>No dated availability check is recorded. Availability is not confirmed.</p>}
      {!offer.availability_is_stale && offer.availability_checked_at && <p style={{ color:'#8694aa', fontSize:'.72rem', marginTop:4 }}>Availability checked {dateTimeLabel(offer.availability_checked_at)}</p>}
    </div>
  )
}

export default function Projects() {
  const [searchParams, setSearchParams] = useSearchParams()
  const [filters, setFilters] = useState({
    search: searchParams.get('search') || '',
    locality: searchParams.get('locality') || '',
    status: searchParams.get('status') || '',
    offer_type: searchParams.get('offer_type') || '',
  })
  const [projects, setProjects] = useState([])
  const [stats, setStats] = useState(null)
  const [appliedFilters, setAppliedFilters] = useState({
    search: searchParams.get('search') || '',
    locality: searchParams.get('locality') || '',
    status: searchParams.get('status') || '',
    offer_type: searchParams.get('offer_type') || '',
  })
  const [retry, setRetry] = useState(0)
  const [page, setPage] = useState(1)
  const [pages, setPages] = useState(1)
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    API.get('/projects/stats').then(response => setStats(response.data)).catch(() => {})
  }, [])

  useEffect(() => {
    let active = true
    setLoading(true)
    setError('')
    const params = new URLSearchParams({ page:String(page), per_page:'9' })
    Object.entries(appliedFilters).forEach(([key, value]) => { if (value.trim()) params.set(key, value.trim()) })
    API.get('/projects/?' + params.toString())
      .then(response => {
        if (!active) return
        setProjects(response.data.projects || [])
        setTotal(response.data.total || 0)
        setPages(response.data.pages || 1)
      })
      .catch(() => { if (active) setError('We could not load projects right now. Please try again.') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [appliedFilters, page, retry])

  const updateFilter = (key, value) => setFilters(current => ({ ...current, [key]:value }))
  const applyFilters = event => {
    event.preventDefault()
    setPage(1)
    setAppliedFilters({ ...filters })
    const next = {}
    Object.entries(filters).forEach(([key, value]) => { if (value.trim()) next[key] = value.trim() })
    setSearchParams(next)
  }
  const clearFilters = () => {
    const empty = { search:'', locality:'', status:'', offer_type:'' }
    setFilters(empty)
    setAppliedFilters(empty)
    setSearchParams({})
    setPage(1)
  }

  return (
    <main style={{ background:'#f7f8fc', minHeight:'100vh', paddingTop:70 }}>
      <section style={{ background:'linear-gradient(125deg,#0a1628,#162d55)', padding:'68px 24px 58px', color:'#fff' }}>
        <div style={{ maxWidth:1180, margin:'0 auto' }}>
          <span className="eyebrow" style={{ color:'#e8c06a' }}>AIZAD · Pune Metro</span>
          <h1 className="font-display" style={{ fontSize:'clamp(2.2rem,5vw,3.7rem)', lineHeight:1.12, marginTop:16, maxWidth:760 }}>Discover new residential projects.</h1>
          <p style={{ color:'rgba(255,255,255,.72)', maxWidth:650, marginTop:14, lineHeight:1.8 }}>Explore developer projects across Pune, PCMC and nearby growth corridors. Project registration and unit availability are treated as separate facts.</p>
          <div style={{ display:'flex', gap:24, flexWrap:'wrap', marginTop:30 }}>
            {[['Projects',stats?.projects],['Sale offers',stats?.sale_offers],['Rental offers',stats?.rental_offers],['Pre-booking',stats?.prebooking_offers]].map(([label,value]) => (
              <div key={label}><p style={{ color:'#e8c06a', fontSize:'1.7rem', fontWeight:800 }}>{value ?? '—'}</p><p style={{ color:'rgba(255,255,255,.6)', fontSize:'.78rem' }}>{label}</p></div>
            ))}
          </div>
        </div>
      </section>

      <section style={{ maxWidth:1180, margin:'-22px auto 0', padding:'0 24px', position:'relative', zIndex:2 }}>
        <form onSubmit={applyFilters} className="card" style={{ borderRadius:18, padding:18, display:'grid', gridTemplateColumns:'repeat(auto-fit,minmax(170px,1fr))', gap:12 }}>
          <label><span className="lbl">Search projects</span><div style={{ position:'relative' }}><Search size={16} style={{ position:'absolute', left:12, top:13, color:'#8694aa' }}/><input className="inp" value={filters.search} onChange={e=>updateFilter('search',e.target.value)} placeholder="Project, developer, RERA…" style={{ borderRadius:10, padding:'10px 12px 10px 36px' }}/></div></label>
          <label><span className="lbl">Locality</span><div style={{ position:'relative' }}><MapPin size={16} style={{ position:'absolute', left:12, top:13, color:'#8694aa' }}/><input className="inp" value={filters.locality} onChange={e=>updateFilter('locality',e.target.value)} placeholder="e.g. Wakad, Baner" style={{ borderRadius:10, padding:'10px 12px 10px 36px' }}/></div></label>
          <label><span className="lbl">Project status</span><select className="inp" value={filters.status} onChange={e=>updateFilter('status',e.target.value)} style={{ borderRadius:10, padding:'11px 12px' }}><option value="">All statuses</option>{STATUSES.map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></label>
          <label><span className="lbl">Looking for</span><select className="inp" value={filters.offer_type} onChange={e=>updateFilter('offer_type',e.target.value)} style={{ borderRadius:10, padding:'11px 12px' }}><option value="">All options</option>{OFFERS.map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></label>
          <div style={{ display:'flex', alignItems:'flex-end', gap:8 }}><button className="btn btn-primary" type="submit" style={{ padding:'12px 18px', borderRadius:10, flex:1 }}>Apply filters</button><button type="button" className="btn btn-outline" onClick={clearFilters} style={{ padding:'12px 14px', borderRadius:10 }}>Clear</button></div>
        </form>
      </section>

      <section style={{ maxWidth:1180, margin:'0 auto', padding:'46px 24px 88px' }}>
        <div style={{ display:'flex', alignItems:'center', justifyContent:'space-between', gap:12, marginBottom:22, flexWrap:'wrap' }}>
          <div><h2 className="font-display" style={{ fontSize:'1.8rem', color:'#0a1628' }}>Pune project directory</h2><p style={{ color:'#8694aa', fontSize:'.85rem', marginTop:3 }}>{total.toLocaleString('en-IN')} projects found</p></div>
          <span style={{ color:'#8694aa', fontSize:'.75rem' }}>Availability checks expire after 7 days</span>
        </div>

        {error && <div role="alert" className="card" style={{ padding:22, borderRadius:14, color:'#b91c1c', marginBottom:18 }}>{error} <button className="btn btn-outline" onClick={()=>setRetry(current=>current+1)} style={{ marginLeft:8, padding:'6px 10px', borderRadius:8 }}><RefreshCw size={13}/> Retry</button></div>}
        {loading ? (
          <div style={{ display:'grid', gridTemplateColumns:'repeat(auto-fit,minmax(270px,1fr))', gap:18 }}>{[1,2,3].map(item=><div key={item} className="card skel" style={{ height:270, borderRadius:18 }}/>)}</div>
        ) : projects.length ? (
          <>
            <div style={{ display:'grid', gridTemplateColumns:'repeat(auto-fit,minmax(280px,1fr))', gap:18 }}>
              {projects.map((project,index)=>(
                <motion.article key={project.id} initial={{ opacity:0,y:16 }} animate={{ opacity:1,y:0 }} transition={{ delay:index*.035 }} className="card" style={{ borderRadius:18, padding:21 }}>
                  <div style={{ display:'flex', justifyContent:'space-between', gap:10, alignItems:'flex-start' }}>
                    <span className="badge badge-amber">{statusLabel(project.project_status)}</span>
                    <Building2 size={19} color="#d4a843"/>
                  </div>
                  <h3 className="font-display" style={{ fontSize:'1.2rem', lineHeight:1.3, marginTop:15, color:'#0a1628' }}>{project.name}</h3>
                  <p style={{ color:'#4a5568', fontSize:'.82rem', marginTop:5 }}>{project.developer_name || 'Developer details not provided'}</p>
                  <p style={{ display:'flex', alignItems:'center', gap:5, color:'#8694aa', fontSize:'.78rem', marginTop:12 }}><MapPin size={13}/>{project.locality}, {project.city}</p>
                  <div style={{ display:'flex', flexWrap:'wrap', gap:7, marginTop:14 }}>
                    {project.rera_number && <span className="badge badge-navy"><ShieldCheck size={11}/> RERA {project.rera_status === 'registered' ? 'Registered' : project.rera_status === 'not_verified' ? 'Not verified' : project.rera_status}</span>}
                    {project.possession_date && <span className="badge badge-navy"><CalendarDays size={11}/> Possession {dateLabel(project.possession_date)}</span>}
                    {project.rera_number && <span style={{ color:'#8694aa', fontSize:'.72rem', width:'100%' }}>Registration no.: {project.rera_number}</span>}
                  </div>
                  {project.offers?.length ? project.offers.map(offer=><Offer key={offer.id} offer={offer}/>) : <p style={{ color:'#8694aa', fontSize:'.82rem', marginTop:18, borderTop:'1px solid #edf0f5', paddingTop:14 }}>No sale, rental or pre-booking offer has been verified for this project yet.</p>}
                  <div style={{ borderTop:'1px solid #edf0f5', marginTop:16, paddingTop:12, display:'flex', justifyContent:'space-between', alignItems:'center', gap:8 }}>
                    <span style={{ color:'#8694aa', fontSize:'.7rem' }}>Source: {project.source_name || 'Not disclosed'} · source last checked {dateTimeLabel(project.source_checked_at)}</span>
                    {project.source_url && <a href={project.source_url} target="_blank" rel="noreferrer" style={{ color:'#9a7625', fontSize:'.75rem', fontWeight:700, textDecoration:'none', display:'inline-flex', alignItems:'center', gap:4 }}>Source <ArrowRight size={12}/></a>}
                  </div>
                </motion.article>
              ))}
            </div>
            {pages > 1 && <div style={{ display:'flex', justifyContent:'center', alignItems:'center', gap:14, marginTop:30 }}><button className="btn btn-outline" disabled={page<=1} onClick={()=>setPage(value=>value-1)} style={{ padding:'9px 15px', borderRadius:9 }}>Previous</button><span style={{ color:'#4a5568', fontSize:'.85rem' }}>Page {page} of {pages}</span><button className="btn btn-outline" disabled={page>=pages} onClick={()=>setPage(value=>value+1)} style={{ padding:'9px 15px', borderRadius:9 }}>Next</button></div>}
          </>
        ) : (
          <div className="card" style={{ borderRadius:18, padding:'54px 24px', textAlign:'center' }}>
            <Building2 size={34} color="#d4a843" style={{ margin:'0 auto 14px' }}/>
            <h3 className="font-display" style={{ fontSize:'1.35rem', color:'#0a1628' }}>Verified projects are being onboarded</h3>
            <p style={{ color:'#8694aa', maxWidth:520, margin:'9px auto 18px', fontSize:'.9rem', lineHeight:1.7 }}>There are no project records matching this search yet. AIZAD will publish project details only after the source is reviewed; unit availability will be shown separately and time-stamped.</p>
            <button className="btn btn-outline" onClick={clearFilters} style={{ padding:'10px 16px', borderRadius:10 }}>View all projects</button>
          </div>
        )}
      </section>
    </main>
  )
}
