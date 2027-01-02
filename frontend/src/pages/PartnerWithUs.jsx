import { useState } from 'react'
import { Building2, ShieldCheck, Send } from 'lucide-react'
import API from '../api/api'
import toast from 'react-hot-toast'

const initial = {
  contact_name: '', organisation: '', email: '', phone: '',
  project_name: '', locality: '', rera_number: '', project_url: '',
  message: '', confirms_authority: false, confirms_data_rights: false,
}
const fieldStyle = {
  width: '100%', border: '1px solid #dbe2ec', borderRadius: 10,
  padding: '12px 13px', color: '#0a1628', background: '#fff', outlineColor: '#d4a843',
}
const labelStyle = { display: 'grid', gap: 7, color: '#334155', fontSize: 13, fontWeight: 650 }

export default function PartnerWithUs() {
  const [form, setForm] = useState(initial)
  const [busy, setBusy] = useState(false)
  const [submitted, setSubmitted] = useState(false)
  const update = (key, value) => setForm(current => ({ ...current, [key]: value }))

  const submit = async event => {
    event.preventDefault()
    if (!form.confirms_authority || !form.confirms_data_rights) {
      toast.error('Please confirm your authority and rights to share this information')
      return
    }
    setBusy(true)
    try {
      const response = await API.post('/projects/partner-submissions', form)
      setSubmitted(true)
      setForm(initial)
      toast.success('Project information submitted for review')
    } catch (error) {
      toast.error(error.response?.data?.message || 'Could not submit the project. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <main style={{ minHeight: '100vh', background: '#f7f8fc', padding: '112px 20px 70px' }}>
      <div style={{ maxWidth: 940, margin: '0 auto' }}>
        <div style={{ background: 'linear-gradient(125deg,#0a1628,#162d55)', color: '#fff', borderRadius: 22, padding: '34px clamp(22px,5vw,48px)', marginBottom: 22 }}>
          <span style={{ color: '#e8c06a', fontSize: 12, letterSpacing: '.14em', fontWeight: 800 }}>AIZAD · AUTHORISED PARTNERS</span>
          <h1 style={{ fontSize: 'clamp(2rem,5vw,3rem)', lineHeight: 1.12, margin: '14px 0 10px' }}>Bring your project to AIZAD.</h1>
          <p style={{ maxWidth: 680, color: 'rgba(255,255,255,.76)', lineHeight: 1.75, margin: 0 }}>Developers, owners and authorised representatives can submit project information for review. Submissions are private and are not published automatically.</p>
        </div>

        {submitted && (
          <div role="status" style={{ background: '#ecfdf5', border: '1px solid #bbf7d0', color: '#166534', borderRadius: 14, padding: 16, marginBottom: 18 }}>
            <strong>Submission received.</strong> AIZAD will review the source, authority and display rights before considering publication. Your submission is not yet verified or listed.
          </div>
        )}

        <form onSubmit={submit} style={{ background: '#fff', border: '1px solid #e8edf4', borderRadius: 20, padding: 'clamp(20px,4vw,34px)', display: 'grid', gap: 20 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <Building2 color="#d4a843" size={22}/>
            <h2 style={{ color: '#0a1628', fontSize: 19, margin: 0 }}>Contact and project details</h2>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(220px,1fr))', gap: 14 }}>
            <label style={labelStyle}>Contact person *<input required maxLength={160} style={fieldStyle} value={form.contact_name} onChange={e=>update('contact_name',e.target.value)} autoComplete="name"/></label>
            <label style={labelStyle}>Organisation / developer *<input required maxLength={180} style={fieldStyle} value={form.organisation} onChange={e=>update('organisation',e.target.value)}/></label>
            <label style={labelStyle}>Business email *<input required type="email" maxLength={254} style={fieldStyle} value={form.email} onChange={e=>update('email',e.target.value)} autoComplete="email"/></label>
            <label style={labelStyle}>Phone (optional)<input type="tel" maxLength={30} style={fieldStyle} value={form.phone} onChange={e=>update('phone',e.target.value)} autoComplete="tel"/></label>
            <label style={labelStyle}>Project name *<input required maxLength={220} style={fieldStyle} value={form.project_name} onChange={e=>update('project_name',e.target.value)}/></label>
            <label style={labelStyle}>Locality *<input required maxLength={160} style={fieldStyle} placeholder="e.g. Baner, Wakad, Hinjawadi" value={form.locality} onChange={e=>update('locality',e.target.value)}/></label>
            <label style={labelStyle}>MahaRERA registration number<input maxLength={100} style={fieldStyle} value={form.rera_number} onChange={e=>update('rera_number',e.target.value)}/></label>
            <label style={labelStyle}>Official project URL<input type="url" maxLength={2048} style={fieldStyle} placeholder="https://" value={form.project_url} onChange={e=>update('project_url',e.target.value)}/></label>
          </div>
          <label style={labelStyle}>Additional information (optional)<textarea maxLength={2000} rows={4} style={{ ...fieldStyle, resize: 'vertical' }} placeholder="Configurations, carpet areas, pricing, possession, available documents and preferred contact time…" value={form.message} onChange={e=>update('message',e.target.value)}/></label>
          <div style={{ background: '#f8fafc', border: '1px solid #e8edf4', borderRadius: 13, padding: 16, display: 'grid', gap: 12 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, color: '#0a1628', fontWeight: 750, fontSize: 14 }}><ShieldCheck size={18} color="#9a7625"/> Required confirmations</div>
            <label style={{ display: 'flex', gap: 10, alignItems: 'flex-start', color: '#475569', fontSize: 13, lineHeight: 1.6 }}><input type="checkbox" checked={form.confirms_authority} onChange={e=>update('confirms_authority',e.target.checked)} required style={{ marginTop: 3 }}/> I am authorised to submit this project information on behalf of the organisation or rights holder.</label>
            <label style={{ display: 'flex', gap: 10, alignItems: 'flex-start', color: '#475569', fontSize: 13, lineHeight: 1.6 }}><input type="checkbox" checked={form.confirms_data_rights} onChange={e=>update('confirms_data_rights',e.target.checked)} required style={{ marginTop: 3 }}/> I have the rights or permission to share the information supplied and understand AIZAD will review display permissions separately.</label>
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 14, flexWrap: 'wrap' }}>
            <p style={{ color: '#64748b', fontSize: 12, maxWidth: 520, lineHeight: 1.6, margin: 0 }}>Please do not upload identity documents or confidential files here. AIZAD will request any necessary verification through a separate, secure process.</p>
            <button disabled={busy} type="submit" style={{ display: 'inline-flex', alignItems: 'center', gap: 9, background: '#0a1628', color: '#fff', border: 0, borderRadius: 11, padding: '13px 20px', fontWeight: 750, cursor: busy ? 'wait' : 'pointer', opacity: busy ? .65 : 1 }}>{busy ? 'Submitting…' : 'Submit for review'} <Send size={15}/></button>
          </div>
        </form>
      </div>
    </main>
  )
}
