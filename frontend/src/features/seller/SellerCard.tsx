import type { Seller } from "../../entities";
import { linkTo } from "../../shared/router";
import { onSiteSince } from "../../shared/since";
import { UserIcon } from "../../shared/ui/icons";

// The seller on a listing page: name, city and how long they are on the site, linked to their page.
export function SellerCard({
  seller,
  since,
}: {
  seller: Seller;
  since?: string;
}) {
  const details = [seller.city, since ? onSiteSince(since) : ""].filter(
    Boolean,
  );
  return (
    <a className="seller-card" {...linkTo(`/sellers/${seller.id}`)}>
      <span className="seller-card__avatar" aria-hidden="true">
        <UserIcon size={22} />
      </span>
      <span>
        <small>Продавец</small>
        <b>{seller.display_name}</b>
        {details.length > 0 && <small>{details.join(" · ")}</small>}
      </span>
    </a>
  );
}
