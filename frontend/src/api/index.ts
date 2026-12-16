import type {
  Listing,
  ListingDetail,
  Draft,
  Estimate,
  Label,
  User,
  DataSource,
} from "../entities";
import { session } from "../shared/session";

// Empty in development: Vite proxies /api. In production, the backend URL without a trailing slash.
const base = (import.meta.env.VITE_API_URL ?? "").replace(/\/+$/, "");
export const photoSrc = (path: string) => (path ? `${base}${path}` : "");
// fetch rejects without a response: the server is asleep (Render free plan),
// unreachable, or the browser blocked it (CORS). The browser itself only says «Failed to fetch».
export class NetworkError extends Error {
  constructor() {
    super("Сервер просыпается, подождите минуту и попробуйте снова");
    this.name = "NetworkError";
  }
}
// An HTTP error with its status, so pages can tell «not found» from other failures.
export class HttpError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "HttpError";
  }
}
async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = session.get()?.token;
  const headers = new Headers(init.headers);
  if (token) headers.set("Authorization", "Bearer " + token);
  let response: Response;
  try {
    response = await fetch(`${base}/api/` + path, { ...init, headers });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new NetworkError();
  }
  if (!response.ok) {
    const detail = (await response.json().catch(() => null))?.detail;
    // An expired or invalid token: forget it and send the user back to the login screen.
    if (response.status === 401 && token) session.expire();
    throw new HttpError(
      response.status,
      typeof detail === "string"
        ? detail
        : "Не удалось выполнить запрос. Проверьте данные.",
    );
  }
  return response.status === 204 ? (undefined as T) : response.json();
}
const post = (data: unknown) => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(data),
});
export const api = {
  categories: () => request<string[]>("categories"),
  health: () => request<{ status: string; data_source: DataSource }>("health"),
  listings: (q: string, category: string, label: Label | "", offset: number) =>
    request<Listing[]>(
      "listings?" +
        new URLSearchParams({
          q,
          category,
          offset: String(offset),
          ...(label && { label }),
        }),
    ),
  create: (data: Draft & { price: number; photo_url?: string }) =>
    request<Listing>("listings", post(data)),
  uploadPhoto: (photo: Blob) => {
    const body = new FormData();
    body.append("file", photo, "photo.jpg");
    return request<{ photo_url: string }>("photos", { method: "POST", body });
  },
  listing: (id: string) => request<ListingDetail>("listings/" + id),
  remove: (id: string) => request<void>("listings/" + id, { method: "DELETE" }),
  estimate: (data: Draft & { price?: number }, signal: AbortSignal) =>
    request<Estimate>("estimate", { ...post(data), signal }),
  register: (email: string, password: string) =>
    request<User>("auth/register", post({ email, password })),
  login: (email: string, password: string) =>
    request<{ access_token: string; user: User }>(
      "auth/login",
      post({ email, password }),
    ),
};
