import { Loader2, LogOut } from "lucide-react";
import { useState } from "react";
import { Modal } from "../components/Modal";

/** Asks before signing out, so a stray click on the top-bar icon doesn't end the session. */
export function SignOutDialog({
  email,
  onConfirm,
  onClose,
}: {
  email: string;
  onConfirm: () => Promise<void>;
  onClose: () => void;
}) {
  const [busy, setBusy] = useState(false);
  return (
    <Modal title="Sign out of RepoRecall?" onClose={busy ? () => {} : onClose} size="sm">
      <p className="mt-3 text-[15px] leading-relaxed text-muted">
        You're signed in as <b className="font-medium text-ink">{email}</b>. Signing out only affects
        this browser: your vault and your connected chatbots keep working.
      </p>
      <div className="mt-6 flex flex-col-reverse gap-2.5 sm:flex-row sm:justify-end">
        <button
          type="button"
          autoFocus
          onClick={onClose}
          disabled={busy}
          className="inline-flex h-10 items-center justify-center rounded-lg border border-line bg-surface px-4 text-sm font-semibold text-ink hover:bg-subtle"
        >
          Cancel
        </button>
        <button
          type="button"
          data-testid="confirm-sign-out"
          disabled={busy}
          onClick={() => {
            setBusy(true);
            void onConfirm().finally(() => setBusy(false));
          }}
          className="inline-flex h-10 items-center justify-center gap-2 rounded-lg bg-danger px-4 text-sm font-semibold text-surface shadow-sm hover:bg-danger/90 disabled:opacity-60"
        >
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <LogOut className="h-4 w-4" />}
          Sign out
        </button>
      </div>
    </Modal>
  );
}
