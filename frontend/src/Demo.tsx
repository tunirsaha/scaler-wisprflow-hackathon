const VIDEO_ID = (import.meta.env.VITE_DEMO_VIDEO_ID ?? '').trim()

export default function Demo({ site }: { site?: string }) {
  const at = site ?? 'your first site'
  const STEPS = [
    'Open the Setup tab and choose Load demo data.',
    `Speak a receipt: "10 bags of cement received at ${at}".`,
    'Speak a shortage: "We need 15 bags of cement for tomorrow", then raise the requisition to the manager.',
    'Open the My Data tab to see stock, recent activity and progress change.',
  ]
  const SAY = [
    `Receive: "10 bags of cement received at ${at}"`,
    `Issue: "Issued 4 bags of cement at ${at}"`,
    `Ask stock: "How much cement is in stock at ${at}?"`,
    `Attendance: "Check me in at ${at}" or "Check me out of ${at}"`,
    `Work status: "Slab work at ${at} is 60 percent done", or "What is the status at ${at}?"`,
    'Transfer: "Move 5 bags of cement from one site to another"',
  ]

  return (
    <section className="demo" aria-labelledby="demo-title">
      <div className="demo-text">
        <h2 id="demo-title">How it works</h2>
        <p>
          This screen shows the technology and combines what several roles would see: a worker speaking on the phone, a
          supervisor or site inspection engineer checking progress and attendance, and a manager seeing requisitions, stock and
          activity. In a real deployment each role would get its own view of the same data; here everything is shown together
          so all capabilities are visible at once.
        </p>
        <h3>Setup tab</h3>
        <p>
          Add your sites, with optional coordinates and a radius for attendance. Add materials per site with a unit and an
          opening stock. Define the work checklist (standard checkpoints such as Foundation or Slab work), or load demo data.
          Nothing is hardcoded: site and material names are whatever you type, in any naming style.
        </p>
        <h3>My Data tab</h3>
        <p>
          Live data produced by your voice commands: current stock per site, who is on site now and recent attendance,
          progress per work item, requisitions (purchase requests raised to the manager) and recent activity. Reset transactions clears it without touching your setup.
        </p>
        <h3>What you can say</h3>
        <ul>
          {SAY.map((s) => <li key={s}>{s}</li>)}
        </ul>
        <h3>After you speak</h3>
        <p>
          The speech is transcribed, an LLM extracts a structured command, and code validates it against your setup.
          Shortages ask you to raise a requisition to the manager, then the connector runs. The right panel shows every stage.
        </p>
        <p className="muted">
          The connector is a labelled simulator unless a webhook is set. Attendance location is captured on the phone, not verified.
        </p>
        <h3>Demo script</h3>
        <ol>
          {STEPS.map((s) => <li key={s}>{s}</li>)}
        </ol>
        <p className="muted built-for">Built for India Runs on Voice, a Scaler x Wispr Flow hackathon</p>
      </div>
      <div className="demo-video">
        {VIDEO_ID ? (
          <div className="ratio">
            <iframe
              src={`https://www.youtube-nocookie.com/embed/${encodeURIComponent(VIDEO_ID)}`}
              title="NirmaanVoiceKit demo video"
              allowFullScreen
              loading="lazy"
              referrerPolicy="strict-origin-when-cross-origin"
            />
          </div>
        ) : (
          <div className="ratio placeholder" role="img" aria-label="Demo video placeholder">
            <span>Demo video coming soon</span>
          </div>
        )}
      </div>
    </section>
  )
}
