import { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowRight,
  CheckCircle2,
  ChevronRight,
  CircleCheckBig,
  Globe2,
  Mail,
  MapPin,
  Menu,
  MessageCircle,
  Phone,
  ServerCog,
  Sparkles,
  X,
} from "lucide-react";
import { sectors, services, solutionMap } from "./data";
import { BuildOps, CyberDefence, Faq, SecurityLab, TrustPanel } from "./sections";

const API_URL = (import.meta.env.VITE_API_URL || "https://api.thuemancokelimited.com").replace(/\/$/, "");


function CookieConsent() {
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const choice = localStorage.getItem("tcl_cookie_consent");
    if (!choice) setVisible(true);

    const openSettings = () => setVisible(true);
    window.addEventListener("tcl-open-cookie-settings", openSettings);
    return () => window.removeEventListener("tcl-open-cookie-settings", openSettings);
  }, []);

  function choose(value) {
    localStorage.setItem("tcl_cookie_consent", value);
    setVisible(false);
  }

  if (!visible) return null;

  return (
    <div className="cookie-banner" role="dialog" aria-live="polite" aria-label="Cookie preferences">
      <div className="cookie-copy">
        <strong>Your privacy choices</strong>
        <p>
          We use essential browser storage to remember your preferences and support core website functions.
          We will not use optional analytics or marketing cookies unless you accept them. You can accept or
          decline optional cookies now and change your choice later. Read our <a href="./privacy.html#cookies">privacy and cookie notice</a>.
        </p>
      </div>
      <div className="cookie-actions">
        <button className="cookie-decline" type="button" onClick={() => choose("declined")}>Decline optional cookies</button>
        <button className="btn cookie-accept" type="button" onClick={() => choose("accepted")}>Accept cookies</button>
      </div>
    </div>
  );
}

function Navbar() {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const desktop = window.matchMedia("(min-width: 1181px)");
    const closeDesktopMenu = () => { if (desktop.matches) setOpen(false); };
    desktop.addEventListener("change", closeDesktopMenu);
    return () => desktop.removeEventListener("change", closeDesktopMenu);
  }, []);
  const links = [
    ["Services", "#services"],
    ["Our work", "#showcase"],
    ["Cyber Defence", "#cyber-defence"],
    ["Security Lab", "#security-lab"],
    ["Enterprise Software", "./software.html"],
    ["Customer portal", "https://customers.thuemancokelimited.com/start"],
    ["About", "#about"],
    ["Contact", "#contact"],
  ];

  return (
    <header className="nav-shell">
      <nav className="nav container" aria-label="Main navigation">
        <a className="brand" href="#top" aria-label="Thueman Coke Limited home">
          <img src="./images/thueman-coke-logo.png" alt="" />
          <span><strong>Thueman Coke</strong><small>Limited</small></span>
        </a>

        <button className="mobile-menu" onClick={() => setOpen(!open)} aria-label="Open menu" aria-expanded={open}>
          {open ? <X /> : <Menu />}
        </button>

        <div className={`nav-links ${open ? "open" : ""}`}>
          {links.map(([label, href]) => (
            <a key={href} href={href} onClick={() => setOpen(false)}>{label}</a>
          ))}
          <a className="btn btn-small" href="#contact" onClick={() => setOpen(false)}>Start a project</a>
        </div>
      </nav>
    </header>
  );
}

function Hero() {
  return (
    <section className="hero" id="top">
      <div className="hero-grid container">
        <div className="hero-copy">
          <div className="eyebrow"><Sparkles size={16} /> Technology engineered around your business</div>
          <h1>Build smarter.<span> Defend stronger.</span><br />Scale with confidence.</h1>
          <p className="hero-lead">
            Cybersecurity, dark-web threat monitoring, secure software development, AI, cloud and healthcare
            technology, delivered with more than 35 years of international IT experience across the UK, Europe,
            USA and the Caribbean.
          </p>
          <div className="hero-actions">
            <a className="btn" href="#contact">Discuss your project <ArrowRight size={18} /></a>
            <a className="btn btn-ghost" href="#security-lab">Run a free security check</a>
            <a className="btn btn-ghost" href="./software.html#request">Software & customer access</a>
          </div>
          <div className="proof-row">
            <div><strong>35+</strong><span>Years global IT experience</span></div>
            <div><strong>4</strong><span>International regions</span></div>
            <div><strong>Secure-by-design</strong><span>DevSecOps software delivery</span></div>
          </div>
        </div>

        <div className="hero-visual" aria-label="Technology architecture illustration">
          <div className="grid-orb orb-1"></div>
          <div className="grid-orb orb-2"></div>
          <div className="tech-card">
            <div className="tech-card-heading"><ServerCog size={22} /><span>Enterprise Technology Fabric</span></div>
            <div className="architecture">
              <span>Threat intel</span><i></i><span>Detection</span><i></i><span>Response</span>
              <span>Applications</span><i></i><span>Cloud</span><i></i><span>Networks</span>
            </div>
            <div className="live-line"><span></span> Continuous monitoring · dark-web watch · hardened by default</div>
          </div>
          <div className="float-card float-one"><span>Dark-web watch</span><strong>Leaked credentials found before criminals use them</strong></div>
          <div className="float-card float-two"><span>Global delivery</span><strong>UK · Europe · USA · Caribbean</strong></div>
        </div>
      </div>
    </section>
  );
}

function Credibility() {
  return (
    <section className="credibility">
      <div className="container">
        <p>Experience spanning complex technology environments including</p>
        <div className="credibility-grid">
          <span>NHS</span><span>AstraZeneca</span><span>Leica Biosystems</span>
          <span>New York University in London</span><span>Hotels</span><span>Charities & Schools</span>
        </div>
        <small>Organisation names describe prior professional experience and do not imply current endorsement or partnership.</small>
      </div>
    </section>
  );
}

function Showcase() {
  return (
    <section className="section showcase-section" id="showcase" aria-labelledby="showcase-title">
      <div className="container">
        <div className="section-heading">
          <div><span className="kicker">Built by Thueman Coke Limited</span><h2 id="showcase-title">Software that works.<br />Websites that connect.</h2></div>
          <p>We design and build business software, websites and customer portals. Watch our short showcase, then explore two of our live website examples.</p>
        </div>
        <figure className="showcase-film">
          <video controls playsInline preload="none" width="1280" height="720"
            poster="./media/showcase/tcl-build-showcase-poster.webp" aria-label="Thueman Coke Limited software and website showcase"
            aria-describedby="showcase-caption">
            <source src="./media/showcase/tcl-build-showcase.mp4" type="video/mp4" />
            <track kind="captions" src="./media/showcase/tcl-build-showcase.vtt" srcLang="en" label="English" />
            Your browser does not support video. <a href="./media/showcase/tcl-build-showcase.mp4">Download the showcase</a> or read the transcript below.
          </video>
          <figcaption id="showcase-caption">34-second silent film with on-screen text. AI-assisted motion graphics illustrate our build process; website views show public project examples.</figcaption>
        </figure>
        <div className="showcase-projects">
          <article className="showcase-project">
            <a href="https://healthyconceptmedical.com/" target="_blank" rel="noopener noreferrer" aria-label="Visit Healthy Concept Medical Centre website, opens in a new tab">
              <img src="./media/showcase/healthy-website.webp" alt="Healthy Concept Medical Centre website with a green and cream layout and appointment enquiry links" width="960" height="606" loading="lazy" decoding="async" />
              <div><span className="kicker">Healthcare website</span><h3>Healthy Concept Medical Centre</h3><p>Clear service information, a community health hub and a simple route to appointment enquiries.</p><span className="showcase-link">Explore the live website <ArrowRight size={18} /></span></div>
            </a>
          </article>
          <article className="showcase-project">
            <a href="https://www.gordoncolegal.com/" target="_blank" rel="noopener noreferrer" aria-label="Visit Gordon and Co Legal Services website, opens in a new tab">
              <img src="./media/showcase/gordon-website.webp" alt="Gordon and Co Legal Services website with a navy and cream layout and family law service information" width="960" height="606" loading="lazy" decoding="async" />
              <div><span className="kicker">Professional services website</span><h3>Gordon &amp; Co Legal Services</h3><p>A professional digital presence with clear practice areas, useful resources and straightforward contact options.</p><span className="showcase-link">Explore the live website <ArrowRight size={18} /></span></div>
            </a>
          </article>
        </div>
        <details className="showcase-transcript"><summary>Read the video transcript</summary>
          <p>Thueman Coke Limited turns ideas into working technology: software, websites and connected business systems. Our illustrated process moves through discovery, design, build and verification. TEC EPR connects clinic workflows with installation and licensing. Our website examples include Healthy Concept Medical Centre and Gordon &amp; Co Legal Services. We build custom software, websites and client portals for businesses across the UK, Europe, USA and Caribbean. Start your project at www.thuemancokelimited.com.</p>
        </details>
        <div className="showcase-actions"><a className="btn" href="#contact">Let’s build your website or software <ArrowRight size={18} /></a><a className="showcase-software" href="./software.html">Explore TEC EPR <ArrowRight size={18} /></a><a className="btn security-portal-link" href="https://clients.thuemancokelimited.com/">Sign in / Sign up — Security Portal</a></div>
      </div>
    </section>
  );
}

function Services() {
  return (
    <section className="section" id="services">
      <div className="container">
        <div className="section-heading">
          <div><span className="kicker">Technology solutions</span><h2>One technology partner. End-to-end capability.</h2></div>
          <p>We bridge strategy, engineering, infrastructure and operations so technology becomes a business advantage rather than a collection of disconnected systems.</p>
        </div>
        <div className="service-grid">
          {services.map(({ icon: Icon, title, text, tags }) => (
            <article className="service-card" key={title}>
              <div className="service-icon"><Icon /></div>
              <h3>{title}</h3>
              <p>{text}</p>
              <div className="tags">{tags.map((tag) => <span key={tag}>{tag}</span>)}</div>
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}

function Expertise() {
  const [challenge, setChallenge] = useState("Modernise operations");
  const recommendations = useMemo(() => solutionMap[challenge], [challenge]);

  return (
    <section className="section section-dark" id="expertise">
      <div className="container expertise-grid">
        <div>
          <span className="kicker">Solution finder</span>
          <h2>Start with the business problem, not the product.</h2>
          <p className="large-copy">Select the outcome you need and see the technology capabilities we would normally combine.</p>
          <div className="challenge-buttons">
            {Object.keys(solutionMap).map((item) => (
              <button key={item} className={challenge === item ? "active" : ""} onClick={() => setChallenge(item)}>
                {item}<ChevronRight size={17} />
              </button>
            ))}
          </div>
        </div>

        <div className="recommendation-card">
          <span className="mini-label">Recommended capability mix</span>
          <h3>{challenge}</h3>
          <div className="recommendations">
            {recommendations.map((item) => (
              <div key={item}><CircleCheckBig size={20} /><span>{item}</span></div>
            ))}
          </div>
          <p>Every engagement is scoped around risk, budget, existing systems, internal capability and measurable outcomes.</p>
          <a href="#contact">Request a technology assessment <ArrowRight size={18} /></a>
        </div>
      </div>
    </section>
  );
}

function About() {
  return (
    <section className="section" id="about">
      <div className="container about-grid">
        <div className="about-photo">
          <div className="photo-overlay">
            <img src="./images/thueman-coke-logo.png" alt="Thueman Coke Limited technology identity" />
          </div>
        </div>
        <div className="about-copy">
          <span className="kicker">Founder-led expertise</span>
          <h2>More than technology implementation.</h2>
          <p className="large-copy">
            Thueman Coke Limited was established in 2023, backed by more than 35 years of technology,
            management and international business experience.
          </p>
          <p>
            The founder’s experience spans platform and data design, websites, networks, server environments,
            data centres, healthcare technology, operational leadership and the application of AI to modern
            business systems.
          </p>
          <p>
            That background includes work associated with complex organisations and sectors across the UK,
            Europe, USA and Caribbean, alongside leadership and technology-partner roles supporting private
            businesses, healthcare services and charitable programmes.
          </p>
          <div className="bullet-grid">
            <span><CheckCircle2 /> Enterprise architecture</span>
            <span><CheckCircle2 /> AI-enabled applications</span>
            <span><CheckCircle2 /> Healthcare technology</span>
            <span><CheckCircle2 /> Business leadership</span>
            <span><CheckCircle2 /> Infrastructure engineering</span>
            <span><CheckCircle2 /> International delivery</span>
          </div>
        </div>
      </div>
    </section>
  );
}

function Sectors() {
  return (
    <section className="section sectors-section">
      <div className="container">
        <span className="kicker">Sector reach</span>
        <h2>Technology that adapts to the organisation.</h2>
        <div className="sector-grid">
          {sectors.map((sector, i) => (
            <div className="sector" key={sector}>
              <span>{String(i + 1).padStart(2, "0")}</span>
              <strong>{sector}</strong>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

function Approach() {
  const steps = [
    ["01", "Discover", "Understand objectives, users, operations, technology estate, constraints and risk."],
    ["02", "Architect", "Design the right solution, data model, security controls and delivery roadmap."],
    ["03", "Build & integrate", "Develop, configure, migrate and connect systems with clear testing gates."],
    ["04", "Launch & support", "Deploy safely, document the platform, train users and improve continuously."],
  ];

  return (
    <section className="section approach" id="approach">
      <div className="container">
        <div className="section-heading">
          <div><span className="kicker">Delivery approach</span><h2>From idea to dependable operation.</h2></div>
          <p>Our delivery model keeps business value, security, maintainability and adoption visible throughout the project.</p>
        </div>
        <div className="steps">
          {steps.map(([n, title, text]) => (
            <article key={n}><span>{n}</span><h3>{title}</h3><p>{text}</p></article>
          ))}
        </div>
      </div>
    </section>
  );
}

function Contact() {
  const [state, setState] = useState({ status: "idle", message: "" });
  const serviceRef = useRef(null);
  const messageRef = useRef(null);

  useEffect(() => {
    function prefill(e) {
      const { service, message } = e.detail || {};
      if (serviceRef.current && service) serviceRef.current.value = service;
      if (messageRef.current && message) messageRef.current.value = message;
      setTimeout(() => messageRef.current?.focus({ preventScroll: true }), 500);
    }
    window.addEventListener("tcl-prefill-enquiry", prefill);
    return () => window.removeEventListener("tcl-prefill-enquiry", prefill);
  }, []);

  async function submit(e) {
    e.preventDefault();

    const form = e.currentTarget;
    const formData = new FormData(form);

    const payload = {
      name: String(formData.get("name") || "").trim(),
      email: String(formData.get("email") || "").trim(),
      organisation: String(formData.get("organisation") || "").trim() || null,
      service: String(formData.get("service") || "").trim() || null,
      message: String(formData.get("message") || "").trim(),
      consent: formData.get("consent") === "true",
      website: String(formData.get("website") || "").trim() || null,
    };

    setState({ status: "loading", message: "Sending…" });

    try {
      const response = await fetch(`${API_URL}/api/contact`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      const result = await response.json().catch(() => ({}));

      if (!response.ok) {
        let errorMessage = "Unable to submit your enquiry.";

        if (Array.isArray(result.detail)) {
          errorMessage = result.detail.map((item) => item.msg).join(" ");
        } else if (typeof result.detail === "string") {
          errorMessage = result.detail;
        }

        throw new Error(errorMessage);
      }

      form.reset();
      setState({
        status: "success",
        message: "Thank you. Your enquiry has been received. We will review it and contact you shortly.",
      });
    } catch (error) {
      setState({
        status: "error",
        message: error.message || "Something went wrong. Please try again.",
      });
    }
}

  return (
    <section className="section contact-section" id="contact">
      <div className="container contact-grid">
        <div>
          <span className="kicker">Start a conversation</span>
          <h2>What should technology do better for your organisation?</h2>
          <p className="large-copy">Tell us what you are trying to achieve. We will use the first discussion to identify the most practical next step.</p>
          <div className="contact-points">
            <span><Globe2 /> UK · Europe · USA · Caribbean</span>
            <span><Mail /> <a href="mailto:enquiries@thuemancokelimited.com">enquiries@thuemancokelimited.com</a></span>
            <span><Phone /> UK: <a href="tel:+447780388507">07780 388507</a></span>
            <span><MessageCircle /> UK WhatsApp: <a href="https://wa.me/447780388507" target="_blank" rel="noreferrer">Message us</a></span>
            <span><Phone /> Jamaica: <a href="tel:+18762914054">+1 876 291 4054</a></span>
            <span><MessageCircle /> Jamaica WhatsApp: <a href="https://wa.me/18762914054" target="_blank" rel="noreferrer">Message us</a></span>
            <span><MapPin /> Remote and on-site delivery by arrangement</span>
          </div>
        </div>

        <form className="contact-form" onSubmit={submit} noValidate={false}>
          <label className="hp-field" aria-hidden="true">Website<input name="website" tabIndex="-1" autoComplete="off" /></label>
          <div className="field-row">
            <label>Full name<input required minLength="2" maxLength="160" name="name" autoComplete="name" /></label>
            <label>Business email<input required type="email" name="email" autoComplete="email" /></label>
          </div>
          <label>Organisation<input name="organisation" maxLength="255" autoComplete="organization" /></label>
          <label>
            Area of interest
            <select name="service" defaultValue="" ref={serviceRef}>
              <option value="" disabled>Select an area</option>
              <option>Cyber defence & dark-web monitoring</option>
              <option>Free security assessment</option>
              {services.map((s) => <option key={s.title}>{s.title}</option>)}
              <option>Technology strategy / other</option>
            </select>
          </label>
          <label>What would you like to achieve?<textarea required minLength="10" maxLength="5000" name="message" rows="5" ref={messageRef} /></label>
          <label className="consent">
            <input required type="checkbox" name="consent" value="true" />
            <span>I consent to being contacted about this enquiry. See our <a href="./privacy.html">privacy notice</a>.</span>
          </label>
          <button className="btn" disabled={state.status === "loading"}>
            {state.status === "loading" ? "Sending…" : "Send enquiry"} <ArrowRight size={18} />
          </button>
          {state.message && <p className={`form-status ${state.status}`} role="status" aria-live="polite">{state.message}</p>}
        </form>
      </div>
    </section>
  );
}

function Footer() {
  return (
    <footer>
      <div className="container footer-grid">
        <div className="footer-brand">
          <img src="./images/thueman-coke-logo.png" alt="" />
          <div><strong>Thueman Coke Limited</strong><span>Technology solutions for a smarter tomorrow.</span></div>
        </div>
        <div>
          <strong>Capabilities</strong>
          <a href="#services">AI & applications</a>
          <a href="#services">Data & cloud</a>
          <a href="./cyber-security.html">Cyber security & dark-web monitoring</a>
          <a href="./software-development.html">Secure software development</a>
          <a href="#security-lab">Free Security Lab</a>
          <a href="#services">Healthcare technology</a>
        </div>
        <div>
          <strong>Company</strong>
          <a href="#about">About</a>
          <a href="#approach">Approach</a>
          <a href="#contact">Contact</a>
          <a href="./advertise.html">Advertise with us</a>
          <a href="./software.html">Enterprise software & TEC EPR</a>
          <a href="./privacy.html">Privacy</a>
          <a href="./terms.html">Terms of business</a>
          <a href="./accessibility.html">Accessibility</a>
          <a href="/.well-known/security.txt">Security disclosure</a>
          <button className="footer-link-button" type="button" onClick={() => window.dispatchEvent(new Event("tcl-open-cookie-settings"))}>Cookie settings</button>
          <a href="mailto:enquiries@thuemancokelimited.com">Email us</a>
          <a href="tel:+447780388507">UK: 07780 388507</a>
          <a href="https://wa.me/447780388507" target="_blank" rel="noreferrer">UK WhatsApp</a>
          <a href="tel:+18762914054">Jamaica: +1 876 291 4054</a>
          <a href="https://wa.me/18762914054" target="_blank" rel="noreferrer">Jamaica WhatsApp</a>
        </div>
      </div>
      <div className="container footer-bottom">
        <span>© {new Date().getFullYear()} Thueman Coke Limited. All rights reserved. Registered in England and Wales, company number 14690507. Registered office: 32 Vivian Gardens, Watford, WD19 4PG.</span>
        <span>People · Technology · Innovation · Global Impact</span>
      </div>
    </footer>
  );
}

export default function App() {
  return (
    <>
      <Navbar />
      <main>
        <Hero />
        <Credibility />
        <Showcase />
        <Services />
        <CyberDefence />
        <SecurityLab />
        <Expertise />
        <BuildOps />
        <About />
        <Sectors />
        <Approach />
        <TrustPanel />
        <Faq />
        <Contact />
      </main>
      <Footer />
      <CookieConsent />
    </>
  );
}
