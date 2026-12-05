import { useState } from "react";
import {
  ArrowRight,
  BadgeCheck,
  CircleAlert,
  CircleCheckBig,
  CircleX,
  Eye,
  GitBranch,
  Globe,
  KeyRound,
  Lock,
  MailCheck,
  Radar,
  ShieldAlert,
  ShieldCheck,
  ShieldHalf,
  Siren,
} from "lucide-react";
import { defenceCycle, faqs, frameworks, pipeline, showcase, siteControls } from "./data";

const API_URL = (import.meta.env.VITE_API_URL || "https://api.thuemancokelimited.com").replace(/\/$/, "");

export function requestAssessment(service, message) {
  window.dispatchEvent(new CustomEvent("tcl-prefill-enquiry", { detail: { service, message } }));
  document.getElementById("contact")?.scrollIntoView({ behavior: "smooth" });
}

const cycleIcons = [Eye, Radar, ShieldHalf, Siren];

export function CyberDefence() {
  return (
    <section className="section section-dark cyber-section" id="cyber-defence">
      <div className="container">
        <div className="section-heading">
          <div>
            <span className="kicker">Cyber defence programme</span>
            <h2>Find the threat before it finds you.</h2>
          </div>
          <p className="large-copy">
            Criminal markets on the dark web trade stolen passwords, access to company networks and ready-made
            phishing kits every day. Our programme continuously watches for your organisation's exposure, scans for
            weaknesses attackers can see, and hardens your defences so you become a target they pass over.
          </p>
        </div>
        <div className="cycle-grid">
          {defenceCycle.map(({ step, title, text, points }, i) => {
            const Icon = cycleIcons[i];
            return (
              <article className="cycle-card" key={step}>
                <div className="cycle-top"><Icon /><span>{String(i + 1).padStart(2, "0")} · {step}</span></div>
                <h3>{title}</h3>
                <p>{text}</p>
                <ul>{points.map((p) => <li key={p}><CircleCheckBig size={16} />{p}</li>)}</ul>
              </article>
            );
          })}
        </div>
        <div className="framework-strip">
          <strong>Aligned with recognised frameworks</strong>
          <div>{frameworks.map((f) => <span key={f}>{f}</span>)}</div>
        </div>
        <div className="cyber-cta">
          <div>
            <strong>Free dark-web exposure snapshot</strong>
            <span>We check whether your company domain appears in known breaches and what attackers can see from outside. No obligation.</span>
          </div>
          <button className="btn" type="button" onClick={() => requestAssessment(
            "Cyber defence & dark-web monitoring",
            "Please run a free dark-web exposure snapshot for our company domain: ",
          )}>Request my snapshot <ArrowRight size={18} /></button>
        </div>
      </div>
    </section>
  );
}

/* ----------------------------- Security Lab ----------------------------- */

function Result({ passed, label, children }) {
  const Icon = passed === null ? CircleAlert : passed ? CircleCheckBig : CircleX;
  return (
    <li className={`check ${passed === null ? "warn" : passed ? "pass" : "fail"}`}>
      <Icon size={18} />
      <div><strong>{label}</strong>{children && <span>{children}</span>}</div>
    </li>
  );
}

function WebsiteScan() {
  const [url, setUrl] = useState("");
  const [state, setState] = useState({ status: "idle" });

  async function run(e) {
    e.preventDefault();
    setState({ status: "loading" });
    try {
      const res = await fetch(`${API_URL}/api/security/scan?url=${encodeURIComponent(url.trim())}`);
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "The scan could not be completed.");
      setState({ status: "done", data });
    } catch (err) {
      setState({ status: "error", message: err.message || "The scan could not be completed." });
    }
  }

  const data = state.data;
  return (
    <div className="lab-panel">
      <p>Grade any public website's HTTPS and browser security headers, the protections that block clickjacking, script injection and downgrade attacks.</p>
      <form className="lab-form" onSubmit={run}>
        <label className="sr-only" htmlFor="scan-url">Website address</label>
        <input id="scan-url" required maxLength="300" placeholder="yourcompany.com" value={url} onChange={(e) => setUrl(e.target.value)} />
        <button className="btn" disabled={state.status === "loading"}>{state.status === "loading" ? "Scanning…" : "Scan website"}</button>
      </form>
      {state.status === "error" && <p className="lab-error" role="alert">{state.message}</p>}
      {data && state.status === "done" && (
        <div className="lab-result" aria-live="polite">
          <div className="grade-row">
            <span className={`grade grade-${data.grade}`}>{data.grade}</span>
            <div>
              <strong>{data.score}/100 for {data.final_url}</strong>
              <progress max="100" value={data.score}>{data.score}%</progress>
              {data.tls?.days_remaining !== undefined && <span>Certificate expires in {data.tls.days_remaining} days</span>}
            </div>
          </div>
          <ul className="checks">
            {data.checks.map((c) => <Result key={c.id} passed={c.passed} label={c.label}>{c.passed ? c.value || null : c.why}</Result>)}
          </ul>
          {data.score < 90 && (
            <button className="btn btn-outline" type="button" onClick={() => requestAssessment(
              "Cybersecurity & Governance",
              `Our website ${data.final_url} scored ${data.grade} (${data.score}/100) in your Security Lab. Please help us fix the gaps.`,
            )}>Get help fixing these issues <ArrowRight size={16} /></button>
          )}
        </div>
      )}
    </div>
  );
}

async function dns(name, type) {
  const res = await fetch(`https://cloudflare-dns.com/dns-query?name=${encodeURIComponent(name)}&type=${type}`, {
    headers: { accept: "application/dns-json" },
  });
  if (!res.ok) throw new Error("DNS lookup failed.");
  return res.json();
}

const txt = (answer = []) => answer.filter((a) => a.type === 16).map((a) => a.data.replace(/^"|"$/g, "").replace(/" "/g, ""));

function EmailCheck() {
  const [domain, setDomain] = useState("");
  const [state, setState] = useState({ status: "idle" });

  async function run(e) {
    e.preventDefault();
    const d = domain.trim().toLowerCase().replace(/^.*@/, "").replace(/^https?:\/\//, "").split("/")[0];
    if (!/^[a-z0-9.-]+\.[a-z]{2,}$/.test(d)) {
      setState({ status: "error", message: "Enter a domain such as yourcompany.com." });
      return;
    }
    setState({ status: "loading" });
    try {
      const [mx, root, dmarc, caa] = await Promise.all([dns(d, "MX"), dns(d, "TXT"), dns(`_dmarc.${d}`, "TXT"), dns(d, "CAA")]);
      if (mx.Status === 3) throw new Error("That domain does not exist.");
      const spf = txt(root.Answer).find((r) => r.toLowerCase().startsWith("v=spf1"));
      const dm = txt(dmarc.Answer).find((r) => r.toLowerCase().startsWith("v=dmarc1"));
      const policy = dm?.match(/;\s*p=(\w+)/i)?.[1]?.toLowerCase();
      setState({
        status: "done",
        domain: d,
        mx: (mx.Answer || []).filter((a) => a.type === 15).length > 0,
        spf,
        spfValid: !!spf && /^v=spf1(\s|$)/i.test(spf),
        spfStrict: !!spf && /^v=spf1(\s|$)/i.test(spf) && /\s[-~]all\s*$/i.test(spf),
        dmarc: dm,
        policy,
        dnssec: !!root.AD,
        caa: (caa.Answer || []).some((a) => a.type === 257),
      });
    } catch (err) {
      setState({ status: "error", message: err.message || "The check could not be completed." });
    }
  }

  const r = state;
  const spoofable = r.status === "done" && (!r.dmarc || r.policy === "none" || !r.spfValid);
  return (
    <div className="lab-panel">
      <p>Check whether criminals could send convincing fake emails from your domain, the starting point of most invoice fraud and phishing attacks.</p>
      <form className="lab-form" onSubmit={run}>
        <label className="sr-only" htmlFor="email-domain">Email domain</label>
        <input id="email-domain" required maxLength="253" placeholder="yourcompany.com" value={domain} onChange={(e) => setDomain(e.target.value)} />
        <button className="btn" disabled={r.status === "loading"}>{r.status === "loading" ? "Checking…" : "Check domain"}</button>
      </form>
      {r.status === "error" && <p className="lab-error" role="alert">{r.message}</p>}
      {r.status === "done" && (
        <div className="lab-result" aria-live="polite">
          <div className={`verdict ${spoofable ? "bad" : "good"}`}>
            {spoofable ? <ShieldAlert /> : <ShieldCheck />}
            <strong>{spoofable ? `${r.domain} can likely be spoofed by attackers.` : `${r.domain} is protected against email spoofing.`}</strong>
          </div>
          <ul className="checks">
            <Result passed={r.mx} label="Mail servers (MX) published">{r.mx ? null : "No mail servers found for this domain."}</Result>
            <Result passed={r.spfStrict} label="SPF sender policy">
              {!r.spf ? "No SPF record: anyone can claim to send mail as this domain."
                : !r.spfValid ? `Malformed SPF record ("${r.spf}"): mail servers will ignore it.`
                : !r.spfStrict ? `${r.spf} (does not end in ~all or -all, so it does not restrict senders)` : r.spf}
            </Result>
            <Result passed={r.policy === "reject" || r.policy === "quarantine" ? true : r.dmarc ? null : false} label={`DMARC enforcement${r.policy ? ` (p=${r.policy})` : ""}`}>
              {!r.dmarc ? "No DMARC record: spoofed email is delivered." : r.policy === "none" ? "DMARC only monitors; spoofed email is still delivered." : "Spoofed email is blocked or quarantined."}
            </Result>
            <Result passed={r.dnssec ? true : null} label="DNSSEC signed">{r.dnssec ? null : "Not signed: DNS answers could be forged in transit."}</Result>
            <Result passed={r.caa ? true : null} label="CAA certificate restriction">{r.caa ? null : "Any certificate authority may issue certificates for this domain."}</Result>
          </ul>
          {spoofable && (
            <button className="btn btn-outline" type="button" onClick={() => requestAssessment(
              "Cybersecurity & Governance",
              `Our email domain ${r.domain} appears spoofable (Security Lab check). Please help us set up SPF, DKIM and DMARC enforcement.`,
            )}>Fix my email security <ArrowRight size={16} /></button>
          )}
        </div>
      )}
    </div>
  );
}

async function sha1Hex(text) {
  const buf = await crypto.subtle.digest("SHA-1", new TextEncoder().encode(text));
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("").toUpperCase();
}

function PasswordCheck() {
  const [pw, setPw] = useState("");
  const [state, setState] = useState({ status: "idle" });

  async function run(e) {
    e.preventDefault();
    setState({ status: "loading" });
    try {
      const hash = await sha1Hex(pw);
      const prefix = hash.slice(0, 5);
      const suffix = hash.slice(5);
      const res = await fetch(`https://api.pwnedpasswords.com/range/${prefix}`, { headers: { "Add-Padding": "true" } });
      if (!res.ok) throw new Error("The breach database is unavailable right now.");
      const body = await res.text();
      const line = body.split("\n").find((l) => l.startsWith(suffix));
      const count = line ? parseInt(line.split(":")[1], 10) : 0;
      setPw("");
      setState({ status: "done", count });
    } catch (err) {
      setState({ status: "error", message: err.message || "The check could not be completed." });
    }
  }

  return (
    <div className="lab-panel">
      <p>See whether a password already circulates in criminal breach collections. Your password is hashed in this browser and only the first 5 characters of the hash are sent (k-anonymity), so it never leaves your device.</p>
      <form className="lab-form" onSubmit={run}>
        <label className="sr-only" htmlFor="pw-check">Password to check</label>
        <input id="pw-check" type="password" required autoComplete="off" placeholder="Enter a password to test" value={pw} onChange={(e) => setPw(e.target.value)} />
        <button className="btn" disabled={state.status === "loading"}>{state.status === "loading" ? "Checking…" : "Check exposure"}</button>
      </form>
      {state.status === "error" && <p className="lab-error" role="alert">{state.message}</p>}
      {state.status === "done" && (
        <div className="lab-result" aria-live="polite">
          <div className={`verdict ${state.count ? "bad" : "good"}`}>
            {state.count ? <ShieldAlert /> : <ShieldCheck />}
            <strong>
              {state.count
                ? `Exposed: this password appears ${state.count.toLocaleString()} times in known breaches. Stop using it everywhere.`
                : "Not found in known breach collections. Keep it unique and protected with MFA."}
            </strong>
          </div>
          {state.count > 0 && (
            <button className="btn btn-outline" type="button" onClick={() => requestAssessment(
              "Cyber defence & dark-web monitoring",
              "We found an exposed password using your Security Lab. Please help us check our staff accounts for dark-web exposure.",
            )}>Check my organisation's exposure <ArrowRight size={16} /></button>
          )}
        </div>
      )}
      <small className="lab-note">Breach data courtesy of the Have I Been Pwned Pwned Passwords service.</small>
    </div>
  );
}

const labTabs = [
  { id: "web", label: "Website scan", icon: Globe, Component: WebsiteScan },
  { id: "email", label: "Email spoofing check", icon: MailCheck, Component: EmailCheck },
  { id: "password", label: "Password exposure", icon: KeyRound, Component: PasswordCheck },
];

export function SecurityLab() {
  const [tab, setTab] = useState("web");
  const Active = labTabs.find((t) => t.id === tab).Component;
  return (
    <section className="section lab-section" id="security-lab">
      <div className="container lab-grid">
        <div>
          <span className="kicker">Free Security Lab</span>
          <h2>Test your exposure in seconds.</h2>
          <p className="large-copy">
            Three live tools from our assessment toolkit. They show a fraction of what a full Thueman Coke
            security assessment covers, and they are free to use.
          </p>
          <ul className="lab-points">
            <li><Lock size={18} /> No sign-up and nothing stored</li>
            <li><ShieldCheck size={18} /> Read-only, non-intrusive checks</li>
            <li><BadgeCheck size={18} /> Plain-English results with next steps</li>
          </ul>
        </div>
        <div className="lab-card">
          <div className="lab-tabs" role="tablist" aria-label="Security tools">
            {labTabs.map(({ id, label, icon: Icon }) => (
              <button key={id} role="tab" type="button" aria-selected={tab === id} className={tab === id ? "active" : ""} onClick={() => setTab(id)}>
                <Icon size={17} />{label}
              </button>
            ))}
          </div>
          <div role="tabpanel"><Active /></div>
        </div>
      </div>
    </section>
  );
}

/* --------------------------- Software delivery --------------------------- */

export function BuildOps() {
  return (
    <section className="section" id="devsecops">
      <div className="container">
        <div className="section-heading">
          <div><span className="kicker">How we build software</span><h2>Secure by design. Shipped with discipline.</h2></div>
          <p>Every application we deliver goes through the same DevSecOps pipeline, so security, quality and maintainability are checked automatically rather than left to chance.</p>
        </div>
        <ol className="pipeline">
          {pipeline.map(([stage, text], i) => (
            <li key={stage}><span>{String(i + 1).padStart(2, "0")}</span><strong>{stage}</strong><p>{text}</p></li>
          ))}
        </ol>
        <h3 className="sub-heading"><GitBranch size={20} /> Selected work</h3>
        <div className="showcase-grid">
          {showcase.map((p) => (
            <article className="showcase-card" key={p.title}>
              <span className="mini-label">{p.type}</span>
              <h3>{p.title}</h3>
              <p>{p.text}</p>
              <div className="tags">{p.stack.map((s) => <span key={s}>{s}</span>)}</div>
              <ul>{p.security.map((s) => <li key={s}><ShieldCheck size={15} />{s}</li>)}</ul>
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}

export function TrustPanel() {
  return (
    <section className="section section-dark trust-section" id="trust">
      <div className="container trust-grid">
        <div>
          <span className="kicker">We practise what we sell</span>
          <h2>How this website is protected.</h2>
          <p className="large-copy">
            A security partner should be able to show its own defences. These controls protect this site and
            your enquiries today. Run our website scan on <strong>thuemancokelimited.com</strong> to see them.
          </p>
          <a className="btn btn-ghost" href="/.well-known/security.txt">Read our security.txt</a>
        </div>
        <ul className="control-list">
          {siteControls.map((c) => <li key={c}><CircleCheckBig size={18} />{c}</li>)}
        </ul>
      </div>
    </section>
  );
}

export function Faq() {
  return (
    <section className="section faq-section" id="faq">
      <div className="container faq-grid">
        <div>
          <span className="kicker">Questions</span>
          <h2>Frequently asked questions.</h2>
        </div>
        <div className="faq-list">
          {faqs.map(({ q, a }) => (
            <details key={q}>
              <summary>{q}</summary>
              <p>{a}</p>
            </details>
          ))}
        </div>
      </div>
    </section>
  );
}
