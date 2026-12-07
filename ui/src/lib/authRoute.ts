// Which screen a signed-out visitor sees, from the URL hash.

import { fromHash } from "./vault";

export type AuthRoute = "landing" | "signin" | "signup";

export const SIGNIN_HASH = "#/signin";
export const SIGNUP_HASH = "#/signup";

export function authRoute(hash: string): AuthRoute {
  if (hash === SIGNUP_HASH) return "signup";
  if (hash === SIGNIN_HASH) return "signin";
  // A link into someone's vault: sign in first, then land on that document.
  return fromHash(hash) ? "signin" : "landing";
}

/** After signing in, drop auth-only hashes so the viewer picks its default document. */
export function isAuthHash(hash: string): boolean {
  return hash === SIGNIN_HASH || hash === SIGNUP_HASH;
}
