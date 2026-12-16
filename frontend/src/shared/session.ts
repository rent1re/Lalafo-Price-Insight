import type { User } from "../entities";

// Hackathon simplification: the token lives in localStorage, so any script on the page
// could read it. A production version would use an httpOnly cookie (see docs/api.md).
const KEY = "lalafo-price-insight.session";
export const SESSION_EXPIRED = "session-expired";

type Session = { token: string; user: User };

export const session = {
  get(): Session | null {
    try {
      return JSON.parse(localStorage.getItem(KEY) ?? "null");
    } catch {
      return null;
    }
  },
  set(value: Session) {
    localStorage.setItem(KEY, JSON.stringify(value));
  },
  clear() {
    localStorage.removeItem(KEY);
  },
  expire() {
    session.clear();
    window.dispatchEvent(new Event(SESSION_EXPIRED));
  },
};
