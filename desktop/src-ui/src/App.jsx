import React, { useCallback, useEffect, useState } from 'react'
import { invoke } from '@tauri-apps/api/core'
import { enable, disable, isEnabled } from '@tauri-apps/plugin-autostart'
import { QRCodeSVG } from 'qrcode.react'
import { tokens } from '../../src/design/tokens.js'

const formatError = (e) => (typeof e === 'string' ? e : e?.message || 'Operation failed')

const panels = [
  { id: 'overview', title: 'Overview' },
  { id: 'pair', title: 'Pair a phone' },
  { id: 'devices', title: 'Paired devices' },
  { id: 'live', title: 'Live view' },
  { id: 'evidence', title: 'Evidence' },
  { id: 'alerts', title: 'Person alerts' },
  { id: 'location', title: 'Location' },
  { id: 'audit', title: 'Audit log' },
  { id: 'subscription', title: 'Subscription' },
  { id: 'settings', title: 'Settings' },
]

export default function App() {
  const [page, setPage] = useState('overview')
  const [ready, setReady] = useState(false)
  const [protecting, setProtecting] = useState(false)
  const [invite, setInvite] = useState(null)
  const [lanIP, setLanIP] = useState('')
  const [pending, setPending] = useState([])
  const [devices, setDevices] = useState([])
  const [evidence, setEvidence] = useState([])
  const [evidenceRetentionDays, setEvidenceRetentionDays] = useState('90')
  const [incidents, setIncidents] = useState([])
  const [lastSeen, setLastSeen] = useState(null)
  const [audit, setAudit] = useState([])
  const [autostart, setAutostart] = useState(false)
  const [billingAccount, setBillingAccount] = useState('')
  const [billingHost, setBillingHost] = useState('')
  const [billingInvite, setBillingInvite] = useState('')
  const [billingPrice, setBillingPrice] = useState('')
  const [billingCloseConfirm, setBillingCloseConfirm] = useState('')
  const [billingStatus, setBillingStatus] = useState(null)
  const [enableGpsd, setEnableGpsd] = useState(false)
  const [relayUrl, setRelayUrl] = useState(
    () => window.localStorage.getItem('laptopwatch_gnss_relay') || '',
  )
  const [personModelPath, setPersonModelPath] = useState(
    () => window.localStorage.getItem('laptopwatch_person_model_path') || '',
  )
  const [personModelSha, setPersonModelSha] = useState(
    () => window.localStorage.getItem('laptopwatch_person_model_sha') || '',
  )
  const [incidentRelayUrl, setIncidentRelayUrl] = useState(
    () => window.localStorage.getItem('laptopwatch_incident_relay') || '',
  )
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  const execute = async (name, fn) => {
    setBusy(name)
    setError('')
    setMessage('')
    try {
      return await fn()
    } catch (e) {
      setError(formatError(e))
      return null
    } finally {
      setBusy('')
    }
  }
  const refresh = useCallback(async () => {
    try {
      const [snapshot, files, health] = await Promise.all([
        invoke('dashboard_snapshot'),
        invoke('evidence_files'),
        invoke('companion_health'),
      ])
      const state = JSON.parse(snapshot)
      setPending(state.pending)
      setDevices(state.devices)
      setIncidents(state.incidents)
      setEvidence(files)
      setProtecting(health.running)
      if (health.last_error) setError(health.last_error)
    } catch (error) {
      void error
    }
  }, [])

  useEffect(() => {
    let active = true
    invoke('initialize_companion')
      .then(async () => {
        if (!active) return
        setReady(true)
        try {
          setLanIP(await invoke('suggest_lan_ip'))
        } catch (error) {
          void error
        }
        try {
          const enabled = await isEnabled()
          setAutostart(enabled)
          if (enabled) {
            const snapshot = JSON.parse(await invoke('dashboard_snapshot'))
            const health = await invoke('companion_health')
            if (!health.running && snapshot.devices?.some((d) => !d.revoked)) {
              try {
                await startGateway()
              } catch (err) {
                setError('Auto-launch could not start the signed gateway: ' + formatError(err))
              }
            }
          }
        } catch (error) {
          void error
        }
        refresh()
      })
      .catch((e) => {
        if (active) setError(formatError(e))
      })
    const id = setInterval(() => {
      if (active) refresh()
    }, 6000)
    return () => {
      active = false
      clearInterval(id)
    }
  }, [refresh])

  useEffect(() => {
    let active = true
    if (page === 'location') {
      invoke('location_snapshot')
        .then((raw) => {
          if (active) setLastSeen(JSON.parse(raw).last_seen || null)
        })
        .catch(() => {
          if (active) setLastSeen(null)
        })
    }
    if (page === 'audit') {
      invoke('audit_history')
        .then((raw) => {
          if (active) setAudit(JSON.parse(raw))
        })
        .catch(() => {
          if (active) {
            setAudit([])
            setError('Audit could not be cryptographically verified. No entries are shown.')
          }
        })
    }
    return () => {
      active = false
    }
  }, [page])

  const startGateway = async () => {
    await invoke('start_companion', {
      allowLan: true,
      enableGpsd,
      relayUrl: enableGpsd && relayUrl.trim() ? relayUrl.trim() : null,
      personModelPath: personModelPath.trim() || null,
      personModelSha: personModelSha.trim() || null,
      incidentRelayUrl:
        personModelPath.trim() && incidentRelayUrl.trim() ? incidentRelayUrl.trim() : null,
    })
    setProtecting(true)
  }
  const startExisting = () =>
    execute('start', async () => {
      await startGateway()
      setMessage('Paired laptop gateway started. Use Android to arm and control it.')
    })

  const createInvite = () =>
    execute('pair', async () => {
      const response = await invoke('create_pair_invitation', { host: lanIP })
      const parsed = JSON.parse(response)
      await startGateway()
      setInvite(parsed)
      setMessage('Secure listener started. Scan this QR and approve the phone below.')
      setProtecting(true)
    })

  const approve = (id) =>
    execute('approve', async () => {
      await invoke('approve_pending', { requestId: id })
      setMessage('Phone approved. Android should now verify its signed status request.')
      refresh()
    })

  const revoke = (id) =>
    execute('revoke', async () => {
      if (!window.confirm('Remove this phone’s remote access?')) return
      await invoke('revoke_device', { deviceId: id })
      setMessage('Access revoked.')
      refresh()
    })

  const stop = () =>
    execute('stop', async () => {
      await invoke('stop_companion')
      setProtecting(false)
      setMessage('Desktop gateway stopped.')
    })

  const commercial = (action) =>
    execute('billing-' + action, async () => {
      const raw = await invoke('billing_action', {
        action,
        accountId: action === 'enroll' ? billingAccount.trim() : null,
        billingUrl: action === 'enroll' ? billingHost.trim() : null,
        inviteCode: action === 'enroll' ? billingInvite.trim() : null,
        priceId: action === 'checkout' ? billingPrice.trim() : null,
        confirmAccountId: action === 'close' ? billingCloseConfirm.trim() : null,
      })
      if (action === 'enroll') setBillingInvite('')
      if (action === 'close') {
        setBillingCloseConfirm('')
        setBillingStatus(null)
      }
      if (action === 'status' || action === 'refresh') {
        setBillingStatus(JSON.parse(raw))
      }
      setMessage(
        action === 'checkout'
          ? 'Paddle checkout opened. The subscription activates only after verified payment.'
          : action === 'portal'
            ? 'Paddle customer portal opened securely.'
            : action === 'close'
              ? JSON.parse(raw).cancellation_pending_count > 0
                ? `Account access closed. ${JSON.parse(raw).cancellation_pending_count} merchant cancellation job(s) remain pending. Do not assume recurring charges have stopped until the provider confirms cancellation.`
                : 'Account access closed. No unconfirmed merchant cancellation jobs were reported; verify the subscription status with the provider.'
              : action === 'enroll'
                ? 'Device enrolled. Complete payment to activate your plan.'
                : action === 'refresh'
                  ? 'Verified subscription refreshed.'
                  : 'License status refreshed.',
      )
    })

  const saveMonitoringSettings = () => {
    window.localStorage.setItem('laptopwatch_gnss_relay', relayUrl.trim())
    window.localStorage.setItem('laptopwatch_person_model_path', personModelPath.trim())
    window.localStorage.setItem('laptopwatch_person_model_sha', personModelSha.trim())
    window.localStorage.setItem('laptopwatch_incident_relay', incidentRelayUrl.trim())
    setMessage('Optional monitoring settings saved on this desktop. Restart gateway to apply.')
  }

  const updateAutostart = (checked) =>
    execute('autostart', async () => {
      if (checked) await enable()
      else await disable()
      setAutostart(await isEnabled())
    })

  return (
    <div className="app">
      <aside className="sidebar" aria-label="Main navigation">
        <div className="brand">
          <img src="/app_icon.jpg" alt="" />
          <div>
            <strong>LaptopWatch</strong>
            <small>SECURITY COMPANION</small>
          </div>
        </div>
        <nav>
          {panels.map((p) => (
            <button key={p.id} className={page === p.id ? 'active' : ''} onClick={() => setPage(p.id)}>
              {p.title}
            </button>
          ))}
        </nav>
        <div className="sidebarFooter">
          Monitoring requires your consent. Visible camera activity only.
        </div>
      </aside>
      <main className="main" aria-live="polite">
        <div className="topline">
          <span className="eyebrow">LAPTOPWATCH / {page.toUpperCase()}</span>
          <span className={'status ' + (protecting ? 'green' : '')}>
            {protecting ? 'Gateway process requested' : 'Not monitoring'}
          </span>
        </div>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        {message && <p className="notice">{message}</p>}
        {!ready && !error && <p>Preparing a private desktop identity…</p>}
        {page === 'overview' && (
          <>
            <h1>Protect your laptop. Stay in control.</h1>
            <p className="lede">
              LaptopWatch pairs your own workstation with Android. Approve each phone, control when the
              camera is armed, and retain evidence locally.
            </p>
            <section className="paperHero" aria-label="Privacy by design">
              <span className="paperHeroEyebrow">VISIBLE SECURITY · OWNER APPROVAL</span>
              <p>
                Every device must be paired in person. Monitoring remains under the owner’s control, with
                clear consent and no covert audio recording.
              </p>
            </section>
            <div className="grid">
              <div className="panel">
                <h3>1. Pair</h3>
                <p>Show a two-minute QR. The phone must prove its key and you approve on this laptop.</p>
                <button disabled={!ready || !!busy} onClick={() => setPage('pair')}>
                  Pair Android
                </button>
              </div>
              <div className="panel">
                <h3>2. Arm</h3>
                <p>
                  Only a paired controller can arm, photograph, record or sound a deterrent. The webcam
                  remains visible to the OS.
                </p>
                <span className="muted">No silent background camera permission.</span>
              </div>
              <div className="panel">
                <h3>3. Recover</h3>
                <p>
                  Review previous evidence. Location requires a real receiver; the last fix survives
                  disconnection.
                </p>
                <button disabled={!ready} onClick={() => setPage('evidence')}>
                  Local evidence
                </button>
              </div>
            </div>
            <h2>Desktop gateway</h2>
            <p>
              Pairing requires a running HTTPS gateway and a valid signed QR. To stop the listener and
              release resources, use Stop gateway or quit.
            </p>
            {devices.some((d) => !d.revoked) && !protecting && (
              <button className="primary" disabled={!ready || !!busy} onClick={startExisting}>
                Start secure gateway for paired phone
              </button>
            )}
            {protecting && (
              <button className="danger" disabled={!!busy} onClick={stop}>
                Stop gateway
              </button>
            )}
          </>
        )}
        {page === 'pair' && (
          <>
            <h1>Pair an Android phone</h1>
            <p className="lede">
              On Android, tap Scan Laptop QR. This invitation expires after 120 seconds and requires a
              final approval on this screen. The TLS fingerprint is bound to the QR.
            </p>
            <div className="panel pairing">
              <label htmlFor="host">Laptop LAN IPv4 (detected; edit if incorrect)</label>
              <input
                id="host"
                value={lanIP}
                onChange={(e) => setLanIP(e.target.value)}
                placeholder="192.168.1.25"
              />
              <button className="primary" disabled={!ready || !!busy || !lanIP} onClick={createInvite}>
                Create pairing QR and start secure listener
              </button>
              {invite && (
                <div className="qrcode">
                  <QRCodeSVG
                    value={invite.uri}
                    size={234}
                    bgColor="#FFFFFF"
                    fgColor={tokens.colors.blue}
                    marginSize={4}
                    level="M"
                  />
                  <p>Keep this QR visible while the phone requests pairing.</p>
                  <small>Expiration: 120 seconds after generation. Rescan if expired.</small>
                </div>
              )}
            </div>
            <h2>Approve a phone</h2>
            {pending.length === 0 ? (
              <p className="empty">No phone awaiting approval. Scan the QR from the Android app.</p>
            ) : (
              pending.map((p) => (
                <div className="device" key={p.request_id}>
                  <div>
                    <strong>{p.label}</strong>
                    <small>Identity fingerprint: {p.public_key_sha256}</small>
                  </div>
                  <div className="actions">
                    <button onClick={() => approve(p.request_id)} disabled={!!busy}>
                      Approve
                    </button>
                    <button
                      className="secondary"
                      onClick={() =>
                        execute('reject', () =>
                          invoke('reject_pending', { requestId: p.request_id }).then(refresh),
                        )
                      }
                    >
                      Reject
                    </button>
                  </div>
                </div>
              ))
            )}
          </>
        )}
        {page === 'devices' && (
          <>
            <h1>Trusted phones</h1>
            <p className="lede">
              Each phone has its own key. Revoking one does not affect your other devices.
            </p>
            {devices.length === 0 ? (
              <p className="empty">No paired phones. Pair one before enabling remote access.</p>
            ) : (
              devices.map((d) => (
                <div className="device" key={d.id}>
                  <div>
                    <strong>{d.id}</strong>
                    <small>{d.revoked ? 'Revoked' : 'Paired and authorized'}</small>
                  </div>
                  {!d.revoked && (
                    <button className="danger" disabled={!!busy} onClick={() => revoke(d.id)}>
                      Revoke
                    </button>
                  )}
                </div>
              ))
            )}
          </>
        )}
        {page === 'live' && (
          <>
            <h1>Live video — paired phone</h1>
            <p className="lede">
              LaptopWatch provides encrypted WebRTC when the laptop is armed, the phone is paired and you
              explicitly initiate a live session on Android.
            </p>
            <div className="panel">
              <h3>Live media is not activated from this dashboard</h3>
              <p>
                Use the paired Android Live view to request the owner-authorized webcam. Desktop camera
                activity must not begin automatically, and recording or microphone access requires its
                own consent.
              </p>
              <span className="muted">
                No live frame displayed here. Desktop-native WebRTC receiver and hardware validation
                remain blocked.
              </span>
            </div>
          </>
        )}
        {page === 'location' && (
          <>
            <h1>Last-known laptop location</h1>
            <p className="lede">
              Read-only history from a real configured GNSS receiver. This screen never invents a GPS fix
              or shows a cached point as LIVE.
            </p>
            <div className="panel">
              <span className="status">LAST SEEN · NOT LIVE</span>
              {lastSeen ? (
                <>
                  <h2>
                    {lastSeen.latitude.toFixed(6)}, {lastSeen.longitude.toFixed(6)}
                  </h2>
                  <p>
                    Accuracy ±{lastSeen.accuracy_meters.toFixed(1)} meters ·{' '}
                    {new Date(lastSeen.observed_at_ms).toLocaleString()} · {lastSeen.provider}
                  </p>
                  <p className="muted">
                    The laptop may have moved or lost power since this fix. Use an owner-approved
                    receiver and relay.
                  </p>
                </>
              ) : (
                <p className="empty">
                  No verified GNSS history. Configure a real gpsd receiver in Settings if lawful and
                  needed.
                </p>
              )}
            </div>
            <button
              onClick={() =>
                execute('location', async () => {
                  const raw = await invoke('location_snapshot')
                  setLastSeen(JSON.parse(raw).last_seen || null)
                })
              }
            >
              Refresh local GNSS history
            </button>
          </>
        )}
        {page === 'audit' && (
          <>
            <h1>Verified action history</h1>
            <p className="lede">
              The Python gateway verifies the Ed25519 hash chain before returning up to 100 recent
              entries. Tampered records are withheld.
            </p>
            {audit.length === 0 ? (
              <p className="empty">No verified audit events available.</p>
            ) : (
              <ul className="files">
                {audit
                  .slice()
                  .reverse()
                  .map((event, i) => (
                    <li key={i}>
                      <div>
                        <strong>
                          {event.action} · {event.result}
                        </strong>
                        <small>
                          {new Date(event.timestamp_ms).toLocaleString()} · {event.device}
                        </small>
                      </div>
                    </li>
                  ))}
              </ul>
            )}
            <button
              disabled={!ready || !!busy}
              onClick={() =>
                execute('audit', async () => {
                  const verified = await invoke('audit_history')
                  setAudit(JSON.parse(verified))
                })
              }
            >
              Verify and refresh audit log
            </button>
            <p className="muted">
              Signed local history is not an independent external timestamp or forensic chain-of-custody
              guarantee.
            </p>
          </>
        )}
        {page === 'evidence' && (
          <>
            <h1>Local evidence</h1>
            <p className="lede">
              Photographs and recordings remain on this laptop. Only armed, authenticated actions can
              create new evidence. Files are not uploaded by default.
            </p>
            {evidence.length === 0 ? (
              <p className="empty">
                No evidence files yet. Arm from a paired phone, then capture a photo or video.
              </p>
            ) : (
              <ul className="files">
                {evidence.map((e) => (
                  <li key={e.name}>
                    <strong>{e.name}</strong>
                    <span>{(e.size / 1048576).toFixed(2)} MB</span>
                  </li>
                ))}
              </ul>
            )}
            <button
              disabled={!ready}
              onClick={() => execute('evidence-folder', () => invoke('open_evidence_directory'))}
            >
              Open private evidence folder
            </button>
            <div className="panel">
              <h3>Evidence retention and deletion</h3>
              <p>
                Choose an age threshold and explicitly purge older local photographs and recordings. This
                runs inside the live recorder so an active recording is protected. Normal file deletion
                is not guaranteed secure erasure.
              </p>
              <label htmlFor="evidenceRetentionDays">Delete evidence older than (days)</label>
              <input
                id="evidenceRetentionDays"
                type="number"
                min="1"
                max="3650"
                value={evidenceRetentionDays}
                onChange={(event) => setEvidenceRetentionDays(event.target.value)}
              />
              <button
                className="danger"
                disabled={
                  !ready ||
                  !!busy ||
                  !/^\d+$/.test(evidenceRetentionDays) ||
                  Number(evidenceRetentionDays) < 1 ||
                  Number(evidenceRetentionDays) > 3650
                }
                onClick={() =>
                  execute('purge-evidence', async () => {
                    const days = Number(evidenceRetentionDays)
                    if (
                      !window.confirm(
                        `Permanently delete local evidence older than ${days} days? Export anything you need first.`,
                      )
                    )
                      return
                    const raw = await invoke('purge_expired_evidence', { retentionDays: days })
                    const result = JSON.parse(raw)
                    setMessage(
                      `${result.files_removed} evidence file(s) deleted. This is ordinary filesystem deletion, not secure erasure.`,
                    )
                    await refresh()
                  })
                }
              >
                Purge expired evidence
              </button>
              <p className="muted">
                When the gateway is active, cleanup uses its private owner channel and protects an
                ongoing recording. When it is stopped, cleanup runs locally without opening a network
                listener.
              </p>
            </div>
            <p className="muted">
              Evidence is encrypted in the laptop vault. Files in this folder are encrypted vault
              objects, not directly playable JPEG/MP4 files. View or export decrypted copies through an
              authenticated paired phone; share only with the permission of affected people.
            </p>
          </>
        )}
        {page === 'alerts' && (
          <>
            <h1>Verified person alerts</h1>
            <p className="lede">
              No unverified motion is treated as a person. Events require an explicit camera arm and
              SHA-256 verified person model. Automatic evidence remains on this computer unless you
              configure a separate incident notification relay.
            </p>
            {incidents.length === 0 ? (
              <p className="empty">
                No verified incidents received yet. This does not prove the camera or model is active;
                check Settings.
              </p>
            ) : (
              <ul className="files">
                {incidents.map((i) => (
                  <li key={i.id}>
                    <div>
                      <strong>Person detected · # {i.id}</strong>
                      <small>
                        {new Date(i.observed_at_ms).toLocaleString()} · confidence{' '}
                        {(i.confidence * 100).toFixed(1)}% ·{' '}
                        {i.evidence_id ? 'photo captured' : 'no auto-photo'}
                        {i.video_id ? ' · MP4 recorded' : ''}
                      </small>
                    </div>
                    <span>{i.state || 'unread'}</span>
                  </li>
                ))}
              </ul>
            )}
            <button disabled={!ready} onClick={refresh}>
              Refresh incidents
            </button>
            <p className="muted">
              Foreground Android sync uses signed HTTPS. Background FCM notifications require a
              separately configured provider, owner enrollment and Internet access.
            </p>
          </>
        )}
        {page === 'subscription' && (
          <>
            <h1>Your LaptopWatch subscription</h1>
            <p className="lede">
              Local security controls remain available without payment. Remote services require a
              currently valid, device-bound and issuer-signed entitlement.
            </p>
            <div className="panel">
              <h3>Current entitlement</h3>
              <p>
                {billingStatus
                  ? billingStatus.plan === 'free'
                    ? 'Free · local features only'
                    : billingStatus.plan +
                      ' · expires ' +
                      new Date(billingStatus.expires_at * 1000).toLocaleString()
                  : 'No verified license status loaded.'}
              </p>
              <button disabled={!ready || !!busy} onClick={() => commercial('status')}>
                Verify local license
              </button>
              <button disabled={!ready || !!busy} onClick={() => commercial('refresh')}>
                Refresh from billing service
              </button>
            </div>
            <div className="panel">
              <h3>First-time account enrollment</h3>
              <p>
                Obtain your account ID and one-time invitation from the verified seller. The invitation
                is not stored on this screen.
              </p>
              <label htmlFor="billingAccount">Customer account UUID</label>
              <input
                id="billingAccount"
                autoComplete="off"
                value={billingAccount}
                onChange={(e) => setBillingAccount(e.target.value)}
                placeholder="Account UUID"
              />
              <label htmlFor="billingHost">Approved billing HTTPS domain</label>
              <input
                id="billingHost"
                autoComplete="off"
                value={billingHost}
                onChange={(e) => setBillingHost(e.target.value)}
                placeholder="https://billing.yourdomain.com"
              />
              <label htmlFor="billingInvite">One-time enrollment invitation</label>
              <input
                id="billingInvite"
                type="password"
                autoComplete="off"
                value={billingInvite}
                onChange={(e) => setBillingInvite(e.target.value)}
                placeholder="Private invitation"
              />
              <button
                disabled={!ready || !!busy || !billingAccount || !billingHost || !billingInvite}
                onClick={() => commercial('enroll')}
              >
                Enroll this desktop
              </button>
            </div>
            <div className="panel">
              <h3>Purchase or manage</h3>
              <p>
                Only a verified Paddle payment and signed subscription event can activate paid features.
                Checkout and payment-method management open the provider&apos;s secure browser pages.
              </p>
              <label htmlFor="billingPrice">Approved Paddle plan price identifier</label>
              <input
                id="billingPrice"
                value={billingPrice}
                onChange={(e) => setBillingPrice(e.target.value)}
                autoComplete="off"
                placeholder="pri_..."
              />
              <button
                disabled={!ready || !!busy || !billingPrice}
                onClick={() => commercial('checkout')}
              >
                Open secure checkout
              </button>
              <button disabled={!ready || !!busy} onClick={() => commercial('portal')}>
                Manage subscription with Paddle
              </button>
              <p className="muted">
                No payment-card information is entered into LaptopWatch. Account closure is separate from
                provider cancellation; cancel the subscription in the Paddle portal first.
              </p>
            </div>
            <div className="panel">
              <h3>Close commercial account</h3>
              <p>
                Closing revokes your commercial account and license immediately. It does not remove local
                camera evidence and does not cancel Paddle billing. Cancel any active Paddle subscription
                in the portal before closing.
              </p>
              <label htmlFor="billingClose">Type your complete customer account UUID to confirm</label>
              <input
                id="billingClose"
                value={billingCloseConfirm}
                autoComplete="off"
                onChange={(e) => setBillingCloseConfirm(e.target.value)}
                placeholder="Exact customer account UUID"
              />
              <button
                className="danger"
                disabled={
                  !ready ||
                  !!busy ||
                  !billingCloseConfirm ||
                  billingCloseConfirm !== billingAccount.trim()
                }
                onClick={() => {
                  if (
                    !window.confirm(
                      'Close this commercial account and revoke paid access? LaptopWatch will request immediate Paddle cancellation, but any unconfirmed cancellation remains pending until the provider confirms it.',
                    )
                  )
                    return
                  commercial('close')
                }}
              >
                Close commercial account
              </button>
            </div>
          </>
        )}
        {page === 'settings' && (
          <>
            <h1>Safety &amp; startup</h1>
            <div className="panel">
              <div className="switchrow">
                <div>
                  <h3>Launch LaptopWatch at login</h3>
                  <p>Optional. Starting the app does not automatically arm your camera.</p>
                </div>
                <input
                  type="checkbox"
                  checked={autostart}
                  onChange={(e) => updateAutostart(e.target.checked)}
                  aria-label="Launch at login"
                />
              </div>
            </div>
            <div className="panel">
              <h3>Optional GPS and remote last-seen</h3>
              <p>
                Location upload is OFF by default. Enable only on a laptop you own, with an actual gpsd
                receiver and lawful consent. The public relay must be deployed and have the laptop/phone
                public keys enrolled separately.
              </p>
              <label className="switchrow">
                <span>Use a configured real GNSS receiver (gpsd) while laptop is awake</span>
                <input
                  type="checkbox"
                  checked={enableGpsd}
                  onChange={(e) => {
                    setEnableGpsd(e.target.checked)
                    if (!e.target.checked) setRelayUrl('')
                  }}
                  aria-label="Opt in to GPS hardware polling"
                />
              </label>
              <label htmlFor="ownerRelay">Owner&apos;s HTTPS relay domain (optional)</label>
              <input
                id="ownerRelay"
                value={relayUrl}
                disabled={!enableGpsd || protecting}
                placeholder="https://relay.yourdomain.com"
                onChange={(e) => setRelayUrl(e.target.value)}
                style={{
                  width: '100%',
                  padding: 10,
                  border: '1px solid var(--color-hairline)',
                  borderRadius: 'var(--radius-control)',
                  marginTop: 8,
                }}
              />
              <p>
                Tracking settings apply only when you next start the desktop gateway. Disable the service
                to stop sampling and uploading. No data is sent until a real receiver, explicit opt-in
                and trusted, reachable relay exist.
              </p>
            </div>
            <div className="panel">
              <h3>Person detection — installed model required</h3>
              <p>
                Place your legally licensed YOLOX Nano ONNX file on this laptop and enter its verified
                SHA-256 checksum. No untrusted downloaded model is executed automatically. Until
                installed, person alerts and automatic capture are unavailable.
              </p>
              <label htmlFor="personModelPath">Absolute ONNX file path</label>
              <input
                id="personModelPath"
                value={personModelPath}
                disabled={protecting}
                onChange={(e) => setPersonModelPath(e.target.value)}
                placeholder="C:\\Models\\yolox_nano.onnx"
                style={{
                  width: '100%',
                  padding: 10,
                  margin: '8px 0',
                  border: '1px solid #ccd7e1',
                  borderRadius: 6,
                }}
              />
              <label htmlFor="personModelSha">Verified model SHA-256</label>
              <input
                id="personModelSha"
                value={personModelSha}
                disabled={protecting}
                onChange={(e) => setPersonModelSha(e.target.value)}
                placeholder="64 lowercase hexadecimal characters"
                style={{
                  width: '100%',
                  padding: 10,
                  margin: '8px 0',
                  border: '1px solid #ccd7e1',
                  borderRadius: 6,
                }}
              />
              <label htmlFor="incidentRelayUrl">Optional HTTPS incident push relay</label>
              <input
                id="incidentRelayUrl"
                value={incidentRelayUrl}
                disabled={protecting}
                onChange={(e) => setIncidentRelayUrl(e.target.value)}
                placeholder="https://relay.yourdomain.com"
                style={{
                  width: '100%',
                  padding: 10,
                  margin: '8px 0',
                  border: '1px solid #ccd7e1',
                  borderRadius: 6,
                }}
              />
              <button disabled={protecting} onClick={saveMonitoringSettings}>
                Save optional settings
              </button>
            </div>
            <div className="panel">
              <h3>Privacy</h3>
              <p>
                Only record where you are legally permitted. Camera hardware indicators stay on during
                capture; stop and disarm explicitly. Sleeping or powered-off laptops cannot stream live
                video or run ordinary GNSS polling.
              </p>
            </div>
            <div className="panel">
              <h3>Release status</h3>
              <p>
                This desktop frontend is under development and requires packaging, signing, installer
                tests, OS key-storage hardening and real-device verification.
              </p>
            </div>
          </>
        )}
        <footer>Built for private, consent-based laptop security. No stealth capture.</footer>
      </main>
    </div>
  )
}
