import { photoSrc } from "../../api";
import { UserIcon } from "./icons";

// The user's photo if they set one, the outline person otherwise. The parent gives the circle and size.
export function Avatar({ url, size }: { url?: string; size: number }) {
  return url ? (
    <img className="avatar-img" src={photoSrc(url)} alt="" loading="lazy" />
  ) : (
    <UserIcon size={size} />
  );
}
