import { FormEvent, useEffect, useMemo, useRef, useState } from 'react'
import {
  BookOpen, Bot, CheckCircle2, ChevronLeft, CircleAlert, Copy, Database,
  FileSearch, Gauge, Globe2, KeyRound, LibraryBig, LogIn, LogOut, Menu, MessageCirclePlus,
  Moon, PanelRightClose, Search, Send, ShieldCheck, Sparkles, Sun, ThumbsDown,
  ThumbsUp, Trash2, UserRound, Users, X,
} from 'lucide-react'
import { ApiError, api } from './lib/api'
import type {
  AnswerMode, ApiKeyCreated, ApiKeyInfo, AuthSession, ChatResponse, Citation, Confidence,
  Conversation, Language, Metrics, ReviewStatus, SearchResult, Source, UiMessage, User,
} from './types'
import './styles.css'

type View = 'chat' | 'sources' | 'account' | 'admin'
type AuthMode = 'login' | 'register'

const languageNames: Record<Language, string> = { fa: 'فارسی', ar: 'العربية', ku: 'کوردی', en: 'English' }
const confidenceNames: Record<Confidence, string> = {
  high: 'اطمینان بالا', medium: 'اطمینان متوسط', low: 'اطمینان پایین', none: 'شاهد کافی نیست',
}
const reviewStatusNames: Record<ReviewStatus, string> = {
  pending: 'در انتظار بررسی', reviewed: 'بازبینی‌شده', verified: 'تأییدشده',
}
const suggestions = [
  'دیدگاه منابع درباره اهمیت نیت در عمل چیست؟',
  'آداب گفت‌وگو و اختلاف نظر را با استناد توضیح بده.',
  'منابع درباره مسئولیت‌پذیری فردی چه می‌گویند؟',
]

function formatDate(value?: string) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return new Intl.DateTimeFormat('fa-IR', { dateStyle: 'medium', timeStyle: 'short' }).format(date)
}

function messageFromError(error: unknown) {
  if (error instanceof ApiError) return error.requestId ? error.message + ' — شناسه: ' + error.requestId : error.message
  return 'خطای پیش‌بینی‌نشده رخ داد. دوباره تلاش کنید.'
}

function Brand({ compact = false }: { compact?: boolean }) {
  return <div className={'brand ' + (compact ? 'brand--compact' : '')}>
    <div className="brand__mark" aria-hidden="true"><BookOpen size={22} /></div>
    {!compact && <div><strong>بَیان</strong><span>پژوهش‌یار منابع اسلامی</span></div>}
  </div>
}

function AuthDialog({ mode, onClose, onAuthenticated }: {
  mode: AuthMode
  onClose: () => void
  onAuthenticated: (user: User) => void
}) {
  const [activeMode, setActiveMode] = useState<AuthMode>(mode)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [language, setLanguage] = useState<Language>('fa')
  const dialogRef = useRef<HTMLElement>(null)

  useEffect(() => {
    const previousFocus = document.activeElement as HTMLElement | null
    const focusable = () => Array.from(dialogRef.current?.querySelectorAll<HTMLElement>('button:not(:disabled), input:not(:disabled), select:not(:disabled)') || [])
    const frame = requestAnimationFrame(() => focusable()[0]?.focus())
    function handleKeydown(event: KeyboardEvent) {
      if (event.key === 'Escape') onClose()
      if (event.key !== 'Tab') return
      const elements = focusable()
      if (!elements.length) return
      const first = elements[0]
      const last = elements[elements.length - 1]
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus() }
      if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus() }
    }
    document.addEventListener('keydown', handleKeydown)
    return () => { cancelAnimationFrame(frame); document.removeEventListener('keydown', handleKeydown); previousFocus?.focus() }
  }, [])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')
    setBusy(true)
    const data = new FormData(event.currentTarget)
    try {
      const user = activeMode === 'login'
        ? await api.login(String(data.get('identity')), String(data.get('password')))
        : await api.register(String(data.get('username')), String(data.get('email')), String(data.get('password')), language)
      onAuthenticated(user)
      onClose()
    } catch (caught) {
      setError(messageFromError(caught))
    } finally {
      setBusy(false)
    }
  }

  return <div className="modal-backdrop" role="presentation" onMouseDown={(event) => {
    if (event.currentTarget === event.target) onClose()
  }}>
    <section ref={dialogRef} className="auth-card" role="dialog" aria-modal="true" aria-labelledby="auth-title">
      <button className="icon-button auth-card__close" onClick={onClose} aria-label="بستن"><X /></button>
      <Brand />
      <div className="auth-tabs" role="tablist">
        <button className={activeMode === 'login' ? 'active' : ''} onClick={() => { setActiveMode('login'); setError('') }}>ورود</button>
        <button className={activeMode === 'register' ? 'active' : ''} onClick={() => { setActiveMode('register'); setError('') }}>ساخت حساب</button>
      </div>
      <h2 id="auth-title">{activeMode === 'login' ? 'خوش آمدید' : 'حساب امن خود را بسازید'}</h2>
      <p className="muted">گفت‌وگوهای حساب‌دار ذخیره می‌شوند؛ حالت مهمان بدون ذخیره‌سازی است.</p>
      <form onSubmit={submit} className="form-stack">
        {activeMode === 'register' && <>
          <label>نام کاربری<input name="username" minLength={3} maxLength={40} autoComplete="username" required /></label>
          <label>ایمیل<input name="email" type="email" autoComplete="email" required /></label>
        </>}
        {activeMode === 'login' && <label>نام کاربری یا ایمیل<input name="identity" autoComplete="username" required autoFocus /></label>}
        <label>رمز عبور<input name="password" type="password" minLength={activeMode === 'register' ? 12 : 1} maxLength={128} autoComplete={activeMode === 'login' ? 'current-password' : 'new-password'} required /></label>
        {activeMode === 'register' && <label>زبان پاسخ<select value={language} onChange={(event) => setLanguage(event.target.value as Language)}>{Object.entries(languageNames).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>}
        {error && <div className="inline-alert" role="alert"><CircleAlert size={18} />{error}</div>}
        <button className="primary-button" disabled={busy}>{busy ? 'در حال بررسی…' : activeMode === 'login' ? 'ورود امن' : 'ایجاد حساب'}</button>
      </form>
    </section>
  </div>
}

function CitationDrawer({ citation, onClose }: { citation: Citation | null; onClose: () => void }) {
  const drawerRef = useRef<HTMLElement>(null)
  useEffect(() => {
    if (!citation) return
    function handleKeydown(event: KeyboardEvent) { if (event.key === 'Escape') onClose() }
    document.addEventListener('keydown', handleKeydown)
    drawerRef.current?.focus()
    return () => document.removeEventListener('keydown', handleKeydown)
  }, [citation])
  if (!citation) return null
  return <aside ref={drawerRef} className="citation-drawer" role="dialog" aria-modal="true" tabIndex={-1} aria-label="جزئیات منبع">
    <div className="drawer__header">
      <div><span className="eyebrow">شاهد شماره {citation.index}</span><h2>{citation.book}</h2></div>
      <button className="icon-button" onClick={onClose} aria-label="بستن منبع"><X /></button>
    </div>
    <div className="verification-badge"><ShieldCheck size={18} />{citation.verified ? 'منبع توسط انسان تأیید شده است' : 'منبع هنوز نیازمند بررسی انسانی است'}</div>
    <blockquote>{citation.excerpt}</blockquote>
    <dl className="source-details">
      {citation.author && <><dt>نویسنده</dt><dd>{citation.author}</dd></>}
      {citation.volume && <><dt>جلد</dt><dd>{citation.volume}</dd></>}
      {citation.page && <><dt>صفحه</dt><dd>{citation.page}</dd></>}
      {citation.chapter && <><dt>باب / فصل</dt><dd>{citation.chapter}</dd></>}
      {citation.verse_key && <><dt>آیه</dt><dd>{citation.verse_key}</dd></>}
      {citation.hadith_number && <><dt>شماره حدیث</dt><dd>{citation.hadith_number}</dd></>}
      <dt>امتیاز ارتباط</dt><dd>{Math.round(citation.relevance_score * 100)}٪</dd>
      <dt>اعتبار منبع</dt><dd>{citation.authority_rank} از ۱۰۰</dd>
    </dl>
    <p className="drawer-note">برای مسائل شخصی یا اختلافی، متن کامل منبع و نظر متخصص واجد صلاحیت را نیز بررسی کنید.</p>
  </aside>
}

function ResponseCard({ message, onCitation, onFeedback }: {
  message: UiMessage
  onCitation: (citation: Citation) => void
  onFeedback: (response: ChatResponse, rating: number) => void
}) {
  if (message.pending) return <article className="message message--assistant loading-card" aria-live="polite">
    <div className="assistant-avatar"><Sparkles size={18} /></div>
    <div><strong>در حال بررسی منابع</strong><div className="loading-lines"><i /><i /><i /></div></div>
  </article>
  if (message.error) return <article className="message message--assistant message--error"><CircleAlert /><div><strong>پاسخ دریافت نشد</strong><p>{message.error}</p></div></article>
  const response = message.response
  return <article className="message message--assistant">
    <div className="assistant-avatar"><Bot size={19} /></div>
    <div className="message__body">
      <div className="message__meta"><strong>بَیان</strong>{response && <span className={'confidence confidence--' + response.confidence}><i />{confidenceNames[response.confidence]} · {Math.round(response.confidence_score * 100)}٪</span>}</div>
      <div className="answer-text" dir="auto">{message.content}</div>
      {response && response.sources.length > 0 && <div className="citations">
        {response.sources.map((citation) => <button key={citation.chunk_id + '-' + citation.index} onClick={() => onCitation(citation)}>
          <span>{citation.index}</span><div><strong>{citation.book}</strong><small>{[citation.author, citation.page ? 'ص ' + citation.page : ''].filter(Boolean).join(' · ')}</small></div><ChevronLeft size={16} />
        </button>)}
      </div>}
      {response && response.limitations.length > 0 && <details className="limitations"><summary>محدودیت‌های این پاسخ</summary>{response.limitations.map((item) => <p key={item}>{item}</p>)}</details>}
      {response && <div className="response-actions">
        <button onClick={() => navigator.clipboard.writeText(message.content)} aria-label="کپی پاسخ"><Copy size={16} /> کپی</button>
        {response.message_id && <><button onClick={() => onFeedback(response, 5)} aria-label="پاسخ مفید بود"><ThumbsUp size={16} /></button><button onClick={() => onFeedback(response, 1)} aria-label="پاسخ مفید نبود"><ThumbsDown size={16} /></button></>}
        <span>{response.cached ? 'از حافظهٔ امن' : response.retrieval.model || 'پاسخ مبتنی بر منابع'} · {response.retrieval.latency_ms}ms</span>
      </div>}
    </div>
  </article>
}

function SourcesView() {
  const [sources, setSources] = useState<Source[]>([])
  const [results, setResults] = useState<SearchResult[]>([])
  const [query, setQuery] = useState('')
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')
  useEffect(() => {
    api.sources().then(setSources).catch((caught) => setError(messageFromError(caught))).finally(() => setBusy(false))
  }, [])
  async function search(event: FormEvent) {
    event.preventDefault()
    if (query.trim().length < 2) return
    setBusy(true); setError('')
    try { setResults(await api.search(query.trim())) } catch (caught) { setError(messageFromError(caught)) } finally { setBusy(false) }
  }
  return <main className="page" id="main-content">
    <header className="page-heading"><div><span className="eyebrow">کتابخانهٔ قابل ممیزی</span><h1>منابع و شواهد</h1><p>در متن‌های ایندکس‌شده جست‌وجو کنید و منشأ هر شاهد را ببینید.</p></div><div className="stat-pill"><LibraryBig /> <strong>{sources.length}</strong><span>منبع فعال</span></div></header>
    <form className="library-search" onSubmit={search}><Search /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="جست‌وجو در متن منابع…" minLength={2} maxLength={500} /><button>جست‌وجو</button></form>
    {error && <div className="inline-alert" role="alert"><CircleAlert />{error}</div>}
    {busy && <div className="empty-state"><div className="spinner" /><p>در حال دریافت کتابخانه…</p></div>}
    {!busy && results.length > 0 && <section><div className="section-title"><h2>نتایج جست‌وجو</h2><span>{results.length} شاهد</span></div><div className="result-list">{results.map((result) => <article key={result.chunk_id}><div className="result-list__top"><span>{result.category}</span><strong>{result.title}</strong></div><p dir="auto">{result.snippet}</p><small>{[result.author, result.volume ? 'جلد ' + result.volume : '', result.page_number ? 'صفحه ' + result.page_number : ''].filter(Boolean).join(' · ')}</small></article>)}</div></section>}
    {!busy && results.length === 0 && <section><div className="section-title"><h2>فهرست منابع</h2><span>مرتب‌شده بر اساس اعتبار</span></div><div className="source-grid">{sources.map((source) => <article className="source-card" key={source.id}><div className="source-card__icon"><BookOpen /></div><div><h3>{source.title}</h3><p>{source.author || 'نویسنده ثبت نشده'}</p><div className="tag-row"><span>{source.category}</span><span>{languageNames[source.language]}</span><span className={'review review--' + source.review_status}>{source.review_status === 'verified' ? 'تأییدشده' : source.review_status === 'reviewed' ? 'بازبینی‌شده' : 'در انتظار بررسی'}</span></div></div><div className="authority"><strong>{source.authority_rank}</strong><small>اعتبار</small></div></article>)}</div></section>}
  </main>
}

function AccountView({ currentUser, onUserChange, onSignedOut }: {
  currentUser: User
  onUserChange: (user: User) => void
  onSignedOut: (message: string) => void
}) {
  const [keys, setKeys] = useState<ApiKeyInfo[]>([])
  const [sessions, setSessions] = useState<AuthSession[]>([])
  const [language, setLanguage] = useState<Language>(currentUser.preferred_language)
  const [createdKey, setCreatedKey] = useState<ApiKeyCreated | null>(null)
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  useEffect(() => {
    Promise.all([api.apiKeys(), api.sessions()]).then(([nextKeys, nextSessions]) => {
      setKeys(nextKeys); setSessions(nextSessions)
    }).catch((caught) => setError(messageFromError(caught))).finally(() => setBusy(false))
  }, [])

  async function saveLanguage() {
    setError(''); setNotice('')
    try {
      const updated = await api.updatePreferences(language)
      onUserChange(updated); setNotice('زبان پیش‌فرض پاسخ ذخیره شد.')
    } catch (caught) { setError(messageFromError(caught)) }
  }
  async function createKey(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(''); setNotice(''); setCreatedKey(null)
    const form = event.currentTarget
    const name = String(new FormData(form).get('name') || '').trim()
    if (!name) return
    try {
      const created = await api.createApiKey(name)
      setCreatedKey(created); setKeys((items) => [created, ...items]); form.reset()
    } catch (caught) { setError(messageFromError(caught)) }
  }
  async function revokeKey(key: ApiKeyInfo) {
    if (!window.confirm('کلید «' + key.name + '» لغو شود؟ برنامه‌های متصل فوراً دسترسی خود را از دست می‌دهند.')) return
    setError(''); setNotice('')
    try {
      await api.revokeApiKey(key.id)
      setKeys((items) => items.map((item) => item.id === key.id ? { ...item, is_active: false } : item))
      if (createdKey?.id === key.id) setCreatedKey(null)
      setNotice('کلید API لغو شد.')
    } catch (caught) { setError(messageFromError(caught)) }
  }
  async function revokeSession(session: AuthSession) {
    if (!window.confirm(session.current ? 'نشست فعلی پایان یابد؟ از حساب خارج می‌شوید.' : 'این نشست فعال پایان یابد؟')) return
    setError(''); setNotice('')
    try {
      await api.revokeSession(session.id)
      if (session.current) onSignedOut('نشست فعلی پایان یافت.')
      else { setSessions((items) => items.filter((item) => item.id !== session.id)); setNotice('نشست انتخاب‌شده پایان یافت.') }
    } catch (caught) { setError(messageFromError(caught)) }
  }
  async function logoutEverywhere() {
    if (!window.confirm('از همهٔ دستگاه‌ها خارج شوید؟ همهٔ refresh tokenها لغو می‌شوند.')) return
    try { await api.logoutAll(); onSignedOut('همهٔ نشست‌ها پایان یافتند.') } catch (caught) { setError(messageFromError(caught)) }
  }

  return <main className="page" id="main-content">
    <header className="page-heading"><div><span className="eyebrow">حریم خصوصی و دسترسی</span><h1>حساب و امنیت</h1><p>تنظیمات پاسخ، کلیدهای integration و دستگاه‌های واردشده را کنترل کنید.</p></div></header>
    {error && <div className="inline-alert" role="alert"><CircleAlert />{error}</div>}
    {notice && <div className="success-alert account-notice"><CheckCircle2 />{notice}</div>}
    {busy ? <div className="empty-state"><div className="spinner" /></div> : <div className="account-grid">
      <section className="admin-panel account-profile"><div className="account-profile__head"><div>{currentUser.username.slice(0, 1).toUpperCase()}</div><span><strong>{currentUser.username}</strong><small>{currentUser.email}</small></span><span className="role-badge">{currentUser.role === 'admin' ? 'مدیر' : 'کاربر'}</span></div>
        <div className="section-title"><h2>زبان پیش‌فرض</h2></div><div className="preference-row"><select value={language} onChange={(event) => setLanguage(event.target.value as Language)}>{Object.entries(languageNames).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select><button className="primary-button" disabled={language === currentUser.preferred_language} onClick={saveLanguage}>ذخیره</button></div>
        <small className="account-meta">عضویت: {formatDate(currentUser.created_at)}</small>
      </section>
      <section className="admin-panel"><div className="section-title"><h2><KeyRound /> کلیدهای API</h2><span>مقدار کامل فقط یک‌بار نمایش داده می‌شود</span></div>
        <form className="inline-form" onSubmit={createKey}><input name="name" minLength={1} maxLength={120} required placeholder="نام کلید؛ مثلاً سرویس گزارش‌گیری" /><button className="primary-button">ساخت کلید</button></form>
        {createdKey && <div className="one-time-key"><div><ShieldCheck /><strong>اکنون کپی کنید؛ دوباره قابل مشاهده نیست.</strong></div><code dir="ltr">{createdKey.api_key}</code><button className="text-button" onClick={() => navigator.clipboard.writeText(createdKey.api_key)}><Copy /> کپی</button></div>}
        <div className="key-list">{keys.map((key) => <article key={key.id}><div><strong>{key.name}</strong><code dir="ltr">{key.key_prefix}…</code><small>آخرین استفاده: {formatDate(key.last_used_at)}</small></div><span className={key.is_active ? 'online' : 'status-badge'}>{key.is_active && <i />}{key.is_active ? 'فعال' : 'لغوشده'}</span>{key.is_active && <button className="text-button text-button--danger" onClick={() => revokeKey(key)}>لغو</button>}</article>)}{keys.length === 0 && <div className="table-empty">کلید API ندارید.</div>}</div>
      </section>
      <section className="admin-panel account-wide"><div className="section-title"><h2><ShieldCheck /> نشست‌های فعال</h2><button className="text-button text-button--danger" onClick={logoutEverywhere}>خروج از همهٔ دستگاه‌ها</button></div>
        <div className="session-list">{sessions.map((session) => <article key={session.id}><div><strong>{session.current ? 'این دستگاه' : 'دستگاه واردشده'}</strong><p dir="ltr">{session.user_agent || 'مرورگر ناشناس'}</p><small>شروع {formatDate(session.created_at)} · انقضا {formatDate(session.expires_at)}</small></div><button className="text-button text-button--danger" onClick={() => revokeSession(session)}>{session.current ? 'خروج' : 'پایان نشست'}</button></article>)}</div>
      </section>
    </div>}
  </main>
}

function AdminView({ currentUser }: { currentUser: User }) {
  const [metrics, setMetrics] = useState<Metrics | null>(null)
  const [users, setUsers] = useState<User[]>([])
  const [adminSources, setAdminSources] = useState<Source[]>([])
  const [error, setError] = useState('')
  const [created, setCreated] = useState('')
  const [busy, setBusy] = useState(true)
  const [updatingSource, setUpdatingSource] = useState<number | null>(null)
  useEffect(() => {
    Promise.all([api.metrics(), api.adminUsers(), api.adminSources()]).then(([nextMetrics, nextUsers, nextSources]) => {
      setMetrics(nextMetrics); setUsers(nextUsers); setAdminSources(nextSources)
    }).catch((caught) => setError(messageFromError(caught))).finally(() => setBusy(false))
  }, [])
  async function toggleRole(user: User) {
    try {
      const next = await api.setRole(user.id, user.role === 'admin' ? 'user' : 'admin')
      setUsers((items) => items.map((item) => item.id === next.id ? next : item))
    } catch (caught) { setError(messageFromError(caught)) }
  }
  async function createSource(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(''); setCreated('')
    const form = event.currentTarget
    const data = new FormData(form)
    try {
      const source = await api.createSource({
        title: String(data.get('title')),
        author: String(data.get('author') || '') || null,
        category: String(data.get('category')),
        language: String(data.get('language')),
        review_status: String(data.get('review_status')),
        authority_rank: Number(data.get('authority_rank')),
        initial_text: String(data.get('initial_text') || '') || null,
      })
      setCreated('منبع «' + source.title + '» ثبت شد. منابع pending تا زمان بازبینی وارد RAG نمی‌شوند.')
      form.reset()
      setAdminSources((items) => [source, ...items])
      setMetrics((value) => value ? { ...value, sources: value.sources + 1 } : value)
    } catch (caught) { setError(messageFromError(caught)) }
  }
  async function setSourceReview(source: Source, reviewStatus: ReviewStatus) {
    setError(''); setCreated(''); setUpdatingSource(source.id)
    try {
      const updated = await api.updateSource(source.id, { review_status: reviewStatus })
      setAdminSources((items) => items.map((item) => item.id === updated.id ? updated : item))
      setCreated('وضعیت منبع «' + updated.title + '» به «' + reviewStatusNames[updated.review_status] + '» تغییر کرد.')
    } catch (caught) {
      setError(messageFromError(caught))
    } finally {
      setUpdatingSource(null)
    }
  }
  async function archiveSource(source: Source) {
    if (!window.confirm('منبع «' + source.title + '» آرشیو شود؟ این منبع دیگر وارد بازیابی پاسخ نمی‌شود.')) return
    setError(''); setCreated(''); setUpdatingSource(source.id)
    try {
      await api.archiveSource(source.id)
      setAdminSources((items) => items.filter((item) => item.id !== source.id))
      setMetrics((value) => value ? { ...value, sources: Math.max(0, value.sources - 1) } : value)
      setCreated('منبع «' + source.title + '» با موفقیت آرشیو شد.')
    } catch (caught) {
      setError(messageFromError(caught))
    } finally {
      setUpdatingSource(null)
    }
  }
  if (currentUser.role !== 'admin') return <main className="page"><div className="empty-state"><ShieldCheck /><h1>دسترسی محدود</h1><p>این بخش فقط برای مدیر سامانه است.</p></div></main>
  return <main className="page" id="main-content"><header className="page-heading"><div><span className="eyebrow">کنترل و مشاهده‌پذیری</span><h1>مرکز مدیریت</h1><p>نمای کلی سلامت محتوا، کاربران و عملکرد سامانه.</p></div></header>
    {error && <div className="inline-alert"><CircleAlert />{error}</div>}
    {busy && <div className="empty-state"><div className="spinner" /></div>}
    {metrics && <div className="metrics-grid">{[
      ['کاربران', metrics.users, Users], ['منابع', metrics.sources, LibraryBig], ['قطعه‌ها', metrics.chunks, Database], ['درخواست‌ها', metrics.requests, Gauge],
    ].map(([label, value, Icon]) => { const MetricIcon = Icon as typeof Users; return <article key={String(label)}><MetricIcon /><div><strong>{Number(value).toLocaleString('fa-IR')}</strong><span>{String(label)}</span></div></article> })}</div>}
    {metrics && <section className="admin-panel"><div className="section-title"><h2>شاخص‌های عملکرد</h2></div><div className="performance-row"><div><span>زمان متوسط پاسخ</span><strong>{metrics.avg_latency_ms.toLocaleString('fa-IR')} ms</strong></div><div><span>پیام‌ها</span><strong>{metrics.messages.toLocaleString('fa-IR')}</strong></div><div><span>اندازه کش</span><strong>{String(metrics.cache.entries || 0)}</strong></div></div></section>}
    <section className="admin-panel"><div className="section-title"><h2>افزودن منبع کنترل‌شده</h2><span>ورود به RAG فقط پس از بازبینی</span></div><form className="admin-form" onSubmit={createSource}>
      <label>عنوان<input name="title" required maxLength={500} /></label><label>نویسنده<input name="author" maxLength={300} /></label>
      <label>دسته<select name="category" defaultValue="tafsir"><option value="quran">قرآن</option><option value="hadith">حدیث</option><option value="tafsir">تفسیر</option><option value="fiqh">فقه</option></select></label>
      <label>زبان<select name="language" defaultValue="ar">{Object.entries(languageNames).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      <label>وضعیت بازبینی<select name="review_status" defaultValue="pending">{Object.entries(reviewStatusNames).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      <label>اعتبار (۰ تا ۱۰۰)<input name="authority_rank" type="number" min={0} max={100} defaultValue={50} required /></label>
      <label className="admin-form__wide">متن اولیه<textarea name="initial_text" maxLength={20000} rows={5} placeholder="متن دارای مجوز و metadata دقیق؛ برای کتاب کامل از ingestion استفاده کنید…" /></label>
      <div className="admin-form__actions"><small>گزینهٔ «تأییدشده» فقط پس از کنترل انسانی متن، مجوز و locator استفاده شود.</small><button className="primary-button">ثبت منبع</button></div>
      {created && <div className="success-alert"><CheckCircle2 />{created}</div>}
    </form></section>
    <section className="admin-panel"><div className="section-title"><h2>چرخهٔ بازبینی منابع</h2><span>نمایش {adminSources.length} از {metrics?.sources ?? adminSources.length} منبع فعال</span></div>
      <p className="panel-note">«بازبینی‌شده» یعنی metadata و متن کنترل شده‌اند؛ «تأییدشده» فقط پس از تطبیق locator با نسخهٔ مرجع انتخاب شود.</p>
      <div className="table-wrap"><table><thead><tr><th>منبع</th><th>دسته</th><th>اعتبار</th><th>وضعیت</th><th>عملیات</th></tr></thead><tbody>{adminSources.map((source) => <tr key={source.id}>
        <td><strong>{source.title}</strong><small>{source.author || 'بدون نام نویسنده'}</small></td><td>{source.category}</td><td>{source.authority_rank}</td>
        <td><span className={'status-badge status-badge--' + source.review_status}>{reviewStatusNames[source.review_status]}</span></td>
        <td><div className="source-actions">
          {source.review_status !== 'reviewed' && <button className="text-button" disabled={updatingSource === source.id} onClick={() => setSourceReview(source, 'reviewed')}>ثبت بازبینی</button>}
          {source.review_status !== 'verified' && <button className="text-button" disabled={updatingSource === source.id} onClick={() => setSourceReview(source, 'verified')}>تأیید نهایی</button>}
          {source.review_status !== 'pending' && <button className="text-button" disabled={updatingSource === source.id} onClick={() => setSourceReview(source, 'pending')}>تعلیق بررسی</button>}
          <button className="text-button text-button--danger" disabled={updatingSource === source.id} onClick={() => archiveSource(source)}>آرشیو</button>
        </div></td>
      </tr>)}</tbody></table></div>
      {!busy && adminSources.length === 0 && <div className="table-empty">هنوز منبع فعالی ثبت نشده است.</div>}
    </section>
    <section className="admin-panel"><div className="section-title"><h2>کاربران</h2><span>{users.length} حساب</span></div><div className="table-wrap"><table><thead><tr><th>کاربر</th><th>نقش</th><th>زبان</th><th>وضعیت</th><th>عملیات</th></tr></thead><tbody>{users.map((user) => <tr key={user.id}><td><strong>{user.username}</strong><small>{user.email}</small></td><td><span className="role-badge">{user.role === 'admin' ? 'مدیر' : 'کاربر'}</span></td><td>{languageNames[user.preferred_language]}</td><td>{user.is_active ? <span className="online"><i />فعال</span> : 'غیرفعال'}</td><td><button className="text-button" disabled={user.id === currentUser.id} onClick={() => toggleRole(user)}>{user.role === 'admin' ? 'تبدیل به کاربر' : 'ارتقا به مدیر'}</button></td></tr>)}</tbody></table></div></section>
  </main>
}

export default function App() {
  const [view, setView] = useState<View>('chat')
  const [mobileNav, setMobileNav] = useState(false)
  const [theme, setTheme] = useState(() => localStorage.getItem('bayan-theme') || 'light')
  const [user, setUser] = useState<User | null>(null)
  const [booting, setBooting] = useState(true)
  const [authMode, setAuthMode] = useState<AuthMode | null>(null)
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [activeConversation, setActiveConversation] = useState<number | undefined>()
  const [messages, setMessages] = useState<UiMessage[]>([])
  const [question, setQuestion] = useState('')
  const [language, setLanguage] = useState<Language>('fa')
  const [answerMode, setAnswerMode] = useState<AnswerMode>('balanced')
  const [sending, setSending] = useState(false)
  const [citation, setCitation] = useState<Citation | null>(null)
  const [toast, setToast] = useState('')
  const endRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem('bayan-theme', theme)
  }, [theme])
  useEffect(() => {
    api.bootstrap().then((nextUser) => {
      setUser(nextUser)
      if (nextUser) setLanguage(nextUser.preferred_language)
    }).catch(() => setToast('ارتباط اولیه با سرور برقرار نشد.')).finally(() => setBooting(false))
  }, [])
  useEffect(() => { if (user) void refreshConversations() }, [user])
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages])

  async function refreshConversations() {
    try { setConversations(await api.conversations()) } catch { setConversations([]) }
  }
  async function authenticate(nextUser: User) {
    setUser(nextUser); setLanguage(nextUser.preferred_language); setToast('ورود با موفقیت انجام شد.')
    await refreshConversations()
  }
  function finishSignOut(message: string) {
    setUser(null); setConversations([]); setActiveConversation(undefined); newChat(); setToast(message)
  }
  async function logout() {
    try { await api.logout() } finally { finishSignOut('از حساب خارج شدید.') }
  }
  function newChat() { setMessages([]); setActiveConversation(undefined); setView('chat'); setMobileNav(false); setQuestion('') }
  async function openConversation(id: number) {
    try {
      const detail = await api.conversation(id)
      setActiveConversation(id); setLanguage(detail.language); setView('chat'); setMobileNav(false)
      setMessages(detail.messages.filter((item) => item.sender !== 'system').map((item) => ({
        key: 'stored-' + item.id,
        role: item.sender === 'user' ? 'user' : 'assistant',
        content: item.content,
        response: item.sender === 'assistant' ? {
          answer: item.content, confidence: item.confidence || 'none', confidence_score: item.confidence_score || 0,
          sources: item.metadata?.sources || [], limitations: item.metadata?.limitations || [], conversation_id: id,
          message_id: item.id, language: item.language, cached: Boolean(item.metadata?.cached),
          retrieval: { strategy: 'stored', candidates: 0, evidence_count: item.metadata?.sources?.length || 0, latency_ms: 0 },
        } : undefined,
      })))
    } catch (caught) { setToast(messageFromError(caught)) }
  }
  async function send(text = question) {
    const clean = text.trim()
    if (clean.length < 2 || sending) return
    const userMessage: UiMessage = { key: crypto.randomUUID(), role: 'user', content: clean }
    const pendingKey = crypto.randomUUID()
    setMessages((items) => [...items, userMessage, { key: pendingKey, role: 'assistant', content: '', pending: true }])
    setQuestion(''); setSending(true)
    try {
      const response = await api.chat(clean, language, answerMode, user ? activeConversation : undefined)
      setMessages((items) => items.map((item) => item.key === pendingKey ? { key: pendingKey, role: 'assistant', content: response.answer, response } : item))
      if (response.conversation_id) { setActiveConversation(response.conversation_id); await refreshConversations() }
    } catch (caught) {
      setMessages((items) => items.map((item) => item.key === pendingKey ? { key: pendingKey, role: 'assistant', content: '', error: messageFromError(caught) } : item))
    } finally { setSending(false) }
  }
  async function removeConversation(id: number) {
    if (!window.confirm('این گفت‌وگو برای همیشه حذف شود؟')) return
    try { await api.deleteConversation(id); if (activeConversation === id) newChat(); await refreshConversations() } catch (caught) { setToast(messageFromError(caught)) }
  }
  async function sendFeedback(response: ChatResponse, rating: number) {
    if (!response.message_id) return
    try { await api.feedback(response.message_id, rating); setToast('بازخورد شما ثبت شد.') } catch (caught) { setToast(messageFromError(caught)) }
  }

  const currentTitle = useMemo(() => conversations.find((item) => item.id === activeConversation)?.title || 'گفت‌وگوی تازه', [conversations, activeConversation])
  const navigate = (next: View) => { setView(next); setMobileNav(false) }

  if (booting) return <div className="app-loader"><Brand /><div className="spinner" /><p>در حال آماده‌سازی محیط امن…</p></div>
  return <div className="app-shell">
    <a className="skip-link" href="#main-content">رفتن به محتوای اصلی</a>
    <aside className={'sidebar ' + (mobileNav ? 'sidebar--open' : '')}>
      <div className="sidebar__head"><Brand /><button className="icon-button mobile-only" onClick={() => setMobileNav(false)} aria-label="بستن فهرست"><PanelRightClose /></button></div>
      <button className="new-chat" onClick={newChat}><MessageCirclePlus /> گفت‌وگوی تازه</button>
      <nav className="main-nav" aria-label="بخش‌های اصلی">
        <button className={view === 'chat' ? 'active' : ''} onClick={() => navigate('chat')}><Bot /> پژوهش‌یار</button>
        <button className={view === 'sources' ? 'active' : ''} onClick={() => navigate('sources')}><LibraryBig /> منابع</button>
        {user && <button className={view === 'account' ? 'active' : ''} onClick={() => navigate('account')}><UserRound /> حساب و امنیت</button>}
        {user?.role === 'admin' && <button className={view === 'admin' ? 'active' : ''} onClick={() => navigate('admin')}><Gauge /> مدیریت</button>}
      </nav>
      <div className="history-head"><span>گفت‌وگوهای شما</span>{!user && <small>پس از ورود</small>}</div>
      <div className="history-list">
        {user && conversations.length === 0 && <p>هنوز گفت‌وگویی ذخیره نشده است.</p>}
        {conversations.map((item) => <div className={activeConversation === item.id ? 'active' : ''} key={item.id}><button onClick={() => openConversation(item.id)}><span>{item.title || 'بدون عنوان'}</span><small>{languageNames[item.language]}</small></button><button className="history-delete" onClick={() => removeConversation(item.id)} aria-label="حذف گفت‌وگو"><Trash2 /></button></div>)}
      </div>
      <div className="sidebar__footer">
        {user ? <div className="user-chip"><div>{user.username.slice(0, 1).toUpperCase()}</div><span><strong>{user.username}</strong><small>{user.role === 'admin' ? 'مدیر سامانه' : 'حساب شخصی'}</small></span><button className="icon-button" onClick={logout} aria-label="خروج"><LogOut /></button></div>
          : <button className="signin-button" onClick={() => setAuthMode('login')}><LogIn /> ورود برای ذخیره گفت‌وگوها</button>}
        <div className="privacy-note"><ShieldCheck /> پاسخ‌ها فقط از منابع ایندکس‌شده ساخته می‌شوند.</div>
      </div>
    </aside>
    {mobileNav && <button className="nav-scrim" onClick={() => setMobileNav(false)} aria-label="بستن منو" />}
    <section className="workspace">
      <header className="topbar">
        <button className="icon-button mobile-only" onClick={() => setMobileNav(true)} aria-label="باز کردن فهرست"><Menu /></button>
        <div className="topbar__title"><strong>{view === 'chat' ? currentTitle : view === 'sources' ? 'منابع' : view === 'account' ? 'حساب و امنیت' : 'مدیریت'}</strong>{view === 'chat' && <span><i /> سامانه آماده است</span>}</div>
        <div className="topbar__actions">
          <button className="icon-button" onClick={() => setTheme(theme === 'light' ? 'dark' : 'light')} aria-label="تغییر پوسته">{theme === 'light' ? <Moon /> : <Sun />}</button>
          {!user && <button className="top-login" onClick={() => setAuthMode('login')}><UserRound /> ورود</button>}
        </div>
      </header>
      {view === 'sources' ? <SourcesView /> : view === 'admin' && user ? <AdminView currentUser={user} /> : view === 'account' && user ? <AccountView currentUser={user} onUserChange={(nextUser) => { setUser(nextUser); setLanguage(nextUser.preferred_language) }} onSignedOut={finishSignOut} /> : <main className="chat-page" id="main-content">
        <div className="messages" aria-live="polite">
          {messages.length === 0 ? <section className="welcome">
            <div className="welcome__icon"><Sparkles /></div><span className="eyebrow">RAG چندزبانه و منبع‌محور</span><h1>با منبع بپرسید،<br /><em>با اطمینان بررسی کنید.</em></h1>
            <p>بَیان پاسخ را از کتابخانهٔ تأییدشده پیدا می‌کند، شواهد را رتبه‌بندی می‌کند و هر ادعا را با ارجاع قابل بررسی ارائه می‌دهد.</p>
            <div className="trust-row"><span><ShieldCheck /> ارجاع قابل ممیزی</span><span><Globe2 /> چهار زبان</span><span><FileSearch /> جست‌وجوی ترکیبی</span></div>
            <div className="suggestions">{suggestions.map((item) => <button key={item} onClick={() => send(item)}><span>{item}</span><ChevronLeft /></button>)}</div>
          </section> : messages.map((message) => message.role === 'user'
            ? <article className="message message--user" key={message.key}><div className="message__body"><div className="message__meta"><strong>شما</strong></div><div className="answer-text" dir="auto">{message.content}</div></div></article>
            : <ResponseCard key={message.key} message={message} onCitation={setCitation} onFeedback={sendFeedback} />)}
          <div ref={endRef} />
        </div>
        <div className="composer-wrap">
          {!user && <button className="guest-banner" onClick={() => setAuthMode('register')}><ShieldCheck /> حالت مهمان: این گفت‌وگو ذخیره نمی‌شود. برای تاریخچه، حساب بسازید.<ChevronLeft /></button>}
          <form className="composer" onSubmit={(event) => { event.preventDefault(); void send() }}>
            <textarea value={question} onChange={(event) => setQuestion(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); void send() } }} placeholder="پرسش خود را بنویسید…" maxLength={4000} rows={1} aria-label="پرسش" />
            <button className="send-button" disabled={sending || question.trim().length < 2} aria-label="ارسال پرسش"><Send /></button>
            <div className="composer__tools">
              <label><Globe2 /><select value={language} onChange={(event) => setLanguage(event.target.value as Language)} aria-label="زبان پاسخ">{Object.entries(languageNames).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
              <span />
              <label><Sparkles /><select value={answerMode} onChange={(event) => setAnswerMode(event.target.value as AnswerMode)} aria-label="جزئیات پاسخ"><option value="concise">کوتاه</option><option value="balanced">متعادل</option><option value="detailed">تفصیلی</option></select></label>
              <small>{question.length.toLocaleString('fa-IR')} / ۴۰۰۰</small>
            </div>
          </form>
          <p className="disclaimer">بَیان ممکن است محدودیت منبع داشته باشد؛ برای تصمیم‌های مهم به متخصص واجد صلاحیت مراجعه کنید.</p>
        </div>
      </main>}
    </section>
    <CitationDrawer citation={citation} onClose={() => setCitation(null)} />
    {authMode && <AuthDialog mode={authMode} onClose={() => setAuthMode(null)} onAuthenticated={authenticate} />}
    {toast && <button className="toast" onClick={() => setToast('')}><CheckCircle2 />{toast}<X /></button>}
  </div>
}
