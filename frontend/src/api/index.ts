import type {
  Listing,
  ListingDetail,
  MyProfile,
  ProfileDraft,
  SellerProfile,
  Draft,
  Estimate,
  User,
  DataSource,
  Features,
  PhotoMatch,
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
// code: a machine-readable reason some answers carry (email_not_verified, token_expired…).
export class HttpError extends Error {
  constructor(
    readonly status: number,
    message: string,
    readonly code = "",
  ) {
    super(message);
    this.name = "HttpError";
  }
}
// Pydantic answers 422 with a list of English messages; name the field in Russian instead.
const FIELDS: Record<string, string> = {
  display_name: "Имя",
  city: "Город",
  about: "О себе",
  email: "Email",
  password: "Пароль",
  title: "Название",
  price: "Цена",
  description: "Описание",
};
function describe(detail: unknown) {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length) {
    const field = String(detail[0]?.loc?.at(-1) ?? "");
    if (FIELDS[field]) return `Проверьте поле «${FIELDS[field]}»`;
  }
  return "Не удалось выполнить запрос. Проверьте данные.";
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
    const body = await response.json().catch(() => null);
    // An expired or invalid token: forget it and send the user back to the login screen.
    if (response.status === 401 && token) session.expire();
    throw new HttpError(
      response.status,
      describe(body?.detail),
      body?.code ?? "",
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
  health: () =>
    request<{ status: string; data_source: DataSource; features?: Features }>(
      "health",
    ),
  // filter: the feed filters as strings, "" = not set (see search-filters/Filters.tsx).
  listings: (filter: Record<string, string>, offset: number) =>
    request<Listing[]>(
      "listings?" +
        new URLSearchParams({
          ...Object.fromEntries(Object.entries(filter).filter(([, v]) => v)),
          offset: String(offset),
        }),
    ),
  sellerListings: (ownerId: string, offset: number) =>
    request<Listing[]>(
      "listings?" +
        new URLSearchParams({ owner_id: ownerId, offset: String(offset) }),
    ),
  seller: (id: string) => request<SellerProfile>("sellers/" + id),
  me: () => request<MyProfile>("users/me"),
  updateProfile: (data: Partial<ProfileDraft>) =>
    request<MyProfile>("users/me", { ...post(data), method: "PATCH" }),
  create: (data: Draft & { price: number; photo_url?: string }) =>
    request<Listing>("listings", post(data)),
  uploadPhoto: (photo: Blob) => {
    const body = new FormData();
    body.append("file", photo, "photo.jpg");
    return request<{ photo_url: string }>("photos", { method: "POST", body });
  },
  searchByPhoto: (photo: Blob, signal: AbortSignal) => {
    const body = new FormData();
    body.append("file", photo, "photo.jpg");
    return request<PhotoMatch[]>("search/by-photo", {
      method: "POST",
      body,
      signal,
    });
  },
  listing: (id: string) => request<ListingDetail>("listings/" + id),
  remove: (id: string) => request<void>("listings/" + id, { method: "DELETE" }),
  estimate: (data: Draft & { price?: number }, signal: AbortSignal) =>
    request<Estimate>("estimate", { ...post(data), signal }),
  register: (email: string, password: string, display_name: string) =>
    request<User>("auth/register", post({ email, password, display_name })),
  verifyEmail: (token: string) =>
    request<{ access_token: string; user: User }>(
      "auth/verify-email",
      post({ token }),
    ),
  resendVerification: () =>
    request<{ sent: boolean }>("auth/resend-verification", post({})),
  login: (email: string, password: string) =>
    request<{ access_token: string; user: User }>(
      "auth/login",
      post({ email, password }),
    ),
};
