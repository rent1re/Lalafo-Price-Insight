import type { Listing, Draft, Estimate, Label } from "../entities";
// Empty in development: Vite proxies /api. In production, the backend URL without a trailing slash.
const base = (import.meta.env.VITE_API_URL ?? "").replace(/\/+$/, "");
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${base}/api/` + path, init);
  if (!response.ok) {
    const detail = (await response.json().catch(() => null))?.detail;
    throw new Error(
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
  create: (data: Draft & { price: number }) =>
    request<Listing>("listings", post(data)),
  remove: (id: string) => request<void>("listings/" + id, { method: "DELETE" }),
  estimate: (data: Draft & { price?: number }, signal: AbortSignal) =>
    request<Estimate>("estimate", { ...post(data), signal }),
};
