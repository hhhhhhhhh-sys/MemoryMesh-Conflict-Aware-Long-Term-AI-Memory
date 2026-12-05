import { useCallback, useEffect, useState } from 'react'
import { BrowserRouter, NavLink, Route, Routes, Navigate, useNavigate } from 'react-router-dom'
import axios from 'axios'
import ReactFlow, { Background, Controls, MiniMap } from 'reactflow'
import 'reactflow/dist/style.css'
import { AreaChart, Area, PieChart, Pie, Cell, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts'
import {
  LayoutDashboard, MessageSquare, Database, AlertTriangle, CheckCircle2, Clock3, Share2,
  Settings, Plus, Search, Archive, Edit3, Send, LogOut, Menu, X, BrainCircuit
} from 'lucide-react'
import './App.css'

const API_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'
const EMPTY_NODE_TYPES = {}
const EMPTY_EDGE_TYPES = {}
axios.defaults.baseURL = API_URL

function api() {
  const token = localStorage.getItem('memorymesh_token')
  const client = axios.create({
    baseURL: API_URL,
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  })
  client.interceptors.response.use(response => response, error => {
    if (error.response?.status === 401 && localStorage.getItem('memorymesh_token')) {
      localStorage.removeItem('memorymesh_token')
      localStorage.removeItem('memorymesh_user')
      if (window.location.pathname !== '/auth') window.location.assign('/auth')
    }
    return Promise.reject(error)
  })
  return client
}

function AuthPage() {
  const [mode, setMode] = useState('login')
  const [form, setForm] = useState({ name: '', email: '', password: '' })
  const [error, setError] = useState('')
  const navigate = useNavigate()
  const submitForm = async (event) => {
    event.preventDefault()
    setError('')
    try {
      const path = mode === 'login' ? '/api/auth/login' : '/api/auth/register'
      const payload = mode === 'login'
        ? { email: form.email, password: form.password }
        : form
      const { data } = await axios.post(path, payload)
      localStorage.setItem('memorymesh_token', data.access_token)
      localStorage.setItem('memorymesh_user', JSON.stringify(data.user))
      navigate('/')
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to authenticate')
    }
  }
  return (
    <main className="auth-page">
      <section className="auth-card">
        <div className="brand-mark"><BrainCircuit size={28}/></div>
        <h1>MemoryMesh <span>AI</span></h1>
        <p>{mode === 'login' ? 'Welcome back. Continue managing your knowledge.' : 'Create your memory workspace.'}</p>
        {error && <div className="error-box">{error}</div>}
        <form onSubmit={submitForm}>
          {mode === 'register' && <input placeholder="Full name" value={form.name} onChange={e => setForm({...form, name:e.target.value})} required />}
          <input type="email" placeholder="Email address" value={form.email} onChange={e => setForm({...form, email:e.target.value})} required />
          <input type="password" placeholder="Password" value={form.password} onChange={e => setForm({...form, password:e.target.value})} required />
          <button type="submit">{mode === 'login' ? 'Sign in' : 'Create account'}</button>
        </form>
        <button className="text-button" onClick={() => setMode(mode === 'login' ? 'register' : 'login')}>
          {mode === 'login' ? 'New here? Create an account' : 'Already registered? Sign in'}
        </button>
      </section>
    </main>
  )
}

function Sidebar({ open, setOpen }) {
  const navigate = useNavigate()
  const items = [
    ['/', 'Dashboard', LayoutDashboard],
    ['/chat', 'AI Chat', MessageSquare],
    ['/memories', 'Memory Explorer', Database],
    ['/conflicts', 'Conflict Manager', AlertTriangle],
    ['/timeline', 'Memory Timeline', Clock3],
    ['/graph', 'Knowledge Graph', Share2],
    ['/settings', 'Settings', Settings],
  ]
  const logout = () => {
    api().post('/api/auth/logout').catch(() => {})
    localStorage.removeItem('memorymesh_token')
    localStorage.removeItem('memorymesh_user')
    navigate('/auth')
  }
  return (
    <aside className={`sidebar ${open ? 'open' : ''}`}>
      <div className="sidebar-brand"><div className="brand-mark small"><BrainCircuit size={20}/></div><strong>MemoryMesh</strong></div>
      <button className="sidebar-close" onClick={() => setOpen(false)}><X size={18}/></button>
      <nav>
        {items.map(([to, label, Icon]) => (
          <NavLink key={to} to={to} end={to === '/'} onClick={() => setOpen(false)}>
            <Icon size={18}/><span>{label}</span>
          </NavLink>
        ))}
      </nav>
      <button className="logout" onClick={logout}><LogOut size={18}/> Sign out</button>
    </aside>
  )
}

function Shell({ children }) {
  const [open, setOpen] = useState(false)
  const [databaseStatus, setDatabaseStatus] = useState('checking')
  useEffect(() => {
    api().get('/api/health')
      .then(({ data }) => setDatabaseStatus(data.database === 'connected' ? 'connected' : 'unavailable'))
      .catch(() => setDatabaseStatus('unavailable'))
  }, [])
  return (
    <div className="app-shell">
      <Sidebar open={open} setOpen={setOpen}/>
      <div className="main-column">
        <header className="topbar">
          <button className="menu-button" onClick={() => setOpen(true)}><Menu size={20}/></button>
          <div className="topbar-status"><span className={`status-dot ${databaseStatus}`}/>{databaseStatus === 'checking' ? 'Checking database' : databaseStatus === 'connected' ? 'Database connected' : 'Database unavailable'}</div>
          <div className="avatar">M</div>
        </header>
        <main className="page">{children}</main>
      </div>
    </div>
  )
}

function PageHeader({ title, subtitle, action }) {
  return <div className="page-header"><div><h1>{title}</h1>{subtitle && <p>{subtitle}</p>}</div>{action}</div>
}

function Dashboard() {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    api().get('/api/dashboard').then(r => setData(r.data))
      .catch(err => setError(err.response?.data?.detail || 'Dashboard data could not be loaded'))
  }, [])
  if (error) return <div className="error-box">{error}</div>
  if (!data) return <div className="loading">Loading dashboard…</div>
  const cards = [
    ['Total memories', data.stats.total, 'Database'],
    ['Active memories', data.stats.active, 'Current'],
    ['Historical', data.stats.historical, 'Timeline'],
    ['Conflicts', data.stats.conflicts, 'Detected'],
    ['Pending conflicts', data.stats.pending, 'Review needed'],
    ['Updated memories', data.stats.updated, 'Versioned'],
  ]
  const colors = ['#8b5cf6', '#3b82f6', '#22d3ee', '#f97316', '#ec4899']
  return (
    <>
      <PageHeader title="Dashboard" subtitle="A real-time overview of your memory network"
        action={<NavLink className="primary-button" to="/memories"><Plus size={17}/> Add memory</NavLink>}/>
      <div className="stat-grid">
        {cards.map(([label, value, hint]) => <div className="stat-card" key={label}><div><p>{label}</p><h2>{value}</h2></div><span>{hint}</span></div>)}
      </div>
      <div className="chart-grid">
        <section className="panel">
          <h3>Memory activity</h3>
          <ResponsiveContainer width="100%" height={220}>
            <AreaChart data={data.activity}>
              <defs><linearGradient id="colorActivity" x1="0" y1="0" x2="0" y2="1"><stop offset="5%" stopColor="#8b5cf6" stopOpacity={0.7}/><stop offset="95%" stopColor="#8b5cf6" stopOpacity={0}/></linearGradient></defs>
              <XAxis dataKey="date" hide/><YAxis hide/><Tooltip/><Area type="monotone" dataKey="count" stroke="#9d7cff" fill="url(#colorActivity)"/>
            </AreaChart>
          </ResponsiveContainer>
        </section>
        <section className="panel">
          <h3>Memory categories</h3>
          {data.category_distribution.length ? <ResponsiveContainer width="100%" height={220}><PieChart>
            <Pie data={data.category_distribution} dataKey="value" nameKey="name" innerRadius={55} outerRadius={78} paddingAngle={4}>
              {data.category_distribution.map((_, i) => <Cell key={i} fill={colors[i % colors.length]}/>)}
            </Pie><Tooltip/>
          </PieChart></ResponsiveContainer> : <div className="empty">No categories yet</div>}
        </section>
      </div>
      <section className="panel">
        <h3>Recent memory updates</h3>
        {data.recent_memories.length ? data.recent_memories.map(m => <div className="activity-row" key={m.id}><div className="activity-icon"><Database size={16}/></div><div><strong>{m.information}</strong><p>{m.category} · {m.status}</p></div><span>{new Date(m.updated_at).toLocaleDateString()}</span></div>) : <div className="empty">No memories stored</div>}
      </section>
      <div className="dashboard-lists">
        <section className="panel"><h3>Recently detected conflicts</h3>
          {data.recent_conflicts.length ? data.recent_conflicts.map(c => <div className="activity-row" key={c.id}><div className="activity-icon conflict-icon"><AlertTriangle size={16}/></div><div><strong>{c.details}</strong><p>{c.type} · {c.status}</p></div></div>) : <div className="empty compact">No conflicts detected</div>}
        </section>
        <section className="panel"><h3>Recent user activity</h3>
          {data.recent_activity.length ? data.recent_activity.map(item => <div className="activity-row" key={item.id}><div><strong>{item.action.replaceAll('_',' ')}</strong><p>{item.details}</p></div><span>{new Date(item.created_at).toLocaleDateString()}</span></div>) : <div className="empty compact">No recent activity</div>}
        </section>
      </div>
    </>
  )
}

function Chat() {
  const [messages, setMessages] = useState([])
  const [sources, setSources] = useState([])
  const [input, setInput] = useState('')
  const [conversation, setConversation] = useState(null)
  const [history, setHistory] = useState([])
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const loadHistory = async () => {
    try { const { data } = await api().get('/api/chat/history'); setHistory(data) }
    catch (err) { setError(err.response?.data?.detail || 'Conversation history could not be loaded') }
  }
  useEffect(() => { loadHistory() }, [])
  const openConversation = (item) => {
    setConversation(item.id)
    setMessages(item.messages)
    setSources([])
    setError('')
  }
  const newConversation = () => {
    setConversation(null)
    setMessages([])
    setSources([])
    setError('')
  }
  const send = async (event) => {
    event.preventDefault()
    if (!input.trim()) return
    const text = input
    setInput('')
    setError('')
    setMessages(m => [...m, { role: 'user', content: text }])
    setLoading(true)
    try {
      const { data } = await api().post('/api/chat', { message: text, conversation_id: conversation })
      setConversation(data.conversation_id)
      setMessages(m => [...m, { role: 'assistant', content: data.answer }])
      setSources(data.sources)
      loadHistory()
    } catch (err) {
      setError(err.response?.data?.detail || 'Chat request failed')
      setMessages(m => [...m, { role: 'assistant', content: err.response?.data?.detail || 'Chat request failed.' }])
    } finally { setLoading(false) }
  }
  return (
    <>
      <PageHeader title="AI Chat" subtitle="Ask questions or introduce new information"/>
      {error && <div className="error-box">{error}</div>}
      <div className="chat-layout">
        <aside className="chat-history">
          <button className="primary-button" onClick={newConversation}><Plus size={16}/> New chat</button>
          <h3>Conversations</h3>
          {history.map(item => <button className={`conversation-link ${conversation === item.id ? 'selected' : ''}`} key={item.id} onClick={() => openConversation(item)}>{item.title}</button>)}
          {!history.length && <p className="muted">No conversations yet</p>}
        </aside>
        <section className="chat-panel">
          <div className="chat-messages">
            {!messages.length && <div className="chat-empty"><BrainCircuit size={38}/><h3>What would you like to remember?</h3><p>Try: “Our company uses MySQL.”</p></div>}
            {messages.map((m, i) => <div className={`chat-message ${m.role}`} key={i}><strong>{m.role === 'user' ? 'You' : 'MemoryMesh'}</strong><p>{m.content}</p></div>)}
            {loading && <div className="chat-message assistant"><strong>MemoryMesh</strong><p>Thinking…</p></div>}
          </div>
          <form className="chat-form" onSubmit={send}><input value={input} onChange={e => setInput(e.target.value)} placeholder="Enter information or ask a question…"/><button disabled={loading}><Send size={18}/></button></form>
        </section>
        <aside className="sources-panel"><h3>Supporting sources</h3>{sources.length ? sources.map((s, i) => <div className="source-card" key={`${s.id}-${i}`}><span>{Math.round((s.confidence || 0) * 100)}% · {s.status}</span><p>{s.information}</p></div>) : <p className="muted">Sources used in the latest response will appear here.</p>}</aside>
      </div>
    </>
  )
}

function Memories() {
  const [items, setItems] = useState([])
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('')
  const [category, setCategory] = useState('')
  const [showForm, setShowForm] = useState(false)
  const [selected, setSelected] = useState(null)
  const [editing, setEditing] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [form, setForm] = useState({ information: '', category: 'General', confidence: 0.8 })
  const load = useCallback(async () => {
    try {
      const { data } = await api().get('/api/memories', { params: { search, status, category } })
      setItems(data)
      setError('')
    } catch (err) {
      setError(err.response?.data?.detail || 'Memories could not be loaded')
    }
  }, [search, status, category])
  useEffect(() => {
    const timer = setTimeout(load, 180)
    return () => clearTimeout(timer)
  }, [load])
  const inspect = async (id) => {
    try {
      const { data } = await api().get(`/api/memories/${id}`)
      setSelected(data)
      setEditing(false)
      setError('')
    } catch (err) {
      setError(err.response?.data?.detail || 'Memory details could not be loaded')
    }
  }
  const submit = async (event) => {
    event.preventDefault()
    setError('')
    try {
      const { data } = await api().post('/api/memories', form)
      setShowForm(false)
      setForm({ information: '', category: 'General', confidence: 0.8 })
      setNotice(data.classification === 'duplicate' ? 'That fact already exists; its source was added.' : data.classification === 'conflict' ? 'Possible conflict detected and sent for review.' : 'Memory saved.')
      load()
    } catch (err) {
      setError(err.response?.data?.detail || 'Memory could not be saved')
    }
  }
  const saveEdit = async (event) => {
    event.preventDefault()
    try {
      await api().put(`/api/memories/${selected.memory.id}`, { ...form, reason: 'Edited in Memory Explorer' })
      setNotice('Memory updated and previous value preserved in its history.')
      setEditing(false)
      await inspect(selected.memory.id)
      load()
    } catch (err) {
      setError(err.response?.data?.detail || 'Memory could not be updated')
    }
  }
  const beginEdit = () => {
    setForm({ information: selected.memory.information, category: selected.memory.category, confidence: selected.memory.confidence })
    setEditing(true)
  }
  const archive = async (id) => {
    try {
      await api().post(`/api/memories/${id}/archive`)
      setNotice('Memory archived.')
      if (selected?.memory.id === id) setSelected(null)
      load()
    } catch (err) {
      setError(err.response?.data?.detail || 'Memory could not be archived')
    }
  }
  return (
    <>
      <PageHeader title="Memory Explorer" subtitle="Search, inspect, edit, and organize stored knowledge"
        action={<button className="primary-button" onClick={() => setShowForm(true)}><Plus size={17}/> Add memory</button>}/>
      {error && <div className="error-box">{error}</div>}{notice && <div className="success-box">{notice}<button onClick={() => setNotice('')}><X size={14}/></button></div>}
      <div className="toolbar"><div className="search-box"><Search size={16}/><input value={search} onChange={e => setSearch(e.target.value)} placeholder="Search memories"/></div><select value={category} onChange={e => setCategory(e.target.value)}><option value="">All categories</option><option>Technology</option><option>People</option><option>Projects</option><option>Preferences</option><option>General</option></select><select value={status} onChange={e => setStatus(e.target.value)}><option value="">All statuses</option><option>active</option><option>historical</option><option>disputed</option><option>archived</option><option>context-dependent</option></select></div>
      <section className="panel table-panel">
        <table><thead><tr><th>Memory ID</th><th>Information</th><th>Category</th><th>Source</th><th>Confidence</th><th>Valid from</th><th>Valid until</th><th>Status</th><th>Created</th><th>Actions</th></tr></thead>
        <tbody>{items.map(m => <tr key={m.id}><td>{m.id.slice(0,8)}</td><td><button className="table-link" onClick={() => inspect(m.id)}>{m.information}</button></td><td>{m.category}</td><td>{m.source}</td><td>{Math.round(m.confidence*100)}%</td><td>{m.valid_from ? new Date(m.valid_from).toLocaleDateString() : '—'}</td><td>{m.valid_until ? new Date(m.valid_until).toLocaleDateString() : 'Current'}</td><td><span className={`status ${m.status}`}>{m.status}</span></td><td>{m.created_at ? new Date(m.created_at).toLocaleDateString() : '—'}</td><td><button className="icon-button" title="View details" onClick={() => inspect(m.id)}><Edit3 size={16}/></button><button className="icon-button" title="Archive" onClick={() => archive(m.id)}><Archive size={16}/></button></td></tr>)}</tbody></table>
        {!items.length && !error && <div className="empty">No memories match this view</div>}
      </section>
      {showForm && <div className="modal-backdrop"><form className="modal" onSubmit={submit}><div className="modal-head"><h3>Add new memory</h3><button type="button" onClick={() => setShowForm(false)}><X size={18}/></button></div>{error && <div className="error-box">{error}</div>}<textarea value={form.information} onChange={e => setForm({...form, information:e.target.value})} placeholder="Information to remember" required/><select value={form.category} onChange={e => setForm({...form, category:e.target.value})}><option>General</option><option>Technology</option><option>People</option><option>Projects</option><option>Preferences</option></select><label>Confidence <input type="range" min="0.1" max="1" step="0.05" value={form.confidence} onChange={e => setForm({...form, confidence:+e.target.value})}/><span>{Math.round(form.confidence*100)}%</span></label><button className="primary-button" type="submit">Save memory</button></form></div>}
      {selected && <div className="modal-backdrop"><section className="modal detail-modal"><div className="modal-head"><h3>{editing ? 'Edit memory' : 'Memory details'}</h3><button type="button" onClick={() => {setSelected(null);setEditing(false)}}><X size={18}/></button></div>
        {editing ? <form onSubmit={saveEdit} className="detail-edit">{error && <div className="error-box">{error}</div>}<textarea value={form.information} onChange={e => setForm({...form, information:e.target.value})} required/><select value={form.category} onChange={e => setForm({...form, category:e.target.value})}><option>General</option><option>Technology</option><option>People</option><option>Projects</option><option>Preferences</option></select><label>Confidence <input type="range" min="0" max="1" step="0.05" value={form.confidence} onChange={e => setForm({...form, confidence:+e.target.value})}/>{Math.round(form.confidence*100)}%</label><div className="modal-actions"><button type="button" className="secondary-button" onClick={() => setEditing(false)}>Cancel</button><button className="primary-button">Save changes</button></div></form> : <>
          <p className="detail-information">{selected.memory.information}</p><div className="detail-meta"><span>Category: {selected.memory.category}</span><span>Source: {selected.memory.source}</span><span>Confidence: {Math.round(selected.memory.confidence*100)}%</span><span>Status: {selected.memory.status}</span><span>Valid from: {new Date(selected.memory.valid_from).toLocaleString()}</span><span>Valid until: {selected.memory.valid_until ? new Date(selected.memory.valid_until).toLocaleString() : 'Current'}</span></div>
          <h4>Sources</h4>{selected.sources.map(s => <p className="detail-row" key={s.id}>{s.source_type} · {s.verification_status} · {Math.round(s.confidence*100)}%<small>{s.original_statement}</small></p>)}
          <h4>Version history</h4>{selected.versions.length ? selected.versions.map(v => <p className="detail-row" key={v.id}>{v.information}<small>{v.reason} · {new Date(v.valid_from).toLocaleString()} — {v.valid_until ? new Date(v.valid_until).toLocaleString() : 'Current'}</small></p>) : <p className="muted">No previous versions</p>}
          <h4>Connected memories</h4>{selected.connected_memories.length ? selected.connected_memories.map(m => <p className="detail-row" key={m.id}>{m.information}</p>) : <p className="muted">No connected memories</p>}
          <div className="modal-actions"><button className="secondary-button" onClick={beginEdit}><Edit3 size={15}/> Edit</button><button className="secondary-button" onClick={() => archive(selected.memory.id)}><Archive size={15}/> Archive</button></div>
        </>}
      </section></div>}
    </>
  )
}

function Conflicts() {
  const [items, setItems] = useState([])
  const [history, setHistory] = useState({})
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const load = async () => {
    try { const { data } = await api().get('/api/conflicts'); setItems(data); setError('') }
    catch (err) { setError(err.response?.data?.detail || 'Conflicts could not be loaded') }
  }
  useEffect(() => { load() }, [])
  const resolve = async (id, action) => {
    setError('')
    try {
      await api().post(`/api/conflicts/${id}/resolve`, { action })
      setNotice(action === 'manual_review' || action === 'unresolved' ? 'Conflict left pending review.' : 'Conflict resolution recorded.')
      load()
    } catch (err) { setError(err.response?.data?.detail || 'Conflict could not be resolved') }
  }
  const showHistory = async (id) => {
    try { const { data } = await api().get(`/api/conflicts/${id}/history`); setHistory({...history, [id]:data}) }
    catch (err) { setError(err.response?.data?.detail || 'Resolution history could not be loaded') }
  }
  return <>
    <PageHeader title="Conflict Manager" subtitle="Review evidence and resolve conflicting memories"/>
    {error && <div className="error-box">{error}</div>}{notice && <div className="success-box">{notice}</div>}
    <div className="conflict-list">{items.length ? items.map(c => <section className="panel conflict-card" key={c.id}>
      <div className="conflict-head"><span className="conflict-type">{c.conflict_type}</span><span className={`status ${c.status}`}>{c.status}</span></div>
      <div className="conflict-comparison"><div><small>Existing information</small><p>{c.old_memory?.information || 'Unavailable'}</p><span>{c.old_memory?.source} · {Math.round((c.old_memory?.confidence || 0)*100)}%</span></div><div><small>New information</small><p>{c.new_memory?.information || 'Unavailable'}</p><span>{c.new_memory?.source} · {Math.round((c.new_memory?.confidence || 0)*100)}%</span></div></div>
      <p>{c.details}</p><small>{c.recommendation}</small>
      {c.status !== 'resolved' && <div className="conflict-actions"><button onClick={() => resolve(c.id,'accept_new')}>Accept new information</button><button onClick={() => resolve(c.id,'keep_context')}>Keep both as context-dependent</button><button onClick={() => resolve(c.id,'unresolved')}>Mark unresolved</button><button onClick={() => resolve(c.id,'reject_new')}>Reject new information</button><button onClick={() => resolve(c.id,'manual_review')}>Request manual review</button></div>}
      <button className="text-button" onClick={() => showHistory(c.id)}>View resolution history</button>
      {history[c.id]?.map(h => <div className="history-row" key={h.id}>{h.action.replaceAll('_',' ')} · {new Date(h.created_at).toLocaleString()} {h.notes && `· ${h.notes}`}</div>)}
    </section>) : <div className="panel empty">No conflicts detected</div>}</div>
  </>
}

function Timeline() {
  const [items, setItems] = useState([])
  const [date, setDate] = useState('')
  const [error, setError] = useState('')
  const load = async () => {
    try { const { data } = await api().get('/api/timeline'); setItems(data); setError('') }
    catch (err) { setError(err.response?.data?.detail || 'Timeline could not be loaded') }
  }
  useEffect(() => { load() }, [])
  const lookup = async () => {
    if (!date) { setError('Choose a date first'); return }
    try {
      const { data } = await api().get('/api/timeline/date', { params: { date } })
      setItems(data.map(m => ({ ...m, date:m.valid_from, reason:'Valid during selected date' })))
      setError('')
    } catch (err) { setError(err.response?.data?.detail || 'Historical memories could not be loaded') }
  }
  return <>
    <PageHeader title="Memory Timeline" subtitle="Trace how information changed over time"/>
    <div className="toolbar"><input type="date" value={date} onChange={e => setDate(e.target.value)}/><button className="secondary-button" onClick={lookup}>Retrieve memories</button><button className="text-button" onClick={() => {setDate('');load()}}>Reset</button></div>
    {error && <div className="error-box">{error}</div>}
    <div className="timeline">{items.map((item,i) => <div className="timeline-item" key={`${item.id}-${i}`}><div className="timeline-dot"/><div className="timeline-date">{item.date ? new Date(item.date).toLocaleDateString() : 'Unknown'}</div><div className="panel timeline-content"><strong>{item.information}</strong><p>{item.reason}</p><small>{item.source || 'Unknown source'} · <span className={`status ${item.status}`}>{item.status}</span>{item.valid_until && ` · through ${new Date(item.valid_until).toLocaleDateString()}`}</small></div></div>)}
      {!items.length && !error && <div className="panel empty">No memory history for this date</div>}</div>
  </>
}

function Graph() {
  const [graph, setGraph] = useState({ nodes: [], edges: [] })
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('')
  const [error, setError] = useState('')
  const [selected, setSelected] = useState(null)
  const [relation, setRelation] = useState({ source_memory_id: '', target_memory_id: '', relationship_type: 'related', label: '' })
  const load = async () => {
    try { const { data } = await api().get('/api/graph'); setGraph(data); setError('') }
    catch (err) { setError(err.response?.data?.detail || 'Knowledge graph could not be loaded') }
  }
  useEffect(() => { load() }, [])
  const categories = [...new Set(graph.nodes.map(n => n.category).filter(Boolean))]
  const matches = graph.nodes.filter(n => (!search || n.label.toLowerCase().includes(search.toLowerCase())) && (!category || n.category === category))
  const nodes = matches.map((n,i) => ({
    id:n.id, position:{x:(i%3)*280+40,y:Math.floor(i/3)*160+40},
    data:{label:n.label}, style:{background:n.status==='active'?'#7c3aed':n.status==='historical'?'#475569':'#9a5c1a',color:'#fff',border:'1px solid #a78bfa',borderRadius:10,padding:12,width:220}
  }))
  const inspectNode = async (_, node) => {
    try { const { data } = await api().get(`/api/memories/${node.id}`); setSelected(data) }
    catch (err) { setError(err.response?.data?.detail || 'Memory details could not be loaded') }
  }
  const addRelationship = async (event) => {
    event.preventDefault()
    try {
      await api().post('/api/relationships', relation)
      setRelation({ source_memory_id: '', target_memory_id: '', relationship_type: 'related', label: '' })
      load()
    } catch (err) { setError(err.response?.data?.detail || 'Relationship could not be saved') }
  }
  return <>
    <PageHeader title="Knowledge Graph" subtitle="Explore relationships generated from stored memories"/>
    {error && <div className="error-box">{error}</div>}
    <div className="toolbar"><div className="search-box"><Search size={16}/><input value={search} onChange={e => setSearch(e.target.value)} placeholder="Search graph"/></div><select value={category} onChange={e => setCategory(e.target.value)}><option value="">All categories</option>{categories.map(c => <option key={c}>{c}</option>)}</select></div>
    <section className="graph-panel">{nodes.length ? <ReactFlow nodes={nodes} edges={graph.edges.filter(e => nodes.some(n=>n.id===e.source)&&nodes.some(n=>n.id===e.target)).map(e=>({...e,type:'smoothstep',animated:e.type==='conflict'}))} nodeTypes={EMPTY_NODE_TYPES} edgeTypes={EMPTY_EDGE_TYPES} onNodeClick={inspectNode} fitView><Background/><Controls/><MiniMap/></ReactFlow> : <div className="empty">No graph nodes match this filter</div>}</section>
    <section className="panel relation-form"><h3>Add relationship</h3><form onSubmit={addRelationship}><select required value={relation.source_memory_id} onChange={e=>setRelation({...relation,source_memory_id:e.target.value})}><option value="">From memory…</option>{graph.nodes.map(n=><option key={n.id} value={n.id}>{n.label}</option>)}</select><select required value={relation.target_memory_id} onChange={e=>setRelation({...relation,target_memory_id:e.target.value})}><option value="">To memory…</option>{graph.nodes.map(n=><option key={n.id} value={n.id}>{n.label}</option>)}</select><input value={relation.relationship_type} onChange={e=>setRelation({...relation,relationship_type:e.target.value})} placeholder="Relationship type" required/><input value={relation.label} onChange={e=>setRelation({...relation,label:e.target.value})} placeholder="Display label (optional)"/><button className="primary-button">Create link</button></form></section>
    {selected && <div className="modal-backdrop"><section className="modal"><div className="modal-head"><h3>Graph memory</h3><button onClick={()=>setSelected(null)}><X size={18}/></button></div><p>{selected.memory.information}</p><span className={`status ${selected.memory.status}`}>{selected.memory.status}</span><p className="muted">{selected.memory.category} · {selected.memory.source}</p></section></div>}
  </>
}

function SettingsPage() {
  const [settings, setSettings] = useState(null)
  const [threshold, setThreshold] = useState(0.7)
  const [retention, setRetention] = useState(0)
  const [profile, setProfile] = useState({ name: '', email: '' })
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [aiValidation, setAiValidation] = useState(null)
  const [validatingAI, setValidatingAI] = useState(false)
  useEffect(() => {
    api().get('/api/settings').then(r => {
      setSettings(r.data)
      setThreshold(r.data.confidence_threshold)
      setRetention(r.data.retention_days)
      setProfile({ name: r.data.profile.name, email: r.data.profile.email })
    }).catch(err => setError(err.response?.data?.detail || 'Settings could not be loaded'))
  }, [])
  const save = async (event) => {
    event.preventDefault()
    try {
      const { data } = await api().put('/api/settings', { confidence_threshold: threshold, retention_days: retention })
      setThreshold(data.confidence_threshold); setRetention(data.retention_days)
      setNotice('Preferences saved.'); setError('')
    } catch (err) { setError(err.response?.data?.detail || 'Settings could not be saved') }
  }
  const saveProfile = async (event) => {
    event.preventDefault()
    try {
      const { data } = await api().put('/api/auth/me', profile)
      setProfile({ name: data.name, email: data.email })
      setSettings({ ...settings, profile: data })
      setNotice('Profile saved.'); setError('')
    } catch (err) { setError(err.response?.data?.detail || 'Profile could not be saved') }
  }
  const validateAI = async () => {
    setValidatingAI(true)
    setAiValidation(null)
    try {
      const { data } = await api().post('/api/settings/ai/validate')
      setAiValidation({
        ok: true,
        title: 'AI connection verified',
        message: `OpenAI accepted a test request for ${data.model}.`,
      })
    } catch (err) {
      const detail = err.response?.data?.detail || 'OpenAI connection could not be validated.'
      const lowerDetail = detail.toLowerCase()
      let category = 'error'
      let title = 'Could not verify AI connection'
      let message = 'Check the API key, model access, and backend network connection.'
      if (lowerDetail.includes('insufficient_quota')) {
        category = 'usage-limit'
        title = 'API usage limit reached'
        message = 'This OpenAI project has no available quota. Update billing or its usage budget, then try again.'
      } else if (lowerDetail.includes('rate_limit_exceeded')) {
        category = 'usage-limit'
        title = 'Temporary request limit reached'
        message = 'OpenAI is receiving requests faster than this account allows. Wait briefly before trying again.'
      } else if (lowerDetail.includes('ratelimiterror')) {
        category = 'usage-limit'
        title = 'OpenAI usage limit reached'
        message = 'Check API billing and project usage limits. This is controlled by the OpenAI account.'
      } else if (lowerDetail.includes('authenticationerror')) {
        title = 'OpenAI rejected the API key'
        message = 'Check that the key is active and belongs to the intended OpenAI project.'
      } else if (lowerDetail.includes('permissiondeniederror') || lowerDetail.includes('notfounderror')) {
        title = 'OpenAI model access unavailable'
        message = 'Check the configured model name and whether this project can use it.'
      }
      setAiValidation({
        ok: false,
        category,
        title,
        message,
        detail,
      })
    } finally {
      setValidatingAI(false)
    }
  }
  if (!settings) return <>{error && <div className="error-box">{error}</div>}<div className="loading">Loading settings…</div></>
  return <>
    <PageHeader title="Settings" subtitle="Configure MemoryMesh and inspect integration status"/>
    {error && <div className="error-box">{error}</div>}{notice && <div className="success-box">{notice}</div>}
    <div className="settings-grid">
      <section className="panel ai-config-panel">
        <h3>AI configuration</h3>
        <div className="setting-row"><span>Provider</span><strong>{settings.ai.provider}</strong></div>
        <div className="setting-row"><span>Model</span><strong>{settings.ai.model}</strong></div>
        <div className="setting-row">
          <span>API status</span>
          <strong className={aiValidation?.ok ? 'success' : 'warning'}>
            {aiValidation?.ok ? 'Connection verified'
              : aiValidation?.category === 'usage-limit' ? 'Usage limit reached'
                : aiValidation ? 'Validation needs attention'
                  : settings.ai.configured ? 'Key configured · not validated' : 'Deterministic demo mode · API key missing'}
          </strong>
        </div>
        <p className="muted">The connection check sends a short test prompt without memory data and may incur minimal API usage.</p>
        <button type="button" className="secondary-button" disabled={!settings.ai.configured || validatingAI} onClick={validateAI}>
          {validatingAI ? 'Validating…' : 'Validate OpenAI connection'}
        </button>
        {aiValidation && <div className={`ai-validation-card ${aiValidation.ok ? 'is-success' : 'is-warning'}`} role="status" aria-live="polite">
          {aiValidation.ok ? <CheckCircle2 size={20}/> : <AlertTriangle size={20}/>}
          <div>
            <strong>{aiValidation.title}</strong>
            <p>{aiValidation.message}</p>
            {aiValidation.detail && <details><summary>Technical details</summary><code>{aiValidation.detail}</code></details>}
          </div>
        </div>}
      </section>
      <section className="panel"><h3>Database</h3><div className="setting-row"><span>Engine</span><strong>{settings.database.provider}</strong></div><div className="setting-row"><span>Database</span><strong>{settings.database.name}</strong></div><div className="setting-row"><span>Status</span><strong className="success">{settings.database.status}</strong></div></section>
      <form className="panel preferences-form" onSubmit={save}><h3>Memory preferences</h3><label>Confidence threshold <strong>{Math.round(threshold*100)}%</strong><input type="range" min="0" max="1" step="0.05" value={threshold} onChange={e=>setThreshold(+e.target.value)}/></label><label>Data retention (days; 0 means keep indefinitely)<input type="number" min="0" max="36500" value={retention} onChange={e=>setRetention(+e.target.value)}/></label><div className="setting-row"><span>Profile</span><strong>{settings.profile.name}</strong></div><div className="setting-row"><span>Role</span><strong>{settings.profile.role}</strong></div><button className="primary-button">Save preferences</button></form>
      <form className="panel preferences-form" onSubmit={saveProfile}><h3>User profile</h3><label>Name<input value={profile.name} onChange={e=>setProfile({...profile,name:e.target.value})} required maxLength={120}/></label><label>Email<input type="email" value={profile.email} onChange={e=>setProfile({...profile,email:e.target.value})} required/></label><button className="secondary-button">Save profile</button></form>
    </div>
  </>
}

function ProtectedRoutes() {
  const token = localStorage.getItem('memorymesh_token')
  if (!token) return <Navigate to="/auth" replace/>
  return <Shell><Routes><Route path="/" element={<Dashboard/>}/><Route path="/chat" element={<Chat/>}/><Route path="/memories" element={<Memories/>}/><Route path="/conflicts" element={<Conflicts/>}/><Route path="/timeline" element={<Timeline/>}/><Route path="/graph" element={<Graph/>}/><Route path="/settings" element={<SettingsPage/>}/><Route path="*" element={<Navigate to="/" replace/>}/></Routes></Shell>
}

export default function App() {
  return <BrowserRouter><Routes><Route path="/auth" element={<AuthPage/>}/><Route path="/*" element={<ProtectedRoutes/>}/></Routes></BrowserRouter>
}
