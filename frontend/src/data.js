import {
  BrainCircuit,
  Blocks,
  Database,
  CloudCog,
  Network,
  ShieldCheck,
  HeartPulse,
  Globe2,
  Megaphone,
} from "lucide-react";

export const services = [
  {
    icon: BrainCircuit,
    title: "AI & Intelligent Automation",
    text: "AI-led workflow automation, assistants, decision support, retrieval systems and responsible enterprise AI integration.",
    tags: ["AI strategy", "Automation", "LLM platforms"],
  },
  {
    icon: Blocks,
    title: "Applications & Digital Platforms",
    text: "Custom business applications, client portals, operational platforms, APIs and secure workflow systems built around your organisation.",
    tags: ["Web apps", "APIs", "Portals"],
  },
  {
    icon: Database,
    title: "Data Architecture & Engineering",
    text: "Data models, databases, integration, reporting, migration and analytics foundations that turn information into usable business intelligence.",
    tags: ["PostgreSQL", "Data models", "BI"],
  },
  {
    icon: CloudCog,
    title: "Cloud, Server & Data Centre",
    text: "Architecture, migration, server platforms, virtualisation, cloud services, resilience, backup and infrastructure modernisation.",
    tags: ["Cloud", "Servers", "Resilience"],
  },
  {
    icon: Network,
    title: "Networks & Connectivity",
    text: "Secure LAN/WAN, Wi-Fi, VPN, multi-site connectivity, infrastructure design, monitoring and performance engineering.",
    tags: ["LAN/WAN", "Wi-Fi", "VPN"],
  },
  {
    icon: ShieldCheck,
    title: "Cybersecurity & Governance",
    text: "Security baselines, identity, hardening, risk reviews, business continuity, data protection and practical security improvement programmes.",
    tags: ["Security", "Identity", "Risk"],
  },
  {
    icon: HeartPulse,
    title: "Healthcare Technology",
    text: "Digital health platforms, clinic systems, EPR/LIMS integration, diagnostics workflows, healthcare operations and technology-enabled service design.",
    tags: ["Digital health", "EPR/LIMS", "Diagnostics"],
  },
  {
    icon: Globe2,
    title: "Websites & Digital Experience",
    text: "Modern business websites, secure hosting, online services, search optimisation, analytics and long-term digital management.",
    tags: ["Web", "SEO", "UX"],
  },
  {
    icon: Megaphone,
    title: "Business Promotion & Digital Advertising",
    text: "Campaign planning, sponsored business features, landing pages, lead-generation support and managed digital promotion for organisations that want greater visibility.",
    tags: ["Promotion", "Campaigns", "Lead generation"],
  },
];

export const sectors = [
  "Healthcare & Life Sciences",
  "Professional Services",
  "Hotels & Hospitality",
  "Charities & NGOs",
  "Schools & Education",
  "Public Sector",
  "SMEs & Growing Businesses",
  "International Projects",
];

export const solutionMap = {
  "Modernise operations": [
    "Custom applications and workflow platforms",
    "AI automation and intelligent assistants",
    "Cloud and infrastructure modernisation",
  ],
  "Improve data": [
    "Data architecture and PostgreSQL platforms",
    "System integration and API design",
    "Analytics and decision-support foundations",
  ],
  "Strengthen security": [
    "Cybersecurity baseline and risk review",
    "Identity and access hardening",
    "Backup, resilience and business continuity",
  ],
  "Transform healthcare": [
    "Digital health platform design",
    "EPR/LIMS and diagnostics integration",
    "Clinic technology and operational workflow improvement",
  ],
};

export const defenceCycle = [
  {
    step: "Detect",
    title: "Dark-web & breach monitoring",
    text: "Continuous watch of breach dumps, credential combo lists, info-stealer logs, paste sites and ransomware leak sites for your domains, staff accounts and brand.",
    points: ["Leaked staff credentials", "Info-stealer & combo lists", "Ransomware leak-site watch"],
  },
  {
    step: "Discover",
    title: "Attack-surface & threat scanning",
    text: "We map what attackers can see: forgotten subdomains, exposed services, weak TLS, missing security headers, open cloud storage and unpatched software matched against known-exploited vulnerability lists.",
    points: ["External attack-surface map", "Known-exploited CVE watch", "Email spoofing exposure"],
  },
  {
    step: "Deter",
    title: "Hardening that makes you a hard target",
    text: "Attackers move on to easier victims. We enforce MFA, DMARC, least-privilege access, secure configuration baselines and lookalike-domain monitoring with takedown coordination.",
    points: ["MFA & identity hardening", "DMARC / SPF / DKIM enforcement", "Lookalike domain takedowns"],
  },
  {
    step: "Defend & recover",
    title: "Incident readiness and response",
    text: "Tested backups, response playbooks, tabletop exercises and rapid triage, so a security event becomes a managed incident rather than a business crisis.",
    points: ["Immutable backup strategy", "Response playbooks & drills", "Rapid incident triage"],
  },
];

export const frameworks = [
  "UK NCSC Cyber Essentials",
  "ISO/IEC 27001",
  "NIST Cybersecurity Framework 2.0",
  "OWASP Top 10 & ASVS",
  "UK GDPR & Data Protection Act 2018",
  "Jamaica Data Protection Act 2020",
  "CIS Critical Security Controls",
  "NHS DSP Toolkit (healthcare)",
];

export const pipeline = [
  ["Plan", "Threat modelling and abuse cases are written alongside user stories, so security is designed in from day one."],
  ["Code", "Peer-reviewed changes, OWASP secure-coding standards, typed validation of every input and no secrets in source control."],
  ["Build", "Automated static analysis (CodeQL), dependency vulnerability scanning and secret scanning on every change."],
  ["Test", "Automated tests, rate-limit and authorisation checks, security-header verification and pre-release penetration testing."],
  ["Release", "Repeatable CI/CD deployments with least-privilege tokens, protected branches and instant rollback."],
  ["Operate", "Monitoring, rate limiting, patching SLAs, tested backups and weekly dependency updates."],
];

export const showcase = [
  {
    title: "Sales pipeline & proposal engine",
    type: "Internal platform · built by TCL",
    text: "A CRM that tracks leads across currencies, forecasts weighted revenue, generates versioned proposals and exports print-ready PDFs.",
    stack: ["FastAPI", "PostgreSQL", "Railway"],
    security: ["Key-protected API with brute-force lockout", "Strict input validation", "Never indexed by search engines"],
  },
  {
    title: "Legal practice client & staff portal",
    type: "Professional services · UK",
    text: "A secure portal for a law firm: client self-registration, staff dashboards, document handling, diary and integrations with practice-management and Google services.",
    stack: ["Next.js", "Prisma", "PostgreSQL"],
    security: ["Role-based access for staff and clients", "Rate-limited sign-in and sign-up", "Forgery-protected OAuth connections"],
  },
  {
    title: "This website & Security Lab",
    type: "Live demonstration",
    text: "A pre-rendered, search-optimised site with working security tools that run safely in your browser or behind a hardened API.",
    stack: ["React", "Vite", "FastAPI"],
    security: ["Content-Security-Policy & HSTS", "SSRF-safe outbound scanner", "No third-party trackers or fonts"],
  },
];

export const siteControls = [
  "HTTPS everywhere with HSTS",
  "Strict Content-Security-Policy",
  "No third-party trackers, ads or font services",
  "Rate-limited, validated API",
  "Spam honeypot on every form",
  "CodeQL scanning on every change",
  "Weekly automated dependency updates",
  "Published security.txt disclosure policy",
];

export const faqs = [
  {
    q: "What cybersecurity services does Thueman Coke Limited provide?",
    a: "We provide security assessments, dark-web and breach monitoring, external attack-surface and vulnerability scanning, identity and email hardening (MFA, DMARC, SPF, DKIM), secure cloud and network design, backup and resilience planning, and incident readiness for organisations in the UK, Europe, USA and the Caribbean.",
  },
  {
    q: "How does dark-web monitoring protect my business?",
    a: "Most breaches start with stolen or reused passwords. We watch breach dumps, info-stealer logs, combo lists and ransomware leak sites for your domains and staff accounts, then help you reset exposed credentials, enforce MFA and close the gap before criminals use it.",
  },
  {
    q: "Do you build secure custom software?",
    a: "Yes. We design and build web applications, client portals, APIs, CRMs and data platforms using a DevSecOps process: threat modelling, peer review, automated code and dependency scanning, security testing and monitored, repeatable deployments.",
  },
  {
    q: "Can you help healthcare, legal and logistics organisations in Jamaica and the Caribbean?",
    a: "Yes. We support healthcare laboratories and clinics, law firms, logistics companies, hotels, schools and charities across Jamaica and the wider Caribbean, including alignment with the Jamaica Data Protection Act 2020.",
  },
  {
    q: "Are the Security Lab tools safe to use?",
    a: "Yes. The email-domain check reads public DNS records only. The password check hashes your password in your browser and sends only the first five characters of the hash, so the password never leaves your device. The website scan only reads the public response headers of the site you enter.",
  },
  {
    q: "How do I get started?",
    a: "Send an enquiry or message us on WhatsApp. The first discussion is used to understand your goals and risks and to agree the most practical next step, such as a security assessment or a discovery workshop.",
  },
];
