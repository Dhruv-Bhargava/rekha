import React, {useCallback, useEffect, useRef, useState} from 'react'
import {createRoot} from 'react-dom/client'
import {Activity, ArrowDownRight, ArrowRight, AudioLines, BarChart3, CheckCircle2, ChevronRight, Fingerprint, FlaskConical, FolderClock, LayoutGrid, Link2, QrCode, ScanLine, ShieldCheck, Smartphone, Users, X} from 'lucide-react'
import type {IScannerControls} from '@zxing/browser'
import QRCode from 'qrcode'
import {api, type Case, type Profile, type Role, type Snapshot, money, words} from './api'
import './style.css'

type Page = 'home' | 'lens' | 'sense' | 'dna' | 'cases' | 'guardian' | 'jury' | 'evaluation'
type Credentials = Partial<Record<Role, string>>
type Span = {type: string; start: number; end: number; text: string}
const navigation = [
  ['home', 'Overview', LayoutGrid], ['lens', 'REKHA Lens', ScanLine],
  ['sense', 'REKHA Sense', AudioLines], ['dna', 'Behaviour DNA', Fingerprint],
  ['cases', 'Case timeline', FolderClock], ['guardian', 'Guardian', Users],
  ['jury', 'Jury console', FlaskConical], ['evaluation', 'Evaluation', BarChart3],
] as const
const actions: Record<string, string> = {
  SIMULATED_BANK_REVIEW: 'Pause this payment and wait for simulated bank review.',
  VERIFY_AND_REQUEST_REVIEW: 'Pause and verify the request using a contact you trust.',
  INDEPENDENT_VERIFICATION: 'Verify the request independently before proceeding.',
  SIMULATED_PROCESSING: 'Review the payment details before continuing the simulation.',
  COMMUNICATION_ADVISORY: 'Review the message and contact the organisation independently.',
}
const scenarioNames: Record<string, string> = {
  coercion: 'Digital arrest', planned: 'Planned legitimate payment', unplanned: 'Unplanned legitimate payment',
}

function App() {
  const invitation = new URLSearchParams(location.hash.slice(1)).get('invite')
  const requestedAnalyst = new URLSearchParams(location.hash.slice(1)).get('analyst')
  const [credentials, setCredentials] = useState<Credentials>(() => {
    try {
      return requestedAnalyst ? {analyst: requestedAnalyst} : JSON.parse(sessionStorage.getItem('rekha') || '{}')
    } catch { return {} }
  })
  const [role, setRole] = useState<Role>(requestedAnalyst ? 'analyst' : credentials.customer ? 'customer' :
    credentials.guardian ? 'guardian' : credentials.analyst ? 'analyst' : 'customer')
  const [page, setPage] = useState<Page>(requestedAnalyst ? 'cases' : 'home')
  const [snapshot, setSnapshot] = useState<Snapshot>()
  const [profile, setProfile] = useState<Profile>()
  const [selected, setSelected] = useState('')
  const [online, setOnline] = useState(false)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [inviteConsent, setInviteConsent] = useState(false)
  const token = credentials[role] || ''
  const tokenRef = useRef(token)
  tokenRef.current = token
  const active = snapshot?.cases.find(item => item.case_id === selected)
  const refresh = useCallback(async (credential: string) => {
    const next = await api<Snapshot>('/snapshot', credential)
    if (credential !== tokenRef.current) return next
    setSnapshot(previous => !previous || next.sequence >= previous.sequence ? next : previous)
    if (next.role !== 'guardian') {
      const current = await api<Profile>('/profiles/me', credential)
      if (credential === tokenRef.current) setProfile(current)
    } else {
      for (const item of next.cases.filter(item => item.guardian_status === 'pending')) {
        const confirmed = await api<Case>('/cases/' + item.case_id + '/acknowledge', credential, {status: 'delivered'})
        if (credential === tokenRef.current) setSnapshot(previous => previous &&
          {...previous, cases: previous.cases.map(value => value.case_id === item.case_id &&
            value.guardian_status === 'pending' ? confirmed : value)})
      }
    }
    return next
  }, [])
  useEffect(() => {
    sessionStorage.setItem('rekha', JSON.stringify(credentials))
  }, [credentials])
  useEffect(() => {
    if (requestedAnalyst) history.replaceState(null, '', location.pathname)
  }, [requestedAnalyst])
  useEffect(() => {
    if (!token) return
    let stopped = false
    let socket: WebSocket | undefined
    let timer: number | undefined
    let sequence = 0
    async function connect() {
      try {
        const next = await refresh(token)
        if (stopped) return
        sequence = next.sequence
        socket = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/api/v1/ws')
        socket.onopen = () => {
          setOnline(true)
          socket?.send(JSON.stringify({token, sequence}))
        }
        socket.onmessage = message => {
          const event = JSON.parse(message.data)
          if (event.sequence <= sequence) return
          sequence = event.sequence
          void refresh(token).catch(error => setNotice(error.message))
        }
        socket.onclose = () => {
          if (stopped) return
          setOnline(false)
          timer = window.setTimeout(connect, 1200)
        }
        socket.onerror = () => socket?.close()
      } catch (error) {
        if (stopped) return
        setOnline(false)
        setNotice((error as Error).message)
        timer = window.setTimeout(connect, 2500)
      }
    }
    void connect()
    return () => { stopped = true; window.clearTimeout(timer); socket?.close() }
  }, [token, refresh])
  async function run(work: () => Promise<void>) {
    setBusy(true); setNotice('')
    try { await work() } catch (error) { setNotice((error as Error).message) }
    finally { setBusy(false) }
  }
  function changeRole(next: Role, destination: Page) {
    setSnapshot(undefined); setOnline(false); setProfile(undefined); setNotice('')
    setRole(next); setPage(destination)
  }
  function open(item: Case) { setSelected(item.case_id); setPage('cases') }
  async function start(destination: Page) {
    await run(async () => {
      const result = await api<{customer_token: string; analyst_token: string}>('/sessions', '', {})
      setCredentials({customer: result.customer_token, analyst: result.analyst_token})
      changeRole('customer', destination)
    })
  }
  async function mutate<T>(path: string, body: unknown) {
    const result = await api<T>(path, token, body)
    await refresh(token)
    return result
  }
  const cases = [...(snapshot?.cases || [])].reverse()
  if (!token || (invitation && role !== 'guardian')) return <div className="landing">
    <header><Brand /><span className="pill"><span className="dot"/> Payment safety workspace</span></header>
    <main className="welcome">
      <div className="hero"><div className="eyebrow"><ShieldCheck size={17}/> FINANCIAL COERCION INTELLIGENCE</div>
        {invitation ? <><h1>Be someone’s<br/>second opinion.</h1><p>Accept this invitation to see limited risk alerts and share a recommendation with the customer.</p>
          <label className="check"><input type="checkbox" checked={inviteConsent} onChange={e => setInviteConsent(e.target.checked)} /> I consent to receive in-app Guardian alerts</label>
          <button className="primary" disabled={busy || !inviteConsent} onClick={() => run(async () => {
            const result = await api<{guardian_token: string}>('/guardians/accept', '', {token: invitation, consent: true})
            history.replaceState(null, '', location.pathname)
            setCredentials({guardian: result.guardian_token})
            changeRole('guardian', 'guardian')
          })}>Accept invitation <ArrowRight size={17}/></button></>
        : <><h1>Protect the decision<br/>behind the payment<span>.</span></h1><p>Understand suspicious payment requests before you act. REKHA brings QR checks, message analysis, and recent banking activity together in one place.</p>
          <div className="row"><button className="primary" disabled={busy} onClick={() => start('home')}>Start protection <ArrowRight size={17}/></button>
            <button className="secondary on-dark" disabled={busy} onClick={() => start('jury')}>Open jury demo</button></div></>}
      </div>
      {notice && <p className="error" role="alert">{notice}</p>}
      <div className="landing-cards"><div><ScanLine/><strong>Inspect a payment QR</strong><p>See the destination and requested amount before paying.</p></div><div><AudioLines/><strong>Check a message</strong><p>See which phrases suggest pressure or a misleading request.</p></div><div><Users/><strong>Ask a Guardian</strong><p>Share limited case details with someone you trust.</p></div></div>
    </main>
    <footer>REKHA · CRADUO <span>Banking events and payment actions are simulated.</span></footer>
  </div>
  const effectivePage = role === 'guardian' ? 'guardian' : page
  return <div className="shell">
    <aside className="sidebar"><Brand/>
      <nav aria-label="Workspace">{navigation.filter(([id]) => role === 'guardian' ? id === 'guardian' :
        role === 'analyst' ? ['home', 'cases', 'jury', 'evaluation'].includes(id) : true)
        .map(([id, label, Icon]) => <button key={id} onClick={() => setPage(id)} className={effectivePage === id ? 'active' : ''}><Icon size={19}/><span>{label}</span>{effectivePage === id && <ChevronRight size={15} className="nav-arrow"/>}</button>)}</nav>
      <div className="sidebar-bottom"><div className="avatar"><ShieldCheck size={18}/></div><div><strong>{words(role)} workspace</strong><small>Isolated demo session</small></div></div>
    </aside>
    <div className="workspace">
      <header className="topbar"><span className="breadcrumb">Workspace <ChevronRight size={13}/> {navigation.find(([id]) => id === effectivePage)?.[1]}</span>
        <div className="row"><span className={'pill '+(online ? 'connected' : '')}><span className="dot"/>{online ? 'Live connection' : 'Connecting'}</span>
        {credentials.customer && credentials.analyst && <button className="secondary compact" onClick={() => changeRole(role === 'analyst' ? 'customer' : 'analyst', role === 'analyst' ? 'home' : 'cases')}>{role === 'analyst' ? 'Customer view' : 'Analyst view'}</button>}</div></header>
      <main className="content">
        {notice && <div className="error row spread" role="alert">{notice}<button className="icon" aria-label="Dismiss error" onClick={() => setNotice('')}><X size={17}/></button></div>}
        {effectivePage === 'home' && <><div className="hero">
          <div className="eyebrow"><ShieldCheck size={16}/> PAYMENT SAFETY WORKSPACE</div>
          <h1>{role === 'analyst' ? 'Review the evidence.' : 'Pause. Verify. Pay.'}</h1>
          <p>{role === 'analyst' ? 'Review activity in this session and record simulated decisions.' : 'Check the story behind a payment before you send it.'}</p>
          <button className="primary" onClick={() => setPage(role === 'analyst' ? 'cases' : 'lens')}>{role === 'analyst' ? 'Open cases' : 'Scan a payment QR'} <ArrowRight size={18}/></button>
          <ShieldCheck className="hero-art" aria-hidden="true" strokeWidth={.55}/>
        </div>
        {role === 'customer' && <div className="tool-grid">
          {([['lens', 'REKHA Lens', 'Read a QR and inspect its payment details.', ScanLine], ['sense', 'REKHA Sense', 'Analyse a message for signs of pressure.', AudioLines], ['dna', 'Behaviour DNA', 'Build a profile from redacted transactions.', Fingerprint]] as const)
            .map(([id, title, description, Icon]) => <button className="panel tool" key={id} onClick={() => setPage(id)}><div className="tile-icon"><Icon size={23}/></div><strong>{title}</strong><p>{description}</p><ArrowDownRight className="tool-arrow" size={18}/></button>)}
        </div>}
        <div className="two-grid"><section className="panel"><div className="section-title"><h2>Recent cases</h2><button className="link" onClick={() => setPage('cases')}>View all <ArrowRight size={15}/></button></div>
          <CaseList cases={cases.slice(0, 4)} open={open}/></section>
          <section className="panel"><div className="tile-icon"><Users size={21}/></div><h2>Guardian</h2><p>{snapshot?.paired ? 'A Guardian is paired and can receive review alerts.' : 'Pair a trusted person to receive in-app alerts for high-risk cases.'}</p>
            <button className="secondary" onClick={() => setPage(role === 'analyst' ? 'jury' : 'guardian')}>{role === 'analyst' ? 'Open jury console' : snapshot?.paired ? 'Manage pairing' : 'Pair a Guardian'}</button></section></div>
        </>}
        {effectivePage === 'lens' && <Lens run={run} busy={busy} mutate={mutate} active={active} open={open}/>}
        {effectivePage === 'sense' && <Sense run={run} busy={busy} mutate={mutate} active={active} open={open}/>}
        {effectivePage === 'dna' && <DNA run={run} busy={busy} mutate={mutate} profile={profile}/>}
        {effectivePage === 'cases' && <><Heading icon={<FolderClock/>} title="Case timeline" description="Review evidence, risk progression, and the status of each simulation."/>
          <div className="case-grid"><section className="panel"><h2>Session cases</h2><CaseList cases={cases} open={open} selected={selected}/></section>
            {active ? <CaseDetails key={active.case_id} item={active} role={role} run={run} busy={busy} mutate={mutate} token={token}/> :
              <section className="panel empty">Select a case to see its assessment and timeline.</section>}</div></>}
        {effectivePage === 'guardian' && <Guardian key={role} role={role} paired={!!snapshot?.paired} cases={cases} run={run} busy={busy} mutate={mutate}/>}
        {effectivePage === 'jury' && <><Heading icon={<FlaskConical/>} title="Jury console" description="Advance synthetic banking events on a virtual clock and observe live case updates."/>
          <div className="tool-grid">{Object.entries(scenarioNames).map(([id, title]) => {
            const track = snapshot?.scenarios['demo-'+id]
            const item = cases.find(value => value.case_id === 'demo-'+id)
            const done = !!track && track.index >= track.total
            return <section className="panel" key={id}><span className="pill">Synthetic banking</span><h2>{title}</h2>
              <p>{id === 'coercion' ? 'FD liquidation, a new payee, and security changes before an attempted transfer.' : 'A high-value expense with '+(id === 'planned' ? 'a prior payment plan.' : 'no prior payment plan.')}</p>
              {track && <p className="subtle">Step {track.index} of {track.total} · {new Date(track.clock).toLocaleString()}</p>}
              {item && <p><Badge band={item.band}/> <strong>{item.score}/100</strong></p>}
              {item?.scoring_ms != null && <p className="subtle">Scoring time · {item.scoring_ms} ms</p>}
              <div className="row wrap"><button className="primary" disabled={busy || done} onClick={() => run(async () => {
                await mutate<Case>('/demo/scenarios/'+id+'/step', {})
              })}>{done ? 'Complete' : track ? 'Advance event' : 'Start scenario'}</button>
              {item && <button className="link" onClick={() => open(item)}>Inspect case <ArrowRight size={14}/></button>}</div>
              {done && role === 'analyst' && <button className="link" disabled={busy} onClick={() => run(async () => {
                await mutate('/demo/scenarios/'+id+'/advance-clock', {})
              })}>Advance 73 hours</button>}</section>
          })}</div>
          <div className="two-grid"><section className="panel"><h2>Demo devices</h2><p>Share the Guardian invitation from the customer workspace. Open an analyst view on the jury laptop.</p>
            <div className="row wrap">{role === 'customer' && <button className="secondary" onClick={() => setPage('guardian')}>Guardian pairing</button>}
            {credentials.analyst && <a className="secondary" href={'/#analyst='+credentials.analyst} target="_blank" rel="noreferrer">Open analyst tab</a>}</div></section>
          <section className="panel"><h2>Measured evaluation</h2><p>Review held-out synthetic scenario results and local scoring latency.</p><button className="secondary" onClick={() => setPage('evaluation')}>View results</button></section></div>
          {role === 'customer' && <button className="danger" disabled={busy} onClick={() => {
            if (window.confirm('Clear this session’s cases, profile, and Guardian pairing?')) void run(async () => {
              await mutate('/demo/reset', {}); setSelected('')
            })
          }}>Reset demo session</button>}</>}
        {effectivePage === 'evaluation' && <Evaluation token={token}/>}
      </main>
      <footer><span>REKHA · CRADUO</span><span>Banking events and payment actions are simulated.</span></footer>
    </div>
  </div>
}

type Operations = {
  run: (work: () => Promise<void>) => Promise<void>
  busy: boolean
  mutate: <T>(path: string, body: unknown) => Promise<T>
}
type InputProps = Operations & {active?: Case; open: (item: Case) => void}

function Brand() { return <div className="brand"><div><ShieldCheck size={24}/></div><span>REKHA<small>FINANCIAL SAFETY</small></span></div> }
function Heading({icon, title, description}: {icon: React.ReactNode; title: string; description: string}) {
  return <div className="heading"><div className="tile-icon">{icon}</div><h1>{title}</h1><p>{description}</p></div>
}
function Badge({band}: {band: string}) { return <span className={'badge '+band.toLowerCase()}>{words(band.toLowerCase())}</span> }
function CaseList({cases, open, selected}: {cases: Case[]; open: (item: Case) => void; selected?: string}) {
  if (!cases.length) return <p className="empty"><Activity size={18}/> No cases in this session yet.</p>
  return <div className="case-list">{cases.map(item => <button key={item.case_id} onClick={() => open(item)} className={selected === item.case_id ? 'selected' : ''}>
    <div><strong>{scenarioNames[item.case_id.slice(5)] || 'Case '+item.case_id.slice(0, 8)}</strong><small>{words(item.provenance)} · {words(item.state.toLowerCase())}</small></div><Badge band={item.band}/></button>)}</div>
}
const safeQR = 'upi://pay?pa=demo.merchant%40test&pn=REKHA%20Test%20Merchant&am=250.00&cu=INR'
function Lens({run, busy, mutate, active, open}: InputProps) {
  const [payload, setPayload] = useState('')
  const [link, setLink] = useState(false)
  const [result, setResult] = useState<{kind: string; fields?: Record<string, string>; host?: string; amount_minor?: number; case?: Case; misleading_structure?: boolean}>()
  const [camera, setCamera] = useState(false)
  const [testImage, setTestImage] = useState('')
  const video = useRef<HTMLVideoElement>(null)
  const controls = useRef<IScannerControls | undefined>(undefined)
  const stopped = useRef(false)
  useEffect(() => () => { stopped.current = true; controls.current?.stop() }, [])
  function stop() { stopped.current = true; controls.current?.stop(); setCamera(false) }
  async function scanCamera() {
    if (!navigator.mediaDevices?.getUserMedia) throw new Error('Camera requires HTTPS or localhost. Upload a QR image or paste its payload.')
    stopped.current = false
    setCamera(true)
    try {
      const {BrowserQRCodeReader} = await import('@zxing/browser')
      controls.current = await new BrowserQRCodeReader().decodeFromVideoDevice(undefined, video.current!, result => {
        if (result && !stopped.current) { setPayload(result.getText()); stop() }
      })
      if (stopped.current) controls.current.stop()
    } catch {
      stop()
      throw new Error('Camera unavailable or permission denied. Upload a QR image or paste its payload.')
    }
  }
  return <><Heading icon={<ScanLine/>} title="REKHA Lens" description="Decode a QR locally and inspect the destination before you pay."/>
    <div className="two-grid"><section className="panel form">
      <div className="scan-target"><video ref={video} muted playsInline hidden={!camera}/>{!camera && <QrCode size={45}/>}</div>
      <div className="row wrap"><button className="secondary" disabled={busy && !camera} onClick={() => camera ? stop() : void run(scanCamera)}>{camera ? 'Stop camera' : 'Use camera'}</button>
        <label className="secondary file-label">Upload QR image<input type="file" accept="image/png,image/jpeg,image/webp,image/gif" onChange={e => {
          const file = e.target.files?.[0]; e.target.value = ''
          if (!file) return
          void run(async () => {
            if (!/^image\/(png|jpeg|webp|gif)$/.test(file.type) || file.size > 8_000_000) throw new Error('Choose a supported image under 8 MB.')
            const url = URL.createObjectURL(file)
            try {
              const {BrowserQRCodeReader} = await import('@zxing/browser')
              setPayload((await new BrowserQRCodeReader().decodeFromImageUrl(url)).getText())
            }
            catch { throw new Error('No readable QR found. Try a sharper image or paste the payload.') }
            finally { URL.revokeObjectURL(url) }
          })
        }}/></label></div>
      <label>Decoded or pasted payload<textarea value={payload} maxLength={4096} onChange={e => setPayload(e.target.value)} placeholder="upi://pay?pa=…"/></label>
      {active && <label className="check"><input type="checkbox" checked={link} onChange={e => setLink(e.target.checked)}/> Add to selected case {active.case_id.slice(0, 14)}</label>}
      <div className="row wrap"><button className="primary" disabled={busy || !payload.trim()} onClick={() => run(async () => {
        setResult(undefined)
        setResult(await mutate('/qr/analyse', {payload, ...(link && active ? {case_id: active.case_id} : {})}))
      })}>Analyse destination</button>
        <button className="link" onClick={() => run(async () => {
          setPayload(safeQR); setTestImage(await QRCode.toDataURL(safeQR, {width: 240}))
        })}>Show safe test QR</button></div>
      {testImage && <a href={testImage} download="rekha-safe-test-qr.png"><img className="invite-qr" src={testImage} alt="Downloadable synthetic payment QR"/></a>}
    </section><section className="panel"><h2>Decoded details</h2>
      {!result && <p className="empty">Decode a QR to see what it contains.</p>}
      {result?.kind === 'payment' && <><dl><dt>Destination</dt><dd>{result.fields?.pa}</dd><dt>Encoded name · unverified</dt><dd>{result.fields?.pn || 'Unspecified'}</dd><dt>Amount</dt><dd>{money(result.amount_minor)}</dd><dt>Destination reputation</dt><dd>Unknown</dd>
        {(['cu','tn','tr'] as const).filter(key => result.fields?.[key]).map(key => <React.Fragment key={key}><dt>{{cu:'Currency',tn:'Note',tr:'Reference'}[key]}</dt><dd>{result.fields?.[key]}</dd></React.Fragment>)}</dl>
        {result.case && <><p><Badge band={result.case.band}/></p><p>{actions[result.case.recommended_action || '']}</p><button className="secondary" onClick={() => open(result.case!)}>Review case</button></>}</>}
      {result?.kind === 'web' && <><p>Web destination <strong>{result.host}</strong></p><p>{result.misleading_structure ? 'This address contains embedded user information. ' : ''}Reputation unknown. Verify the actual host independently.</p></>}
      {result?.kind === 'non_payment' && <p>This QR does not contain a supported payment or web destination.</p>}
    </section></div></>
}

function Sense({run, busy, mutate, active, open}: InputProps) {
  const [text, setText] = useState('')
  const [link, setLink] = useState(false)
  const [result, setResult] = useState<{case: Case; evidence: Span[]; safe_actions: string[]}>()
  const codepoints = Array.from(text)
  const highlights = result?.evidence.flatMap(span => [span.start, span.end]) || []
  const boundaries = [...new Set([0, ...highlights, codepoints.length])].sort((a, b) => a-b)
  return <><Heading icon={<AudioLines/>} title="REKHA Sense" description="Find language that may indicate pressure in a message you received."/>
    <div className="two-grid"><section className="panel form"><label>Message<textarea rows={8} maxLength={8000} value={text} onChange={e => { setText(e.target.value); setResult(undefined) }} placeholder="Paste an SMS, email or chat message…"/></label>
      {active && <label className="check"><input type="checkbox" checked={link} onChange={e => setLink(e.target.checked)}/> Add to selected case {active.case_id.slice(0, 14)}</label>}
      <div className="row wrap"><button className="primary" disabled={busy || !text.trim()} onClick={() => run(async () => {
        setResult(await mutate('/communications/analyse', {text, ...(link && active ? {case_id: active.case_id} : {})}))
      })}>Analyse message</button><button className="link" onClick={() => {setResult(undefined); setText('This is the cyber cell. You will be arrested. Do not tell anyone. Transfer ₹480000 immediately.')}}>Use test message</button></div>
      <small>Submitted text is analysed by local rules. Sender identity is unverified.</small>
    </section><section className="panel"><h2>Message evidence</h2>
      {!result && <p className="empty">Submit a message to see highlighted phrases.</p>}
      {result && <>{result.evidence.length ? <><div className="evidence">{boundaries.slice(0, -1).map((start, index) => {
        const end = boundaries[index+1], part = codepoints.slice(start, end).join('')
        const span = result.evidence.find(value => value.start <= start && end <= value.end)
        return span ? <mark key={start} title={words(span.type)}>{part}</mark> : <React.Fragment key={start}>{part}</React.Fragment>
      })}</div><ul>{result.evidence.map(span => <li key={span.type+span.start}>{words(span.type)} · “{span.text}”</li>)}</ul></> : <p>No supported indicators matched. Use independent verification if concerned.</p>}
      <p className="subtle">Rule-based evidence · Uncertain assessment</p><ul>{result.safe_actions.map(action => <li key={action}>{action}</li>)}</ul>
      <button className="secondary" onClick={() => open(result.case)}>Review case</button></>}
    </section></div></>
}

function sampleCsv(high: boolean) {
  const lines = ['timestamp,amount,direction,recipient_id,channel']
  const today = Date.now()
  for (let index = 0; index < 64; index++) {
    const at = new Date(today - (index+1)*23*3600000).toISOString()
    lines.push([at, (high ? 12000 : 180) + index % 16 * (high ? 1000 : 35), 'debit', 'demo.merchant@test', 'upi'].join(','))
  }
  return lines.join('\n')
}

function DNA({run, busy, mutate, profile}: Operations & {profile?: Profile}) {
  const [csv, setCsv] = useState('')
  const [mapping, setMapping] = useState<Record<string,string>>({})
  const [synthetic, setSynthetic] = useState(false)
  const [consent, setConsent] = useState(false)
  const [preview, setPreview] = useState<Profile>()
  const [comparison, setComparison] = useState<Case>()
  function load(value: string, demo: boolean) { setCsv(value); setSynthetic(demo); setPreview(undefined); setMapping({}) }
  return <><Heading icon={<Fingerprint/>} title="Behaviour DNA" description="Build a profile from redacted, consented transaction history."/>
    <div className="two-grid"><section className="panel form"><h2>Transaction history</h2>
      <div className="row wrap"><label className="secondary file-label">Choose CSV<input type="file" accept=".csv,text/csv" onChange={e => {
        const file = e.target.files?.[0]
        if (file) void run(async () => {
          if (file.size > 1_000_000) throw new Error('CSV exceeds 1 MB.')
          load(await file.text(), false)
        })
      }}/></label><a className="link" href={'data:text/csv;charset=utf-8,'+encodeURIComponent(sampleCsv(false))} download="rekha-sample.csv">Download template</a></div>
      <div className="row wrap"><button className="secondary compact" onClick={() => load(sampleCsv(false), true)}>Sample · Everyday</button>
      <button className="secondary compact" onClick={() => load(sampleCsv(true), true)}>Sample · High spend</button></div>
      {csv && <><p>{synthetic ? 'Synthetic sample' : 'User-provided CSV'}</p><details><summary>Map CSV columns</summary>
        <div className="mapping">{['timestamp','amount','direction','recipient_id','channel','balance','category'].map(key =>
          <label key={key}>{words(key)}<input placeholder={key} value={mapping[key] || ''} onChange={e => {
            const next = {...mapping}
            if (e.target.value) next[key] = e.target.value; else delete next[key]
            setMapping(next); setPreview(undefined)
          }}/></label>)}</div></details></>}
      <label className="check"><input type="checkbox" checked={consent} onChange={e => setConsent(e.target.checked)}/> I consent to processing this redacted history</label>
      <div className="row wrap"><button className="secondary" disabled={!csv || !consent || busy} onClick={() => run(async () => {
        setPreview(await mutate('/profiles/import', {csv, mapping, consent, synthetic, preview: true}))
      })}>Preview</button><button className="primary" disabled={!preview || !consent || busy} onClick={() => run(async () => {
        await mutate('/profiles/import', {csv, mapping, consent, synthetic}); setPreview(undefined)
      })}>Import profile</button></div>
      {preview && <div className="preview"><strong>{preview.total_rows} valid rows</strong><ul>{preview.preview?.map((value, index) => <li key={index}>{new Date(value.occurred_at).toLocaleDateString()} · {money(value.amount_minor)} · Recipient tokenised</li>)}</ul></div>}
    </section><section className="panel"><h2>Current profile</h2>
      {!profile?.count ? <p className="empty">Import a CSV to see spending statistics.</p> : <><p className="subtle">{words(profile.provenance || 'imported')} · {profile.model_ready ? 'Isolation Forest ready' : 'Low-confidence robust statistics'}</p>
      <div className="metrics"><Metric label="Prior debits" value={profile.count}/><Metric label="Median" value={money(profile.median_minor)}/><Metric label="95th percentile" value={money(profile.p95_minor)}/><Metric label="Daily frequency" value={profile.daily_frequency ?? '—'}/></div>
      <h3>Transactions by UTC hour</h3><Bars values={profile.hours || []}/><button className="secondary" disabled={busy} onClick={() => run(async () => {
        const result = await mutate<{case: Case}>('/qr/analyse', {payload: safeQR.replace('250.00','7500.00')})
        setComparison(result.case)
      })}>Assess the same ₹7,500 payment</button>
      {comparison && <p>Median {money(comparison.behaviour?.median_minor)} · {comparison.behaviour?.unusual_amount ? 'Unusual amount' : 'Amount within profile range'} · {comparison.score}/100</p>}</>}
    </section></div></>
}

function Metric({label, value}: {label: string; value: string | number}) { return <div className="metric"><strong>{value}</strong><small>{label}</small></div> }
function Bars({values, labels}: {values: number[]; labels?: string[]}) {
  const max = Math.max(1, ...values)
  return <div className="chart" role="img" aria-label={values.map((v,i) => (labels?.[i] || String(i))+' '+v).join(', ')}>
    {values.map((v,i) => <div key={i} className="bar" title={(labels?.[i] || String(i))+': '+v} style={{height: (v / max * 100)+'%'}}/>)}</div>
}
function CaseDetails({item, role, run, busy, mutate, token}: Operations & {item: Case; role: Role; token: string}) {
  const [remove, setRemove] = useState<string[]>([])
  const [alternative, setAlternative] = useState<{original_score: number; hypothetical: Case}>()
  const [decision, setDecision] = useState('request_verification')
  const closed = ['CUSTOMER_CANCELLED','ANALYST_DECIDED','CLOSED'].includes(item.state)
  return <section className="panel case-detail">
    <div className="section-title"><div><span className="eyebrow">{words(item.provenance)} case</span><h2>{scenarioNames[item.case_id.slice(5)] || 'Case '+item.case_id.slice(0,8)}</h2></div><Badge band={item.band}/></div>
    <div className="metrics"><Metric label="Risk score" value={(item.score ?? '—')+'/100'}/><Metric label="Payment amount" value={money(item.amount_minor)}/><Metric label="Guardian" value={words(item.guardian_status)}/></div>
    <p className="subtle">{words(item.state.toLowerCase())}{item.recommendation ? ' · Guardian recommends '+item.recommendation : ''}{item.decision ? ' · '+words(item.decision) : ''}</p>
    {item.recommended_action && <p className="callout"><ShieldCheck size={20}/>{actions[item.recommended_action]}</p>}
    {item.reasons?.map(reason => <p key={reason}>{reason}</p>)}
    {item.behaviour?.count ? <p className="subtle">From {item.behaviour.count} prior debits · Typical amount {money(item.behaviour.median_minor)}
      {item.behaviour.unusual_amount && ' · Amount exceeds profile range'}
      {item.behaviour.unusual_frequency && ' · Recent payment frequency exceeds profile range'}
      {role === 'analyst' && item.behaviour.anomaly_score != null && ' · Model anomaly output '+item.behaviour.anomaly_score.toFixed(3)}</p> : null}
    {role === 'analyst' && <><div className="metrics"><Metric label="Payment layer" value={item.layer1 ?? 0}/><Metric label="Timeline layer" value={item.layer2 ?? 0}/><Metric label="Context boost" value={item.context_boost ?? 0}/></div>
      <p className="subtle">Missing inputs · {item.missing_signals?.map(words).join(', ') || 'None'}</p>
      <ul>{item.factors?.map(factor => <li key={factor.type}>{words(factor.type)} +{factor.points} · {factor.evidence_id.slice(0,8)}</li>)}</ul></>}
    {!!item.progression?.length && <><h3>Score progression</h3><Bars values={item.progression.map(row => row.score)} labels={item.progression.map(row => new Date(row.evaluated_at).toLocaleString())}/></>}
    <h3>Timeline</h3><ol className="timeline">{item.timeline?.map(event => <li key={event.event_id}>
      <div><strong>{words(event.event_type)}</strong><small>{new Date(event.occurred_at).toLocaleString()} · {words(event.provenance)}{event.amount_minor ? ' · '+money(event.amount_minor) : ''}</small></div>
      {role === 'analyst' && <label className="check"><input type="checkbox" checked={remove.includes(event.event_id)} onChange={e => {
        setAlternative(undefined); setRemove(previous => e.target.checked ? [...previous,event.event_id] : previous.filter(id => id !== event.event_id))
      }}/> Remove</label>}</li>)}</ol>
    {role === 'analyst' && <><div className="row wrap"><button className="secondary" disabled={busy || !remove.length} onClick={() => run(async () => {
      setAlternative(await api('/cases/'+item.case_id+'/counterfactual', token, {remove_event_ids: remove}))
    })}>Recompute counterfactual</button>{alternative && <strong>Model sensitivity · {alternative.original_score} → {alternative.hypothetical.score}</strong>}</div>
    {['REVIEW_PENDING','GUARDIAN_RESPONDED'].includes(item.state) && <div className="row wrap review">
      <select aria-label="Simulated bank decision" value={decision} onChange={e => setDecision(e.target.value)}>
        <option value="request_verification">Request verification</option><option value="simulated_clear">Simulated clear</option><option value="simulated_decline">Simulated decline</option></select>
      <button className="primary" disabled={busy} onClick={() => run(async () => {await mutate('/cases/'+item.case_id+'/decision',{decision})})}>Record decision</button></div>}</>}
    {role === 'customer' && !closed && <button className="danger" disabled={busy} onClick={() => run(async () => {
      await mutate('/cases/'+item.case_id+'/cancel',{})
    })}>Cancel simulated payment</button>}
    {role === 'customer' && ['ASSESSED','WARNING'].includes(item.state) && item.timeline?.some(event => ['payment_intent','large_first_transfer'].includes(event.event_type)) &&
      <button className="secondary review" disabled={busy} onClick={() => run(async () => {
        await mutate('/cases/'+item.case_id+'/confirm',{})
      })}>Confirm simulation</button>}
  </section>
}

function Guardian({role, paired, cases, run, busy, mutate}: Operations & {role: Role; paired: boolean; cases: Case[]}) {
  const [invite, setInvite] = useState<{url: string; image: string; expires: string}>()
  return <><Heading icon={<Users/>} title="Guardian" description="Share review alerts with a trusted person and receive their recommendation in real time."/>
    <div className="two-grid"><section className="panel"><div className="tile-icon"><Smartphone size={23}/></div><h2>{paired ? 'Guardian paired' : 'Pair two devices'}</h2>
      {role === 'customer' && !paired && <><p>Generate a single-use invitation. The Guardian must open it and accept within five minutes.</p>
        <button className="primary" disabled={busy} onClick={() => run(async () => {
          const response = await mutate<{token: string; expires_at: string}>('/guardians/invite', {})
          const url = location.origin+'/#invite='+response.token
          setInvite({url, image: await QRCode.toDataURL(url, {width: 240}), expires: response.expires_at})
        })}>Create invitation <Link2 size={16}/></button>
        {invite && <div className="form"><img className="invite-qr" src={invite.image} alt="Scan to accept Guardian invitation"/><a className="link" href={invite.url} target="_blank" rel="noreferrer">Open Guardian invitation</a><small>Expires {new Date(invite.expires).toLocaleTimeString()}</small></div>}</>}
      {paired && <><p>Guardians can recommend an action. Simulated bank decisions belong to the analyst.</p><button className="danger" disabled={busy} onClick={() => run(async () => {
        await mutate('/guardians/revoke', {}); setInvite(undefined)
        if (role === 'guardian') { sessionStorage.removeItem('rekha'); location.reload() }
      })}>Revoke pairing</button></>}
    </section><section className="panel"><h2>{role === 'guardian' ? 'Incoming alerts' : 'Alert status'}</h2>
      {!cases.some(item => item.guardian_status !== 'not_needed') && <p className="empty">No review alerts in this session yet.</p>}
      {cases.filter(item => item.guardian_status !== 'not_needed').map(item => <div key={item.case_id} className="alert-card">
        <div className="section-title"><strong>{item.case_id.slice(0,18)}</strong><Badge band={item.band}/></div>
        <p>{money(item.amount_minor)} · {words(item.guardian_status)} · {words(item.provenance)}</p>
        {item.reason && <p>{item.reason}</p>}
        {item.recommendation && <p><CheckCircle2 size={17}/> Recommendation recorded · {words(item.recommendation)}</p>}
        {role === 'guardian' && ['pending','delivered'].includes(item.guardian_status) && <button className="link" disabled={busy} onClick={() => run(async () => {
          await mutate('/cases/'+item.case_id+'/acknowledge',{status:'read'})
        })}>Mark as read</button>}
        {role === 'guardian' && item.state === 'REVIEW_PENDING' && <div className="row wrap">
          {['verify','deny','proceed'].map(recommendation => <button key={recommendation} className="secondary compact" disabled={busy} onClick={() => run(async () => {
            await mutate('/cases/'+item.case_id+'/recommendations',{recommendation})
          })}>{words(recommendation)}</button>)}</div>}
      </div>)}
    </section></div></>
}

interface EvaluationData {
  seed: number; manifest: Record<string, number>; limitations: string[];
  matched_v0_baseline?: {threshold: number; precision: number; recall: number; f1: number}
  variants: Record<string, {precision: number; recall: number; f1: number; false_positive_rate: number;
    pr_auc: number; p50_ms: number; p95_ms: number; matrix: number[]; lead_hours: number[];
    detected_before_payment: number; missed: number; subgroup_false_alerts: Record<string, {alerts:number; count:number}>}>
}
function Evaluation({token}: {token: string}) {
  const [data, setData] = useState<EvaluationData>()
  const [error, setError] = useState('')
  useEffect(() => {
    let live = true
    api<EvaluationData>('/evaluation/results', token).then(result => { if (live) setData(result) },
      failure => { if (live) setError(failure.message) })
    return () => { live = false }
  }, [token])
  return <><Heading icon={<BarChart3/>} title="Evaluation" description="Measured performance on generated timelines with held-out users and dates."/>
    {!data && <p className={error ? 'error' : 'empty'}>{error || 'Loading measured results…'}</p>}
    {data && <><p className="subtle">Synthetic only · Seed {data.seed} · {data.manifest.test} held-out timelines</p>
      <div className="tool-grid">{Object.entries(data.variants).map(([name, result]) => <section className="panel" key={name}><h2>{name}</h2>
        <div className="metrics"><Metric label="Precision" value={percentage(result.precision)}/><Metric label="Recall" value={percentage(result.recall)}/><Metric label="F1" value={result.f1.toFixed(2)}/><Metric label="False-positive rate" value={percentage(result.false_positive_rate)}/><Metric label="Average precision" value={result.pr_auc.toFixed(2)}/><Metric label="P50 / P95 scoring" value={result.p50_ms.toFixed(1)+' / '+result.p95_ms.toFixed(1)+' ms'}/></div>
        <h3>Confusion matrix</h3><div className="metrics">{result.matrix.map((value,index) => <Metric key={index} label={['True negative','False positive','False negative','True positive'][index]} value={value}/>)}</div>
        <h3>Pre-payment lead time</h3><p>{percentage(result.detected_before_payment)} detected before payment · {result.missed} missed</p>
        {result.lead_hours.length ? <Bars values={result.lead_hours} labels={result.lead_hours.map((_,index) => 'Timeline '+(index+1)+' hours')}/> : <p className="subtle">No early detections.</p>}
        <h3>Legitimate false alerts</h3><ul>{Object.entries(result.subgroup_false_alerts).map(([group,value]) => <li key={group}>{words(group)} · {value.alerts} / {value.count}</li>)}</ul></section>)}</div>
      {data.matched_v0_baseline && <section className="panel"><h2>Baseline fusion without communication context</h2>
        <p>Same held-out timelines and threshold as variant C.</p><div className="metrics">
          <Metric label="Threshold" value={data.matched_v0_baseline.threshold}/>
          <Metric label="Precision" value={percentage(data.matched_v0_baseline.precision)}/>
          <Metric label="Recall" value={percentage(data.matched_v0_baseline.recall)}/>
          <Metric label="F1" value={data.matched_v0_baseline.f1.toFixed(2)}/>
        </div></section>}
      <section className="panel"><h2>Limitations</h2><ul>{data.limitations.map(item => <li key={item}>{item}</li>)}</ul></section></>}
  </>
}
function percentage(value: number) { return (value*100).toFixed(1)+'%' }

createRoot(document.getElementById('root')!).render(<App/>)

