// A tiny router on the History API: four routes do not need a dependency.
// Paths are real URLs (/listings/<id>), so a page can be copied, reloaded and opened directly;
// on Vercel, vercel.json rewrites every path to index.html.
import { useEffect, useState, type MouseEvent } from "react";

const CHANGE = "app:navigate";

export function navigate(path: string, replace = false) {
  if (path === location.pathname + location.search) return;
  history[replace ? "replaceState" : "pushState"](null, "", path);
  window.dispatchEvent(new Event(CHANGE));
  window.scrollTo(0, 0);
}

export function usePath() {
  const [path, setPath] = useState(location.pathname);
  useEffect(() => {
    const update = () => setPath(location.pathname);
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
  | { name: "missing" };

export function match(path: string): Route {
  if (path === "/" || path === "") return { name: "feed" };
  if (path === "/new") return { name: "create" };
  if (path === "/login") return { name: "login" };
  if (path === "/profile/edit") return { name: "profile" };
  if (path === "/favorites") return { name: "favorites" };
  const seller = /^\/sellers\/([0-9a-fA-F-]{36})\/?$/.exec(path);
  if (seller) return { name: "seller", id: seller[1].toLowerCase() };
  const listing = /^\/listings\/([0-9a-fA-F-]{36})\/?$/.exec(path);
  if (listing) return { name: "listing", id: listing[1].toLowerCase() };
  return { name: "missing" };
}
