import { useCallback, useEffect, useState } from 'react'
import { CheckCircle, XCircle, RefreshCw, ShieldCheck, Building2, ExternalLink } from 'lucide-react'
import API from '../api/api'
import toast from 'react-hot-toast'

const button = { border: '1px solid #e2e8f0', borderRadius: 9, padding: '9px 12px', background: '#fff', color: '#334155', fontWeight: 650, cursor: 'pointer' }
const label = { color: '#64748b', fontSize: 11, textTransform: 'uppercase', letterSpacing: '.06em', fontWeight: 750 }

export default function PartnerSubmissionsAdmin() {
  const [status, setStatus] = useState('pending')
  const [items, setItems] = useState([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [pages, setPages] = useState(1)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(null)
  const [notes, setNotes] = useState({})

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const response = await API.get('/admin/partner-submissions', { params: { status, page, per_page: 20 } })
      setItems(response.data.submissions || [])
      setTotal(response.data.total || 0)
      setPages(response.data.pages || 1)
    } catch (error) {
      toast.error(error.response?.data?.message || 'Could not load partner submissions')
    } finally {
      setLoading(false)
    }
  }, [status, page])

  useEffect(() => { load() }, [load])

  const changeStatus = async (id, nextStatus) => {
    setBusy(id)
    try {
      await API.patch('/admin/partner-submissions/' + id, { status: nextStatus, note: notes[id] || '' })
      toast.success(nextStatus === 'reviewed' ? 'Submission marked reviewed' : 'Submission rejected')
      await load()
    } catch (error) {
      toast.error(error.response?.data?.message || 'Could not update submission')
    } finally {
      setBusy(null)
    }
  }

  const retryNotification = async id => {
    setBusy(id)
    try {
      await API.post('/admin/partner-submissions/' + id + '/notify')
      toast.success('Partner alert queued for background delivery')
      await load()
    } catch (error) {
      toast.error(error.response?.data?.message || 'Could not send partner alert')
      await load()
    } finally {
      setBusy(null)
    }
  }

  const chooseStatus = value => { setStatus(value); setPage(1) }

  return (
    <main style={{ minHeight: '100vh', background: '#f7f8fc', padding: '108px 20px 64px' }}>
      <div style={{ maxWidth: 1120, margin: '0 auto' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 14, flexWrap: 'wrap', marginBottom: 22 }}>
          <div>
            <span style={{ color: '#9a7625', fontSize: 11, letterSpacing: '.12em', fontWeight: 800 }}>AIZAD · ADMIN</span>
            <h1 style={{ color: '#0a1628', fontSize: 'clamp(1.8rem,4vw,2.5rem)', margin: '8px 0 4px' }}>Partner submissions</h1>
            <p style={{ color: '#64748b', fontSize: 13, margin: 0 }}>{total} submissions in this view · Private contact information is visible to admins only.</p>
          </div>
          <button onClick={load} disabled={loading} style={button}><RefreshCw size={14}/> Refresh</button>
        </div>

        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 18 }}>
          {['pending', 'reviewed', 'rejected', 'all'].map(value => (
            <button key={value} onClick={() => chooseStatus(value)} style={{ ...button, textTransform: 'capitalize', background: status === value ? '#0a1628' : '#fff', color: status === value ? '#fff' : '#475569', borderColor: status === value ? '#0a1628' : '#e2e8f0' }}>{value}</button>
          ))}
        </div>

        {loading ? <div style={{ background: '#fff', borderRadius: 16, padding: 28, color: '#64748b' }}>Loading partner submissions…</div> : items.length === 0 ? (
          <div style={{ background: '#fff', border: '1px dashed #dbe2ec', borderRadius: 16, padding: 42, textAlign: 'center' }}>
            <Building2 size={30} color="#d4a843" style={{ margin: '0 auto 10px' }}/>
            <h2 style={{ color: '#0a1628', fontSize: 18 }}>No {status === 'all' ? '' : status + ' '}submissions</h2>
            <p style={{ color: '#64748b', fontSize: 13 }}>New authorised partner submissions will appear here after they are sent through the public form.</p>
          </div>
        ) : (
          <div style={{ display: 'grid', gap: 14 }}>
            {items.map(item => (
              <article key={item.id} style={{ background: '#fff', border: '1px solid #e8edf4', borderRadius: 16, padding: 'clamp(16px,3vw,24px)' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap' }}>
                  <div>
                    <h2 style={{ color: '#0a1628', fontSize: 19, margin: 0 }}>{item.project_name}</h2>
                    <p style={{ color: '#64748b', fontSize: 13, margin: '5px 0' }}>{item.organisation} · {item.locality}</p>
                  </div>
                  <span style={{ alignSelf: 'flex-start', borderRadius: 20, padding: '5px 10px', background: item.status === 'reviewed' ? '#ecfdf5' : item.status === 'rejected' ? '#fff1f2' : '#fffbeb', color: item.status === 'reviewed' ? '#166534' : item.status === 'rejected' ? '#9f1239' : '#92400e', fontSize: 11, fontWeight: 800, textTransform: 'uppercase' }}>{item.status}</span>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(190px,1fr))', gap: 14, marginTop: 18 }}>
                  <div><p style={label}>Contact</p><p style={{ color: '#334155', fontSize: 13, marginTop: 5 }}>{item.contact_name}</p></div>
                  <div><p style={label}>Email / phone</p><p style={{ color: '#334155', fontSize: 13, marginTop: 5, overflowWrap: 'anywhere' }}>{item.email}{item.phone ? ' · ' + item.phone : ''}</p></div>
                  <div><p style={label}>MahaRERA</p><p style={{ color: '#334155', fontSize: 13, marginTop: 5 }}>{item.rera_number || 'Not supplied'}</p></div>
                  <div><p style={label}>Submitted</p><p style={{ color: '#334155', fontSize: 13, marginTop: 5 }}>{item.created_at ? new Date(item.created_at).toLocaleString('en-IN') : 'Unknown'}</p></div>
                </div>
                {item.project_url && <a href={item.project_url} target="_blank" rel="noreferrer" style={{ display: 'inline-flex', alignItems: 'center', gap: 5, color: '#9a7625', fontSize: 13, marginTop: 12, overflowWrap: 'anywhere' }}>Official project URL <ExternalLink size={13}/></a>}
                <div style={{ display: 'flex', alignItems: 'center', gap: 9, flexWrap: 'wrap', marginTop: 12, fontSize: 12, color: '#64748b' }}>
                  <span>Admin email alert: <strong style={{ color: item.notification_status === 'sent' ? '#15803d' : item.notification_status === 'failed' ? '#b45309' : '#64748b' }}>{item.notification_status === 'pending' ? 'queued' : item.notification_status || 'unknown'}</strong></span>
                  {item.notification_status === 'failed' && <button disabled={busy === item.id} onClick={() => retryNotification(item.id)} style={{ ...button, padding: '6px 9px', fontSize: 11 }}>{busy === item.id ? 'Queueing…' : 'Retry alert email'}</button>}
                  {item.notification_status === 'pending' && <span style={{ color: '#64748b', fontSize: 11 }}>Queued for background delivery</span>}
                  {item.notification_status === 'sending' && <span style={{ color: '#64748b', fontSize: 11 }}>Delivery in progress · refresh after a few moments</span>}
                </div>
                {item.notification_error && <p style={{ color: '#b45309', fontSize: 11, margin: '6px 0 0' }}>Last delivery issue: {item.notification_error}</p>}
                {item.notification_attempted_at && <p style={{ color: '#94a3b8', fontSize: 11, margin: '4px 0 0' }}>Last delivery attempt: {new Date(item.notification_attempted_at).toLocaleString('en-IN')}</p>}
                {item.message && <p style={{ color: '#475569', background: '#f8fafc', borderRadius: 10, padding: 12, fontSize: 13, lineHeight: 1.6, marginTop: 14, whiteSpace: 'pre-wrap' }}>{item.message}</p>}
                <div style={{ display: 'flex', gap: 7, alignItems: 'center', marginTop: 14, flexWrap: 'wrap', color: '#64748b', fontSize: 12 }}>
                  <ShieldCheck size={15} color="#15803d"/> Submitter confirmed authority and data-sharing rights. This is a self-declaration, not independent verification.
                </div>
                {item.review_note && <p style={{ color: '#475569', fontSize: 12, marginTop: 10 }}>Previous review note: {item.review_note}</p>}
                {item.status === 'pending' && (
                  <div style={{ borderTop: '1px solid #edf0f5', marginTop: 16, paddingTop: 15 }}>
                    <label style={{ display: 'grid', gap: 6, color: '#475569', fontSize: 12, fontWeight: 700 }}>Review note (optional)<textarea rows={2} maxLength={500} value={notes[item.id] || ''} onChange={event => setNotes(current => ({ ...current, [item.id]: event.target.value }))} style={{ width: '100%', border: '1px solid #dbe2ec', borderRadius: 9, padding: 10, resize: 'vertical' }}/></label>
                    <div style={{ display: 'flex', gap: 8, marginTop: 10, flexWrap: 'wrap' }}>
                      <button disabled={busy === item.id} onClick={() => changeStatus(item.id, 'reviewed')} style={{ ...button, background: '#ecfdf5', color: '#166534', borderColor: '#bbf7d0' }}><CheckCircle size={14}/> Mark reviewed</button>
                      <button disabled={busy === item.id} onClick={() => changeStatus(item.id, 'rejected')} style={{ ...button, background: '#fff1f2', color: '#9f1239', borderColor: '#fecdd3' }}><XCircle size={14}/> Reject</button>
                    </div>
                    <p style={{ color: '#94a3b8', fontSize: 11, marginTop: 9 }}>“Reviewed” records an administrative review only; it does not verify MahaRERA, ownership, data rights or approve a public listing.</p>
                  </div>
                )}
              </article>
            ))}
          </div>
        )}

        {pages > 1 && <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', gap: 12, marginTop: 20 }}>
          <button disabled={page <= 1 || loading} onClick={() => setPage(value => value - 1)} style={button}>Previous</button>
          <span style={{ color: '#64748b', fontSize: 13 }}>Page {page} of {pages}</span>
          <button disabled={page >= pages || loading} onClick={() => setPage(value => value + 1)} style={button}>Next</button>
        </div>}
      </div>
    </main>
  )
}
