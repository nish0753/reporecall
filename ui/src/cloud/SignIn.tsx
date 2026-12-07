import type { InsForgeClient } from "@insforge/sdk";
import { BrainCircuit, Loader2 } from "lucide-react";
import { useState, type FormEvent } from "react";

type Mode = "signin" | "signup" | "verify";

/** Email + password sign-in / sign-up with InsForge auth; new accounts confirm a 6-digit code. */
export function SignIn({ client, onSignedIn }: { client: InsForgeClient; onSignedIn: () => void }) {
  const [mode, setMode] = useState<Mode>("signup");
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
        else onSignedIn();
      } else if (mode === "signup") {
        const { data, error: err } = await client.auth.signUp({ email: address, password });
        if (err) setError(err.message);
        else if (data?.requireEmailVerification) setMode("verify");
        else onSignedIn();
      } else {
        const { error: err } = await client.auth.verifyEmail({ email: address, otp: code.trim() });
        if (err) setError(err.message);
        else onSignedIn();
      }
    } finally {
      setBusy(false);
    }
  };

  const field =
    "mt-1 w-full rounded-md border border-line bg-surface px-3 py-2 text-sm text-ink outline-none focus:border-accent";
  const title = { signin: "Sign in", signup: "Create your account", verify: "Check your email" }[mode];
  const action = { signin: "Sign in", signup: "Create account", verify: "Verify" }[mode];

  return (
    <div className="flex h-full items-center justify-center bg-base px-4">
      <form onSubmit={submit} className="w-full max-w-sm rounded-xl border border-line bg-surface p-6 shadow-sm">
        <div className="mb-5 flex items-center gap-2 text-lg font-semibold tracking-tight">
          <BrainCircuit className="h-5 w-5 text-accent" /> RepoRecall
        </div>
        <h1 className="text-base font-semibold">{title}</h1>
        {mode === "verify" ? (
          <>
            <p className="mt-1 text-sm text-muted">
              We sent a 6-digit code to <b className="text-ink">{email.trim()}</b>.
            </p>
            <label className="mt-5 block text-sm font-medium">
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
            <p className="mt-1 text-sm text-muted">
              {mode === "signup"
                ? "Create an account first, then connect your AI chatbot to it."
                : "Your revision vault, written by your AI chatbot."}
            </p>
            <label className="mt-5 block text-sm font-medium">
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
            <label className="mt-3 block text-sm font-medium">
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
        {error && <p className="mt-3 text-sm text-danger">{error}</p>}
        <button
          type="submit"
          disabled={busy}
          className="mt-5 inline-flex w-full items-center justify-center gap-2 rounded-md bg-accent px-3 py-2 text-sm font-medium text-white shadow-sm hover:bg-accent/90 disabled:opacity-60"
        >
          {busy && <Loader2 className="h-4 w-4 animate-spin" />}
          {action}
        </button>
        <button
          type="button"
          onClick={() => {
            setMode(mode === "signin" ? "signup" : "signin");
            setError(null);
          }}
          className="mt-3 w-full text-center text-sm text-muted hover:text-accent"
        >
          {mode === "signin" ? "No account? Create one" : "Have an account? Sign in"}
        </button>
      </form>
    </div>
  );
}
