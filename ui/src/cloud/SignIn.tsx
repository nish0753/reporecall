import type { SupabaseClient } from "@supabase/supabase-js";
import { BrainCircuit, Loader2 } from "lucide-react";
import { useState, type FormEvent } from "react";

/** Email + password sign-in / sign-up (Supabase Auth). */
export function SignIn({ client }: { client: SupabaseClient }) {
  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setNotice(null);
    const creds = { email: email.trim(), password };
    if (mode === "signin") {
      const { error: err } = await client.auth.signInWithPassword(creds);
      if (err) setError(err.message);
    } else {
      const { data, error: err } = await client.auth.signUp({
        ...creds,
        options: { emailRedirectTo: window.location.origin },
      });
      if (err) setError(err.message);
      else if (!data.session) setNotice("Check your email to confirm your account, then sign in.");
    }
    setBusy(false);
  };

  const field =
    "mt-1 w-full rounded-md border border-line bg-surface px-3 py-2 text-sm text-ink outline-none focus:border-accent";

  return (
    <div className="flex h-full items-center justify-center bg-base px-4">
      <form onSubmit={submit} className="w-full max-w-sm rounded-xl border border-line bg-surface p-6 shadow-sm">
        <div className="mb-5 flex items-center gap-2 text-lg font-semibold tracking-tight">
          <BrainCircuit className="h-5 w-5 text-accent" /> RepoRecall
        </div>
        <h1 className="text-base font-semibold">{mode === "signin" ? "Sign in" : "Create an account"}</h1>
        <p className="mt-1 text-sm text-muted">Your revision vault, synced from your AI client.</p>
        <label className="mt-5 block text-sm font-medium">
          Email
          <input type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} className={field} />
        </label>
        <label className="mt-3 block text-sm font-medium">
          Password
          <input
            type="password"
            required
            minLength={8}
            autoComplete={mode === "signin" ? "current-password" : "new-password"}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className={field}
          />
        </label>
        {error && <p className="mt-3 text-sm text-danger">{error}</p>}
        {notice && <p className="mt-3 text-sm text-live">{notice}</p>}
        <button
          type="submit"
          disabled={busy}
          className="mt-5 inline-flex w-full items-center justify-center gap-2 rounded-md bg-accent px-3 py-2 text-sm font-medium text-white shadow-sm hover:bg-accent/90 disabled:opacity-60"
        >
          {busy && <Loader2 className="h-4 w-4 animate-spin" />}
          {mode === "signin" ? "Sign in" : "Sign up"}
        </button>
        <button
          type="button"
          onClick={() => {
            setMode(mode === "signin" ? "signup" : "signin");
            setError(null);
            setNotice(null);
          }}
          className="mt-3 w-full text-center text-sm text-muted hover:text-accent"
        >
          {mode === "signin" ? "No account? Sign up" : "Have an account? Sign in"}
        </button>
      </form>
    </div>
  );
}
