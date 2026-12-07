import {
  ArrowRight,
  BookOpen,
  BrainCircuit,
  Check,
  FileCode2,
  GitBranch,
  KeyRound,
  Layers,
  Lock,
  MessageSquareText,
  Network,
  PlugZap,
  Radio,
  ShieldCheck,
  Sparkles,
  Timer,
  UserRound,
  Workflow,
  type LucideIcon,
} from "lucide-react";
import type { ReactNode } from "react";
import { ThemeToggle } from "../components/ThemeToggle";

const REPO_URL = "https://github.com/nish0753/reporecall";

/** The front page for signed-out visitors. Every route to connecting an AI goes through sign-up. */
export function Landing({ onSignUp, onSignIn }: { onSignUp: () => void; onSignIn: () => void }) {
  const scrollTo = (id: string) => document.getElementById(id)?.scrollIntoView({ behavior: "smooth" });

  return (
    <div className="h-full overflow-y-auto bg-base text-ink" data-testid="landing">
      <Nav onSignUp={onSignUp} onSignIn={onSignIn} scrollTo={scrollTo} />
      <Hero onSignUp={onSignUp} scrollTo={scrollTo} />
      <HowItWorks onSignUp={onSignUp} />
      <Features />
      <Privacy />
      <Clients onSignUp={onSignUp} />
      <Faq />
      <FinalCta onSignUp={onSignUp} onSignIn={onSignIn} />
      <Footer />
    </div>
  );
}

// -- shared bits ----------------------------------------------------------------

const primaryBtn =
  "inline-flex h-11 items-center justify-center gap-2 rounded-xl bg-accent px-5 text-[15px] font-semibold text-on-accent shadow-sm transition hover:bg-accent/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent";
const secondaryBtn =
  "inline-flex h-11 items-center justify-center gap-2 rounded-xl border border-line bg-surface px-5 text-[15px] font-semibold text-ink shadow-sm transition hover:border-accent/60 hover:text-accent";

function Section({ id, eyebrow, title, intro, children }: {
  id: string;
  eyebrow: string;
  title: string;
  intro?: string;
  children: ReactNode;
}) {
  return (
    <section id={id} className="scroll-mt-20 px-5 py-16 sm:px-8 sm:py-24">
      <div className="mx-auto max-w-6xl">
        <p className="text-sm font-semibold uppercase tracking-wider text-accent">{eyebrow}</p>
        <h2 className="mt-2 max-w-2xl text-[1.75rem] font-semibold leading-tight tracking-tight sm:text-4xl">{title}</h2>
        {intro && <p className="mt-4 max-w-2xl text-[17px] leading-relaxed text-muted">{intro}</p>}
        <div className="mt-10 sm:mt-12">{children}</div>
      </div>
    </section>
  );
}

function IconTile({ icon: Icon }: { icon: LucideIcon }) {
  return (
    <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-accent/10 text-accent ring-1 ring-accent/15">
      <Icon className="h-5 w-5" />
    </span>
  );
}

// -- nav ----------------------------------------------------------------------

function Nav({ onSignUp, onSignIn, scrollTo }: {
  onSignUp: () => void;
  onSignIn: () => void;
  scrollTo: (id: string) => void;
}) {
  const links: [string, string][] = [
    ["how-it-works", "How it works"],
    ["features", "Features"],
    ["privacy", "Privacy"],
    ["faq", "FAQ"],
  ];
  return (
    <header className="sticky top-0 z-30 border-b border-line/70 bg-base/80 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-6xl items-center gap-2 px-4 sm:gap-3 sm:px-8">
        <div className="flex items-center gap-2.5 text-lg font-semibold tracking-tight">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-accent/20 to-accent/5 text-accent ring-1 ring-accent/15">
            <BrainCircuit className="h-5 w-5" />
          </span>
          RepoRecall
        </div>
        <nav className="ml-6 hidden items-center gap-1 md:flex" aria-label="Page sections">
          {links.map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => scrollTo(id)}
              className="rounded-lg px-3 py-2 text-[15px] text-muted transition-colors hover:bg-subtle hover:text-ink"
            >
              {label}
            </button>
          ))}
        </nav>
        <div className="flex-1" />
        <span className="hidden sm:contents">
          <ThemeToggle />
        </span>
        <button
          type="button"
          data-testid="landing-signin"
          onClick={onSignIn}
          className="inline-flex h-9 items-center rounded-lg px-2.5 text-[15px] font-medium text-ink transition-colors hover:bg-subtle sm:px-3"
        >
          Sign in
        </button>
        <button
          type="button"
          data-testid="landing-get-started"
          onClick={onSignUp}
          className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-accent px-3.5 text-sm font-semibold text-on-accent shadow-sm transition hover:bg-accent/90"
        >
          <span className="sm:hidden">Sign up</span>
          <span className="hidden sm:inline">Get started</span>
        </button>
      </div>
    </header>
  );
}

// -- hero ---------------------------------------------------------------------

function Hero({ onSignUp, scrollTo }: { onSignUp: () => void; scrollTo: (id: string) => void }) {
  return (
    <section className="relative overflow-hidden px-5 pb-16 pt-12 sm:px-8 sm:pb-24 sm:pt-20">
      <div
        aria-hidden
        className="pointer-events-none absolute -top-40 left-1/2 h-[480px] w-[900px] -translate-x-1/2 rounded-full bg-accent/10 blur-3xl"
      />
      <div className="relative mx-auto grid max-w-6xl items-center gap-12 lg:grid-cols-[1.05fr_1fr]">
        <div>
          <span className="inline-flex items-center gap-2 rounded-full border border-line bg-surface px-3 py-1 text-sm text-muted shadow-sm">
            <Sparkles className="h-4 w-4 text-accent" />
            Works inside the AI chatbot you already use
          </span>
          <h1 className="mt-5 text-[2.25rem] font-semibold leading-[1.1] tracking-tight sm:text-5xl lg:text-[3.4rem]">
            Understand any codebase. <span className="text-accent">Remember it</span> for the interview.
          </h1>
          <p className="mt-5 max-w-xl text-[17px] leading-relaxed text-muted sm:text-lg">
            Connect RepoRecall to your AI chatbot and point it at a GitHub repo. Your AI reads the
            real code and writes cheatsheets, step-by-step workflows, architecture diagrams and
            interview Q&amp;A into your private vault, ready for a five-minute revise.
          </p>
          <div className="mt-8 flex flex-col gap-3 sm:flex-row">
            <button type="button" onClick={onSignUp} className={primaryBtn} data-testid="hero-signup">
              Create your account <ArrowRight className="h-4 w-4" />
            </button>
            <button type="button" onClick={() => scrollTo("how-it-works")} className={secondaryBtn}>
              See how it works
            </button>
          </div>
          <ul className="mt-8 grid gap-2.5 text-[15px] text-muted sm:grid-cols-2">
            {[
              "No API key or extra AI bill",
              "Every note points at a real file:line",
              "Your vault is private to your account",
              "Revise on your phone before the interview",
            ].map((t) => (
              <li key={t} className="flex items-start gap-2">
                <Check className="mt-0.5 h-4 w-4 shrink-0 text-live" /> {t}
              </li>
            ))}
          </ul>
        </div>
        <HeroIllustration />
      </div>
    </section>
  );
}

/** An HTML/CSS picture of the flow: a chat on the left, the resulting vault page on the right. */
function HeroIllustration() {
  const calls: [string, string][] = [
    ["ingest_repo", "42 files · 318 symbols"],
    ["get_code_slice", "verified 14 references"],
    ["render_diagram_png", "hld.png"],
    ["save_document", "6 notes saved"],
  ];
  return (
    <div aria-hidden className="relative mx-auto w-full max-w-lg lg:max-w-none">
      <div className="rounded-2xl border border-line bg-surface p-4 pb-6 shadow-xl sm:p-5 sm:pb-8">
        <div className="flex items-center gap-1.5 pb-3">
          <span className="h-2.5 w-2.5 rounded-full bg-line" />
          <span className="h-2.5 w-2.5 rounded-full bg-line" />
          <span className="h-2.5 w-2.5 rounded-full bg-line" />
          <span className="ml-2 text-xs text-muted">Your AI chat</span>
        </div>
        <div className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-md bg-accent px-4 py-2.5 text-[15px] text-on-accent">
          Ingest github.com/you/payments-api and build my revision vault.
        </div>
        <div className="mt-3 space-y-1.5">
          {calls.map(([tool, result]) => (
            <div key={tool} className="flex items-center gap-2 rounded-lg bg-subtle px-3 py-2 text-[13px]">
              <Check className="h-3.5 w-3.5 shrink-0 text-live" />
              <span className="font-mono text-ink">{tool}</span>
              <span className="ml-auto truncate text-muted">{result}</span>
            </div>
          ))}
        </div>
        <p className="mt-3 text-[15px] leading-relaxed text-ink/90">
          Done. Your vault has a cheatsheet, the checkout and refund workflows, an architecture
          diagram and 20 interview questions.
        </p>
      </div>

      <div className="relative -mt-2 ml-6 rounded-2xl border border-line bg-surface p-4 shadow-xl sm:-mt-3 sm:ml-16 sm:p-5">
        <p className="flex items-center gap-1.5 text-xs text-muted">
          Projects <span className="opacity-50">›</span> payments-api <span className="opacity-50">›</span>
          <span className="font-medium text-ink">Checkout</span>
        </p>
        <ol className="mt-3 space-y-2.5">
          {[
            ["Validate the cart", "api/checkout.py:41"],
            ["Reserve stock", "services/inventory.py:88"],
            ["Charge the card", "services/payments.py:120"],
          ].map(([title, ref], i) => (
            <li key={title} className="flex items-start gap-3">
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-accent/12 text-xs font-semibold text-accent">
                {i + 1}
              </span>
              <div className="min-w-0">
                <p className="text-[15px] font-medium">{title}</p>
                <span className="mt-1 inline-block rounded-md border border-line bg-subtle px-1.5 py-0.5 font-mono text-[12px] text-muted">
                  {ref}
                </span>
              </div>
            </li>
          ))}
        </ol>
      </div>
    </div>
  );
}

// -- how it works ---------------------------------------------------------------

function HowItWorks({ onSignUp }: { onSignUp: () => void }) {
  const steps: { icon: LucideIcon; title: string; body: string }[] = [
    {
      icon: UserRound,
      title: "Create your account",
      body: "Sign up with your email. Your account owns a private vault for everything your AI writes.",
    },
    {
      icon: PlugZap,
      title: "Connect your AI chatbot",
      body: "Add RepoRecall as a custom connector using the server link from your account, then sign in once to approve it.",
    },
    {
      icon: GitBranch,
      title: "Ask it to study a repo",
      body: "RepoRecall clones the repo and parses the code into a map of files, functions and calls. Your AI uses that map, checks exact lines, and writes the notes.",
    },
    {
      icon: Timer,
      title: "Revise here",
      body: "Open your vault on any device: the cheatsheet, workflows with code references, diagrams and Q&A. 5-Min Revise shows just the essentials.",
    },
  ];
  return (
    <Section
      id="how-it-works"
      eyebrow="How it works"
      title="From a GitHub link to interview-ready notes in four steps"
      intro="RepoRecall gives your chatbot the tools to read a codebase precisely and a place to keep what it explains. You don't install anything to use the hosted version."
    >
      <ol className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
        {steps.map((s, i) => (
          <li key={s.title} className="relative rounded-2xl border border-line bg-surface p-6 shadow-sm">
            <div className="flex items-center justify-between">
              <IconTile icon={s.icon} />
              <span className="text-sm font-semibold text-muted">Step {i + 1}</span>
            </div>
            <h3 className="mt-5 text-lg font-semibold tracking-tight">{s.title}</h3>
            <p className="mt-2 text-[15px] leading-relaxed text-muted">{s.body}</p>
          </li>
        ))}
      </ol>
      <div className="mt-8 flex flex-wrap items-center gap-3 rounded-2xl border border-accent/25 bg-accent/5 p-5">
        <KeyRound className="h-5 w-5 text-accent" />
        <p className="flex-1 text-[15px] text-ink/90">
          Connecting a chatbot needs a RepoRecall account, so your notes always land in your own vault.
        </p>
        <button type="button" onClick={onSignUp} className={primaryBtn}>
          Create account to connect <ArrowRight className="h-4 w-4" />
        </button>
      </div>
    </Section>
  );
}

// -- features -----------------------------------------------------------------

function Features() {
  const items: { icon: LucideIcon; title: string; body: string }[] = [
    {
      icon: FileCode2,
      title: "Grounded in the real code",
      body: "Notes cite file:line references your AI checked against the exact commit. No guessing about what a function does.",
    },
    {
      icon: Workflow,
      title: "Step-by-step workflows",
      body: "Requests traced through the codebase, one numbered step at a time, each with a link to the source.",
    },
    {
      icon: Network,
      title: "Architecture diagrams",
      body: "High-level and sequence diagrams rendered to images and saved next to the notes they explain.",
    },
    {
      icon: MessageSquareText,
      title: "Interview Q&A and cross-questions",
      body: "Practice questions with hidden answers, plus a running log of follow-up questions from your sessions.",
    },
    {
      icon: UserRound,
      title: "Resume prep",
      body: "Share your resume in chat to get a project recall map and the questions an interviewer is likely to ask. Nothing is saved without your OK.",
    },
    {
      icon: BookOpen,
      title: "Handbooks and notes",
      body: "Ask for a study guide on any topic, or save a useful discussion as a dated note. Keep files and pages too.",
    },
    {
      icon: Radio,
      title: "Live as your AI writes",
      body: "The vault updates in real time while your chatbot works, with new answers marked as just added.",
    },
    {
      icon: Layers,
      title: "Everything in one vault",
      body: "Projects, resume, handbooks and notes, searchable, in light or dark mode, on desktop or phone.",
    },
  ];
  return (
    <Section
      id="features"
      eyebrow="Features"
      title="Everything you need to explain a codebase with confidence"
    >
      <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
        {items.map((f) => (
          <div key={f.title} className="rounded-2xl border border-line bg-surface p-6 shadow-sm transition hover:-translate-y-0.5 hover:shadow-md">
            <IconTile icon={f.icon} />
            <h3 className="mt-5 text-[17px] font-semibold tracking-tight">{f.title}</h3>
            <p className="mt-2 text-[15px] leading-relaxed text-muted">{f.body}</p>
          </div>
        ))}
      </div>
    </Section>
  );
}

// -- privacy ------------------------------------------------------------------

function Privacy() {
  const points: { icon: LucideIcon; title: string; body: string }[] = [
    {
      icon: Sparkles,
      title: "Your chatbot is the only AI",
      body: "RepoRecall's tools are deterministic: cloning, parsing, saving. It never calls an AI service of its own, so there's no second AI bill and no extra place your code is sent.",
    },
    {
      icon: Lock,
      title: "A vault only you can read",
      body: "Each account's notes and files are isolated in the database. Connected chatbots act as you, and you can disconnect any of them at any time.",
    },
    {
      icon: ShieldCheck,
      title: "Careful by default",
      body: "The hosted version reads public GitHub repos only, and resume notes are saved only when you agree. Private repos work with the self-hosted version.",
    },
  ];
  return (
    <section id="privacy" className="scroll-mt-20 px-5 py-16 sm:px-8 sm:py-24">
      <div className="mx-auto max-w-6xl rounded-3xl border border-line bg-surface p-6 shadow-sm sm:p-12">
        <p className="text-sm font-semibold uppercase tracking-wider text-accent">Privacy</p>
        <h2 className="mt-2 max-w-2xl text-[1.75rem] font-semibold leading-tight tracking-tight sm:text-4xl">
          Built so your code and notes stay yours
        </h2>
        <div className="mt-10 grid gap-8 md:grid-cols-3">
          {points.map((p) => (
            <div key={p.title}>
              <IconTile icon={p.icon} />
              <h3 className="mt-4 text-[17px] font-semibold tracking-tight">{p.title}</h3>
              <p className="mt-2 text-[15px] leading-relaxed text-muted">{p.body}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

// -- supported clients --------------------------------------------------------

function Clients({ onSignUp }: { onSignUp: () => void }) {
  const clients: [string, string][] = [
    ["Claude", "claude.ai and Claude Desktop, as a custom connector"],
    ["ChatGPT", "developer-mode connectors"],
    ["Claude Code", "one command in your terminal"],
    ["Gemini CLI", "one line in its settings file"],
    ["Cursor and others", "any client that supports remote MCP servers"],
  ];
  return (
    <Section
      id="clients"
      eyebrow="Works with"
      title="Bring the chatbot you already use"
      intro="RepoRecall speaks MCP, the open standard chatbots use to connect to tools. After you sign up, the Connect AI screen gives you the exact steps for each one."
    >
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        {clients.map(([name, how]) => (
          <div key={name} className="rounded-2xl border border-line bg-surface p-5 shadow-sm">
            <p className="text-[17px] font-semibold">{name}</p>
            <p className="mt-1 text-sm leading-relaxed text-muted">{how}</p>
          </div>
        ))}
      </div>
      <button type="button" onClick={onSignUp} className={`${secondaryBtn} mt-8`}>
        <PlugZap className="h-4 w-4" /> Sign up to get your connection link
      </button>
    </Section>
  );
}

// -- FAQ ----------------------------------------------------------------------

function Faq() {
  const qa: [string, string][] = [
    [
      "Do I need an API key?",
      "No. You use the chatbot you already have. RepoRecall only provides tools and storage, so it never needs an AI key of its own.",
    ],
    [
      "Which repositories can it read?",
      "The hosted version reads public GitHub repositories. To study private repos, run RepoRecall on your own computer with a GitHub token; it's open source.",
    ],
    [
      "What exactly gets stored?",
      "Only what your AI saves through RepoRecall's tools: notes, diagrams, Q&A and files you ask it to keep, plus a code map of each repo. Your chat itself never reaches RepoRecall.",
    ],
    [
      "How does my chatbot get access?",
      "When you add the connector, your chatbot opens a RepoRecall sign-in page. Once you approve, it can read and write your vault only. You can disconnect it from the Connect AI screen.",
    ],
    [
      "Can I use it on my phone?",
      "Yes. The vault works on phones and tablets, so you can revise anywhere. Connecting a chatbot is easiest from a computer.",
    ],
  ];
  return (
    <Section id="faq" eyebrow="FAQ" title="Questions people ask first">
      <div className="mx-auto max-w-3xl divide-y divide-line overflow-hidden rounded-2xl border border-line bg-surface shadow-sm">
        {qa.map(([q, a]) => (
          <details key={q} className="group px-6 py-5">
            <summary className="flex cursor-pointer list-none items-center justify-between gap-4 text-[17px] font-semibold">
              {q}
              <span className="text-xl leading-none text-muted transition-transform group-open:rotate-45">+</span>
            </summary>
            <p className="mt-3 text-[15px] leading-relaxed text-muted">{a}</p>
          </details>
        ))}
      </div>
    </Section>
  );
}

// -- final CTA + footer -------------------------------------------------------

function FinalCta({ onSignUp, onSignIn }: { onSignUp: () => void; onSignIn: () => void }) {
  return (
    <section className="px-5 pb-16 sm:px-8 sm:pb-24">
      <div className="relative mx-auto max-w-6xl overflow-hidden rounded-3xl bg-ink px-6 py-12 text-center text-surface shadow-xl sm:px-12 sm:py-16">
        <div aria-hidden className="pointer-events-none absolute -bottom-24 left-1/2 h-64 w-[640px] -translate-x-1/2 rounded-full bg-accent/40 blur-3xl" />
        <h2 className="relative text-[1.75rem] font-semibold leading-tight tracking-tight sm:text-4xl">
          Walk into your next interview knowing your code
        </h2>
        <p className="relative mx-auto mt-4 max-w-xl text-[17px] leading-relaxed text-surface/75">
          Create an account, connect your chatbot, and turn your first repo into revision notes.
        </p>
        <div className="relative mt-8 flex flex-col justify-center gap-3 sm:flex-row">
          <button type="button" onClick={onSignUp} className={primaryBtn}>
            Create your account <ArrowRight className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={onSignIn}
            className="inline-flex h-11 items-center justify-center rounded-xl border border-surface/25 px-5 text-[15px] font-semibold text-surface transition hover:bg-surface/10"
          >
            I already have an account
          </button>
        </div>
      </div>
    </section>
  );
}

function Footer() {
  return (
    <footer className="border-t border-line px-5 py-8 sm:px-8">
      <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-3 text-sm text-muted sm:flex-row">
        <span className="flex items-center gap-2">
          <BrainCircuit className="h-4 w-4 text-accent" /> RepoRecall · revision notes from real code
        </span>
        <a href={REPO_URL} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 hover:text-accent">
          <GitBranch className="h-4 w-4" /> Open source on GitHub
        </a>
      </div>
    </footer>
  );
}
