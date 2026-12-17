// A tiny router on the History API: four routes do not need a dependency.
// Paths are real URLs (/listings/<id>), so a page can be copied, reloaded and opened directly;
// on Vercel, vercel.json rewrites every path to index.html.
import { useEffect, useState, type MouseEvent } from "react";

const CHANGE = "app:navigate";

// scroll=false keeps the page where it is: a filter changes the feed, not the page.
export function navigate(path: string, replace = false, scroll = true) {
  if (path === location.pathname + location.search) return;
  history[replace ? "replaceState" : "pushState"](null, "", path);
  window.dispatchEvent(new Event(CHANGE));
  if (scroll) window.scrollTo(0, 0);
}

export function usePath() {
  return useLocation(() => location.pathname);
}

// The query string (?category=…&q=…): the feed keeps its filters there, so the browser's
// «back», a reload and a shared link all show the same feed.
export function useSearch() {
  return useLocation(() => location.search);
}

function useLocation(read: () => string) {
  const [path, setPath] = useState(read);
  useEffect(() => {
    const update = () => setPath(read());
    window.addEventListener("popstate", update);
    window.addEventListener(CHANGE, update);
    return () => {
      window.removeEventListener("popstate", update);
      window.removeEventListener(CHANGE, update);
    };
  }, []);
  return path;
}

// For <a href>: a plain click navigates inside the app; Ctrl/Cmd/middle click still opens a new tab.
export function linkTo(path: string) {
  return {
    href: path,
    onClick: (e: MouseEvent) => {
      if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey)
        return;
      e.preventDefault();
      navigate(path);
    },
  };
}

export type Route =
  | { name: "feed" }
  | { name: "create" }
  | { name: "login" }
  | { name: "listing"; id: string }
  | { name: "seller"; id: string }
  | { name: "profile" }
  | { name: "favorites" }
  | { name: "check-email" }
  | { name: "verify-email" }
  | { name: "missing" };

export function match(path: string): Route {
  if (path === "/" || path === "") return { name: "feed" };
  if (path === "/new") return { name: "create" };
  if (path === "/login") return { name: "login" };
  if (path === "/profile/edit") return { name: "profile" };
  if (path === "/favorites") return { name: "favorites" };
  if (path === "/check-email") return { name: "check-email" };
  if (path === "/verify-email") return { name: "verify-email" };
  const seller = /^\/sellers\/([0-9a-fA-F-]{36})\/?$/.exec(path);
  if (seller) return { name: "seller", id: seller[1].toLowerCase() };
  const listing = /^\/listings\/([0-9a-fA-F-]{36})\/?$/.exec(path);
  if (listing) return { name: "listing", id: listing[1].toLowerCase() };
  return { name: "missing" };
}
