import type { SupabaseClient } from "@supabase/supabase-js";
import { ArrowLeft, BrainCircuit, Loader2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { ThemeToggle } from "../components/ThemeToggle";

type Mode = "signin" | "signup" | "verify";

interface SignInProps {
  client: SupabaseClient;
  /** isNew: the account was just created (the caller opens Connect AI next). */
  onSignedIn: (isNew: boolean) => void;
  initialMode?: "signin" | "signup";
  /** Keep the URL in step when the user switches between sign-in and sign-up. */
  onModeChange?: (mode: "signin" | "signup") => void;
  onBack?: () => void;
}

/** Email + password sign-in / sign-up with Supabase Auth; new accounts confirm a 6-digit code. */
export function SignIn({ client, onSignedIn, initialMode = "signup", onModeChange, onBack }: SignInProps) {
  const [mode, setMode] = useState<Mode>(initialMode);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const address = email.trim();
    try {
      if (mode === "signin") {
        const { error: err } = await client.auth.signInWithPassword({ email: address, password });
        if (err) setError(err.message);
        else onSignedIn(false);
      } else if (mode === "signup") {
        const { data, error: err } = await client.auth.signUp({ email: address, password });
        if (err) setError(err.message);
        else if (data.user && data.user.identities?.length === 0)
          // Supabase answers an already-registered email with a stand-in user and no code.
          setError("An account with this email already exists. Sign in instead.");
        else if (!data.session) setMode("verify");
        else onSignedIn(true);
      } else {
        const { error: err } = await client.auth.verifyOtp({ email: address, token: code.trim(), type: "email" });
        if (err) setError(err.message);
        else onSignedIn(true);
      }
    } finally {
      setBusy(false);
    }
  };

  const field =
    "mt-1.5 h-11 w-full rounded-lg border border-line bg-base px-3.5 text-[15px] text-ink outline-none transition-colors placeholder:text-muted/70 focus:border-accent focus:bg-surface";
  const title = { signin: "Sign in", signup: "Create your account", verify: "Check your email" }[mode];
  const action = { signin: "Sign in", signup: "Create account", verify: "Verify" }[mode];

  return (
    <div className="relative flex h-full flex-col items-center justify-center overflow-auto bg-base px-4 py-10">
      {onBack && (
        <button
          type="button"
          onClick={onBack}
          data-testid="signin-back"
          className="absolute left-4 top-4 inline-flex h-9 items-center gap-1.5 rounded-lg px-2.5 text-sm text-muted transition-colors hover:bg-subtle hover:text-ink"
        >
          <ArrowLeft className="h-4 w-4" /> Home
        </button>
      )}
      <ThemeToggle className="absolute right-4 top-4" />
      <div className="mb-6 flex flex-col items-center text-center">
        <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-accent/12 text-accent">
          <BrainCircuit className="h-6 w-6" />
        </span>
        <p className="mt-3 text-2xl font-semibold tracking-tight">RepoRecall</p>
        <p className="mt-1 max-w-xs text-[15px] text-muted">
          Your AI explains your code. RepoRecall keeps it, ready to revise.
        </p>
      </div>
      <form onSubmit={submit} className="w-full max-w-md rounded-2xl border border-line bg-surface p-6 shadow-sm sm:p-8">
        <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
        {mode === "verify" ? (
          <>
            <p className="mt-1.5 text-[15px] text-muted">
              We sent a 6-digit code to <b className="text-ink">{email.trim()}</b>.
            </p>
            <label className="mt-6 block text-sm font-medium">
              Verification code
              <input
                required
                inputMode="numeric"
                pattern="[0-9]{6}"
                maxLength={6}
                autoComplete="one-time-code"
                value={code}
                onChange={(e) => setCode(e.target.value)}
                className={field}
              />
            </label>
          </>
        ) : (
          <>
            <p className="mt-1.5 text-[15px] text-muted">
              {mode === "signup"
                ? "Your AI chatbot connects to this account. You'll get the connection steps right after."
                : "Welcome back. Your vault and connected chatbots are waiting."}
            </p>
            <label className="mt-6 block text-sm font-medium">
              Email
              <input
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className={field}
              />
            </label>
            <label className="mt-4 block text-sm font-medium">
              Password
              <input
                type="password"
                required
                minLength={6}
                autoComplete={mode === "signin" ? "current-password" : "new-password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className={field}
              />
            </label>
          </>
        )}
        {error && <p role="alert" className="mt-4 rounded-lg bg-danger/10 px-3.5 py-2.5 text-sm text-danger">{error}</p>}
        <button
          type="submit"
          disabled={busy}
          className="mt-6 inline-flex h-11 w-full items-center justify-center gap-2 rounded-lg bg-accent px-4 text-[15px] font-semibold text-on-accent shadow-sm transition-colors hover:bg-accent/90 disabled:opacity-60"
        >
          {busy && <Loader2 className="h-4 w-4 animate-spin" />}
          {action}
        </button>
        <button
          type="button"
          onClick={() => {
            const next = mode === "signin" ? "signup" : "signin";
            setMode(next);
            onModeChange?.(next);
            setError(null);
          }}
          className="mt-4 w-full text-center text-sm text-muted transition-colors hover:text-accent"
        >
          {mode === "signin" ? "No account? Create one" : "Have an account? Sign in"}
        </button>
      </form>
    </div>
  );
}
