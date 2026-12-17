import { categoryLook } from "./categoryIcons";

// A listing without a photo gets a calm tinted placeholder with the category's icon.
export function ListingMedia({
  category,
  photo,
  alt,
  large = false,
}: {
  category: string;
  photo: string;
  alt: string;
  large?: boolean;
}) {
  const className = "listing-media" + (large ? " listing-media--large" : "");
  if (photo) {
    return (
      <div className={className}>
        <img src={photo} alt={alt} loading="lazy" />
      </div>
    );
  }
  const { icon: Icon, tint } = categoryLook(category);
  return (
    <div className={`${className} listing-media--${tint}`} aria-hidden="true">
      <Icon size={large ? 72 : 48} />
    </div>
  );
}
