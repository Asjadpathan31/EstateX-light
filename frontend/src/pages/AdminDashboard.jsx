import { useCallback, useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import { ShieldCheck, Flag, Eye, EyeOff, CheckCircle, XCircle, RefreshCw } from 'lucide-react'
import API from '../api/api'
import toast from 'react-hot-toast'

const panel = { background: '#fff', border: '1px solid #e8edf4', borderRadius: 18, padding: 20 }
const button = { border: '1px solid #e4e8f0', borderRadius: 10, padding: '9px 12px', cursor: 'pointer', background: '#fff', color: '#334155', fontWeight: 600 }

export default function AdminDashboard() {
  const [status, setStatus] = useState('open')
  const [data, setData] = useState({ reports: [], total: 0, pages: 1 })
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(null)
  const [auditLogs, setAuditLogs] = useState([])
  const [auditLoading, setAuditLoading] = useState(true)
  const [sourceStatus, setSourceStatus] = useState('pending')
  const [projectSources, setProjectSources] = useState([])
  const [sourcesLoading, setSourcesLoading] = useState(true)
  const [sourceBusy, setSourceBusy] = useState(null)
  const [sourceCreateBusy, setSourceCreateBusy] = useState(false)
  const [sourceForm, setSourceForm] = useState({ code: '', name: '', source_type: 'maharera', base_url: '' })
  const [sourceUploadFile, setSourceUploadFile] = useState(null)
  const [sourceUploadBusy, setSourceUploadBusy] = useState(false)
  const [sourceUploadPreview, setSourceUploadPreview] = useState(null)
  const [ingestionRuns, setIngestionRuns] = useState([])
  const [ingestionPage, setIngestionPage] = useState(1)
  const [ingestionMeta, setIngestionMeta] = useState({ total: 0, pages: 1 })
  const [ingestionLoading, setIngestionLoading] = useState(true)

  const loadReports = useCallback(async () => {
    setLoading(true)
    try {
      const response = await API.get('/admin/reports', { params: { status, page, per_page: 25 } })
      setData(response.data)
    } catch (error) {
      toast.error(error.response?.data?.message || 'Could not load moderation reports')
    } finally {
      setLoading(false)
    }
  }, [status, page])

  const loadAuditLogs = useCallback(async () => {
    setAuditLoading(true)
    try {
      const response = await API.get('/admin/audit-logs', { params: { page: 1, per_page: 10 } })
      setAuditLogs(response.data.logs || [])
    } catch {
      toast.error('Could not load moderation history')
    } finally {
      setAuditLoading(false)
    }
  }, [])

  const loadIngestionRuns = useCallback(async () => {
    setIngestionLoading(true)
    try {
      const response = await API.get('/admin/project-ingestion-runs', { params: { page: ingestionPage, per_page: 20 } })
      setIngestionRuns(response.data.runs || [])
      setIngestionMeta({ total: response.data.total || 0, pages: response.data.pages || 1 })
    } catch (error) {
      toast.error(error.response?.data?.message || 'Could not load CSV ingestion history')
    } finally {
      setIngestionLoading(false)
    }
  }, [ingestionPage])

  const loadProjectSources = useCallback(async () => {
    setSourcesLoading(true)
    try {
      const response = await API.get('/admin/project-sources', { params: { status: sourceStatus } })
      setProjectSources(response.data.sources || [])
    } catch (error) {
      toast.error(error.response?.data?.message || 'Could not load project data sources')
    } finally {
      setSourcesLoading(false)
    }
  }, [sourceStatus])

  const registerProjectSource = async (event) => {
    event.preventDefault()
    setSourceCreateBusy(true)
    try {
      await API.post('/admin/project-sources', sourceForm)
      toast.success('Source registered and held for review')
      setSourceForm({ code: '', name: '', source_type: 'maharera', base_url: '' })
      setSourceStatus('pending')
      await loadProjectSources()
      await loadAuditLogs()
    } catch (error) {
      toast.error(error.response?.data?.message || 'Could not register project source')
    } finally {
      setSourceCreateBusy(false)
    }
  }

  const markSourceTermsReviewed = async (sourceId) => {
    setSourceBusy(sourceId)
    try {
      await API.patch(`/admin/project-sources/${sourceId}/terms-review`, { reviewed: true })
      toast.success('Terms review recorded; source is still pending approval')
      await loadProjectSources()
      await loadAuditLogs()
    } catch (error) {
      toast.error(error.response?.data?.message || 'Could not record terms review')
    } finally {
      setSourceBusy(null)
    }
  }

  const uploadProjectCsv = async (sourceId, dryRun) => {
    if (!sourceUploadFile) { toast.error('Choose a CSV file first'); return }
    const formData = new FormData()
    formData.append('file', sourceUploadFile)
    formData.append('dry_run', String(dryRun))
    setSourceUploadBusy(true)
    try {
      const response = await API.post('/admin/project-sources/' + sourceId + '/ingest-csv', formData)
      setSourceUploadPreview(response.data.result)
      toast.success(dryRun ? 'CSV validation preview ready' : 'CSV ingestion completed')
      if (!dryRun) { setSourceUploadFile(null); await loadProjectSources(); await loadAuditLogs(); await loadIngestionRuns() }
    } catch (error) { toast.error(error.response?.data?.message || 'CSV upload failed') }
    finally { setSourceUploadBusy(false) }
  }
  const reviewProjectSource = async (sourceId, nextStatus) => {
    setSourceBusy(sourceId)
    try {
      await API.patch(`/admin/project-sources/${sourceId}/approval`, { status: nextStatus })
      toast.success(nextStatus === 'approved' ? 'Project source approved' : 'Project source rejected')
      await loadProjectSources()
      await loadAuditLogs()
    } catch (error) {
      toast.error(error.response?.data?.message || 'Could not review project source')
    } finally {
      setSourceBusy(null)
    }
  }

  useEffect(() => { loadReports() }, [loadReports])
  useEffect(() => { loadProjectSources() }, [loadProjectSources])
  useEffect(() => { loadAuditLogs() }, [loadAuditLogs])
  useEffect(() => { loadIngestionRuns() }, [loadIngestionRuns])

  const updateReport = async (id, nextStatus) => {
    setBusy(id)
    try {
      await API.patch(`/admin/reports/${id}`, { status: nextStatus })
      toast.success(nextStatus === 'reviewed' ? 'Report marked as reviewed' : 'Report dismissed')
      await loadReports()
      await loadAuditLogs()
    } catch (error) {
      toast.error(error.response?.data?.message || 'Could not update report')
    } finally {
      setBusy(null)
    }
  }

  const moderateListing = async (reportId, propertyId, values) => {
    setBusy(reportId)
    try {
      await API.patch(`/admin/properties/${propertyId}/moderation`, values)
      toast.success('Listing moderation updated')
      await loadReports()
      await loadAuditLogs()
    } catch (error) {
      toast.error(error.response?.data?.message || 'Could not update listing')
    } finally {
      setBusy(null)
    }
  }

  return (
    <main style={{ minHeight: '100vh', background: '#f7f8fc', padding: '104px 20px 60px' }}>
      <div style={{ maxWidth: 1180, margin: '0 auto' }}>
        <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 16, marginBottom: 26 }}>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 9, color: '#b78b27', fontWeight: 700, fontSize: 12, letterSpacing: 2, textTransform: 'uppercase' }}>
              <ShieldCheck size={17} /> AIZAD control center
            </div>
            <h1 style={{ color: '#0a1628', fontSize: 'clamp(1.8rem,4vw,2.5rem)', margin: '8px 0 4px' }}>Admin moderation</h1>
            <p style={{ color: '#64748b', margin: 0 }}>Review user reports and take action on property listings.</p>
          </div>
          <button onClick={loadReports} style={{ ...button, display: 'flex', alignItems: 'center', gap: 8 }}><RefreshCw size={15} /> Refresh</button>
        </div>

        <section style={{ ...panel, marginBottom: 18 }}>
          <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 9, color: '#0a1628', fontWeight: 700 }}><Flag size={18} color="#b78b27" /> Property reports <span style={{ color: '#64748b', fontWeight: 500 }}>({data.total})</span></div>
            <div style={{ display: 'flex', gap: 7, flexWrap: 'wrap' }}>
              {['open', 'reviewed', 'dismissed', 'all'].map(value => (
                <button key={value} onClick={() => { setStatus(value); setPage(1) }} style={{ ...button, textTransform: 'capitalize', background: status === value ? '#0a1628' : '#fff', color: status === value ? '#fff' : '#475569', borderColor: status === value ? '#0a1628' : '#e4e8f0' }}>{value}</button>
              ))}
            </div>
          </div>
        </section>

        {loading ? <div style={{ ...panel, textAlign: 'center', color: '#64748b' }}>Loading reports…</div> : data.reports.length === 0 ? (
          <div style={{ ...panel, textAlign: 'center', padding: 48 }}>
            <CheckCircle size={34} color="#16a34a" style={{ margin: '0 auto 12px' }} />
            <h3 style={{ color: '#0a1628', margin: '0 0 6px' }}>No reports in this view</h3>
            <p style={{ color: '#64748b', margin: 0 }}>New property reports will appear here.</p>
          </div>
        ) : (
          <div style={{ display: 'grid', gap: 14 }}>
            {data.reports.map(report => (
              <motion.article key={report.id} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} style={panel}>
                <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 12 }}>
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', marginBottom: 7 }}>
                      <strong style={{ color: '#0a1628', fontSize: 16 }}>{report.property?.title || `Property #${report.property?.id}`}</strong>
                      <span style={{ background: '#f1f5f9', borderRadius: 20, padding: '4px 9px', color: '#475569', fontSize: 12, textTransform: 'capitalize' }}>{report.status}</span>
                      <span style={{ color: '#b45309', fontSize: 12, fontWeight: 700, textTransform: 'uppercase' }}>{report.reason.replaceAll('_', ' ')}</span>
                    </div>
                    <p style={{ margin: '0 0 6px', color: '#64748b', fontSize: 13 }}>Reported by {report.reporter?.username} · {report.property?.city || 'Location unavailable'} · {new Date(report.created_at).toLocaleString()}</p>
                    {report.details && <p style={{ color: '#334155', margin: '10px 0', lineHeight: 1.6 }}>{report.details}</p>}
                    <p style={{ color: '#64748b', fontSize: 13, margin: '8px 0 0' }}>Listing state: {report.property?.is_available ? 'Available' : 'Hidden'} · {report.property?.is_verified ? 'Verified' : 'Not verified'} · {report.property?.is_featured ? 'Featured' : 'Not featured'}</p>
                  </div>
                  <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'flex-start' }}>
                    <button disabled={busy === report.id} onClick={() => moderateListing(report.id, report.property.id, { is_available: !report.property.is_available })} style={button}>
                      {report.property.is_available ? <><EyeOff size={14} /> Hide listing</> : <><Eye size={14} /> Restore listing</>}
                    </button>
                    <button disabled={busy === report.id} onClick={() => moderateListing(report.id, report.property.id, { is_verified: !report.property.is_verified })} style={button}>
                      <ShieldCheck size={14} /> {report.property.is_verified ? 'Unverify' : 'Verify'}
                    </button>
                    {report.status === 'open' && <>
                      <button disabled={busy === report.id} onClick={() => updateReport(report.id, 'reviewed')} style={{ ...button, background: '#ecfdf5', borderColor: '#bbf7d0', color: '#166534' }}><CheckCircle size={14} /> Reviewed</button>
                      <button disabled={busy === report.id} onClick={() => updateReport(report.id, 'dismissed')} style={{ ...button, background: '#fff1f2', borderColor: '#fecdd3', color: '#9f1239' }}><XCircle size={14} /> Dismiss</button>
                    </>}
                  </div>
                </div>
              </motion.article>
            ))}
          </div>
        )}

        <section style={{ ...panel, marginTop: 24 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, flexWrap: 'wrap', marginBottom: 14 }}>
            <div>
              <h2 style={{ color: '#0a1628', fontSize: 18, margin: 0 }}>Pune project data sources</h2>
              <p style={{ color: '#64748b', fontSize: 13, margin: '5px 0 0' }}>Approve eligible sources before their project records can enter the public directory.</p>
            </div>
            <div style={{ display: 'flex', gap: 7, flexWrap: 'wrap' }}>
              {['pending', 'approved', 'rejected', 'all'].map(value => (
                <button key={value} onClick={() => setSourceStatus(value)} style={{ ...button, textTransform: 'capitalize', background: sourceStatus === value ? '#0a1628' : '#fff', color: sourceStatus === value ? '#fff' : '#475569', borderColor: sourceStatus === value ? '#0a1628' : '#e4e8f0' }}>{value}</button>
              ))}
              <button onClick={loadProjectSources} style={button}><RefreshCw size={14} /> Refresh</button>
            </div>
          </div>
          <form onSubmit={registerProjectSource} style={{ border: '1px solid #e8edf4', borderRadius: 12, padding: 15, marginBottom: 16 }}>
            <strong style={{ color: '#0a1628', display: 'block', marginBottom: 10 }}>Register a data source</strong>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 9 }}>
              <input aria-label="Source code" required maxLength={80} placeholder="Unique source code" value={sourceForm.code} onChange={event => setSourceForm(current => ({ ...current, code: event.target.value }))} style={{ ...button, textAlign: 'left', fontWeight: 400 }} />
              <input aria-label="Source name" required maxLength={160} placeholder="Source name" value={sourceForm.name} onChange={event => setSourceForm(current => ({ ...current, name: event.target.value }))} style={{ ...button, textAlign: 'left', fontWeight: 400 }} />
              <select aria-label="Source type" value={sourceForm.source_type} onChange={event => setSourceForm(current => ({ ...current, source_type: event.target.value }))} style={{ ...button, textAlign: 'left', fontWeight: 400 }}>
                <option value="maharera">MahaRERA</option><option value="developer">Developer</option><option value="owner">Owner</option><option value="partner">Authorised partner</option><option value="portal">Portal (review required)</option>
              </select>
              <input aria-label="Source website URL" type="url" placeholder="Website URL (optional)" value={sourceForm.base_url} onChange={event => setSourceForm(current => ({ ...current, base_url: event.target.value }))} style={{ ...button, textAlign: 'left', fontWeight: 400 }} />
            </div>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10, flexWrap: 'wrap', marginTop: 10 }}>
              <small style={{ color: '#64748b' }}>New sources start disabled and pending. Terms review and admin approval are required before ingestion.</small>
              <button type="submit" disabled={sourceCreateBusy} style={{ ...button, background: '#0a1628', color: '#fff', borderColor: '#0a1628', opacity: sourceCreateBusy ? 0.65 : 1 }}>{sourceCreateBusy ? 'Registering…' : 'Register source'}</button>
            </div>
          </form>
          {sourcesLoading ? <p style={{ color: '#64748b' }}>Loading project sources…</p> : projectSources.length === 0 ? (
            <div style={{ border: '1px dashed #dbe2ec', borderRadius: 12, padding: 24, textAlign: 'center' }}>
              <ShieldCheck size={27} color="#94a3b8" style={{ margin: '0 auto 8px' }} />
              <strong style={{ color: '#334155' }}>No {sourceStatus === 'all' ? '' : sourceStatus + ' '}sources found</strong>
              <p style={{ color: '#64748b', fontSize: 13, margin: '6px 0 0' }}>Registered data sources will appear here for review.</p>
            </div>
          ) : (
            <div style={{ display: 'grid', gap: 10 }}>
              {projectSources.map(source => (
                <article key={source.id} style={{ border: '1px solid #e8edf4', borderRadius: 12, padding: 15 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap' }}>
                    <div style={{ minWidth: 0, flex: 1 }}>
                      <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
                        <strong style={{ color: '#0a1628' }}>{source.name}</strong>
                        <span style={{ background: source.approval_status === 'approved' ? '#ecfdf5' : source.approval_status === 'rejected' ? '#fff1f2' : '#fffbeb', color: source.approval_status === 'approved' ? '#166534' : source.approval_status === 'rejected' ? '#9f1239' : '#92400e', borderRadius: 20, padding: '4px 9px', fontSize: 11, textTransform: 'capitalize', fontWeight: 700 }}>{source.approval_status}</span>
                      </div>
                      <p style={{ color: '#64748b', fontSize: 12, margin: '6px 0' }}>Code: {source.code} · Type: {source.source_type}</p>
                      {source.base_url && <a href={source.base_url} target="_blank" rel="noreferrer" style={{ color: '#9a7625', fontSize: 12, overflowWrap: 'anywhere' }}>{source.base_url}</a>}
                      <p style={{ color: source.terms_reviewed ? '#166534' : '#b45309', fontSize: 12, margin: '7px 0 0' }}>Terms reviewed: {source.terms_reviewed ? 'Yes' : 'No'} · Ingestion: {source.enabled ? 'Enabled' : 'Disabled'}</p>
                      {source.review_note && <p style={{ color: '#475569', fontSize: 12, margin: '6px 0 0' }}>Review note: {source.review_note}</p>}
                    </div>
                    {source.approval_status === 'approved' && source.enabled && (
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 8, minWidth: 240 }}>
                        <input aria-label={'CSV file for ' + source.name} type="file" accept=".csv,text/csv" disabled={sourceUploadBusy} onChange={event => { setSourceUploadFile(event.target.files?.[0] || null); setSourceUploadPreview(null) }} style={{ ...button, maxWidth: 280 }} />
                        <div style={{ display: 'flex', gap: 7, flexWrap: 'wrap' }}>
                          <button disabled={sourceUploadBusy || !sourceUploadFile} onClick={() => uploadProjectCsv(source.id, true)} style={{ ...button, background: '#fffbeb', color: '#92400e', borderColor: '#fde68a' }}>{sourceUploadBusy ? 'Uploading…' : 'Validate CSV'}</button>
                          <button disabled={sourceUploadBusy || !sourceUploadFile} onClick={() => uploadProjectCsv(source.id, false)} style={{ ...button, background: '#ecfdf5', color: '#166534', borderColor: '#bbf7d0' }}>Import CSV</button>
                        </div>
                        {sourceUploadPreview && (
                          <div style={{ background: '#f8fafc', borderRadius: 9, padding: 10, fontSize: 12, color: '#334155' }}>
                            <strong>Latest {sourceUploadPreview.status === 'dry_run' ? 'validation' : 'import'} result</strong>
                            <p style={{ margin: '5px 0' }}>Rows: {sourceUploadPreview.rows_seen} · New projects: {sourceUploadPreview.projects_created} · Updated: {sourceUploadPreview.projects_updated}</p>
                            <p style={{ margin: '5px 0' }}>New offers: {sourceUploadPreview.offers_created} · Updated offers: {sourceUploadPreview.offers_updated}</p>
                            {sourceUploadPreview.errors?.length > 0 && <ul style={{ margin: '5px 0 0', paddingLeft: 18 }}>{sourceUploadPreview.errors.slice(0, 8).map((error, index) => <li key={index}>{error}</li>)}</ul>}
                          </div>
                        )}
                      </div>
                    )}
                    {source.approval_status === 'pending' && (
                      <div style={{ display: 'flex', gap: 7, alignItems: 'flex-start', flexWrap: 'wrap' }}>
                        {!source.terms_reviewed && <button disabled={sourceBusy === source.id} onClick={() => markSourceTermsReviewed(source.id)} style={{ ...button, background: '#fffbeb', color: '#92400e', borderColor: '#fde68a' }}>Record terms review</button>}
                        <button disabled={sourceBusy === source.id || !source.terms_reviewed} onClick={() => reviewProjectSource(source.id, 'approved')} style={{ ...button, background: source.terms_reviewed ? '#ecfdf5' : '#f1f5f9', color: source.terms_reviewed ? '#166534' : '#94a3b8', borderColor: '#bbf7d0', cursor: source.terms_reviewed ? 'pointer' : 'not-allowed' }} title={source.terms_reviewed ? 'Approve source' : 'Terms must be reviewed first'}><CheckCircle size={14} /> Approve</button>
                        <button disabled={sourceBusy === source.id} onClick={() => reviewProjectSource(source.id, 'rejected')} style={{ ...button, background: '#fff1f2', color: '#9f1239', borderColor: '#fecdd3' }}><XCircle size={14} /> Reject</button>
                      </div>
                    )}
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>

        <section style={{ ...panel, marginTop: 24 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10, flexWrap: 'wrap', marginBottom: 12 }}>
            <div>
              <h2 style={{ color: '#0a1628', fontSize: 18, margin: 0 }}>CSV ingestion history</h2>
              <p style={{ color: '#64748b', fontSize: 13, margin: '5px 0 0' }}>Completed imports from approved project data sources. Validation-only previews remain in moderation audit activity.</p>
            </div>
            <button onClick={loadIngestionRuns} style={button}><RefreshCw size={14} /> Refresh history</button>
          </div>
          {ingestionLoading ? <p style={{ color: '#64748b' }}>Loading ingestion history…</p> : ingestionRuns.length === 0 ? (
            <p style={{ color: '#64748b', margin: 0 }}>No CSV imports recorded yet.</p>
          ) : (
            <div style={{ display: 'grid', gap: 10 }}>
              {ingestionRuns.map(run => (
                <article key={run.id} style={{ border: '1px solid #e8edf4', borderRadius: 12, padding: 13 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10, flexWrap: 'wrap' }}>
                    <div style={{ minWidth: 0 }}>
                      <strong style={{ color: '#0a1628', fontSize: 13 }}>{run.file_name}</strong>
                      <p style={{ color: '#64748b', fontSize: 12, margin: '4px 0' }}>{run.source_name || 'Unknown source'} · {new Date(run.started_at).toLocaleString()}</p>
                    </div>
                    <span style={{ color: run.status === 'completed' ? '#166534' : '#92400e', background: run.status === 'completed' ? '#ecfdf5' : '#fffbeb', borderRadius: 20, padding: '4px 9px', height: 'fit-content', fontSize: 11, fontWeight: 700 }}>{run.status.replaceAll('_', ' ')}</span>
                  </div>
                  <p style={{ color: '#475569', fontSize: 12, margin: '6px 0' }}>Rows: {run.rows_seen} · Projects +{run.projects_created} / updated {run.projects_updated} · Offers +{run.offers_created} / updated {run.offers_updated}</p>
                  {run.errors?.length > 0 && <details style={{ color: '#92400e', fontSize: 12 }}><summary>{run.errors.length} recorded errors (show up to 20)</summary><ul>{run.errors.map((error, index) => <li key={index}>{error}</li>)}</ul></details>}
                </article>
              ))}
            </div>
          )}
          {ingestionMeta.pages > 1 && <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', gap: 12, marginTop: 14 }}>
            <button disabled={ingestionPage <= 1 || ingestionLoading} onClick={() => setIngestionPage(value => value - 1)} style={button}>Previous</button>
            <span style={{ color: '#64748b', fontSize: 13 }}>Page {ingestionPage} of {ingestionMeta.pages} · {ingestionMeta.total} imports</span>
            <button disabled={ingestionPage >= ingestionMeta.pages || ingestionLoading} onClick={() => setIngestionPage(value => value + 1)} style={button}>Next</button>
          </div>}
        </section>

        <section style={{ ...panel, marginTop: 24 }}>
          <h2 style={{ color: '#0a1628', fontSize: 18, margin: '0 0 14px' }}>Moderation activity</h2>
          {auditLoading ? <p style={{ color: '#64748b' }}>Loading activity…</p> : auditLogs.length === 0 ? (
            <p style={{ color: '#64748b', margin: 0 }}>No moderation actions recorded yet.</p>
          ) : (
            <div style={{ display: 'grid', gap: 10 }}>
              {auditLogs.map(log => (
                <div key={log.id} style={{ borderTop: '1px solid #edf0f5', paddingTop: 10, display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
                  <div>
                    <strong style={{ color: '#334155', fontSize: 13 }}>{log.action.replaceAll('_', ' ')}</strong>
                    <p style={{ color: '#64748b', fontSize: 12, margin: '3px 0 0' }}>By {log.actor?.username} · {log.entity_type} #{log.entity_id}</p>
                  </div>
                  <span style={{ color: '#94a3b8', fontSize: 12 }}>{new Date(log.created_at).toLocaleString()}</span>
                </div>
              ))}
            </div>
          )}
        </section>
        {data.pages > 1 && <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', gap: 12, marginTop: 22 }}>
          <button disabled={page <= 1} onClick={() => setPage(value => value - 1)} style={button}>Previous</button>
          <span style={{ color: '#64748b', fontSize: 13 }}>Page {page} of {data.pages}</span>
          <button disabled={page >= data.pages} onClick={() => setPage(value => value + 1)} style={button}>Next</button>
        </div>}
      </div>
    </main>
  )
}
