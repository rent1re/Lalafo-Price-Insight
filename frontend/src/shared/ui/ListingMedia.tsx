import type { ComponentType } from "react";
import { HeadphonesIcon, LaptopIcon, PhoneIcon } from "./icons";

// A listing without a photo gets a calm tinted placeholder with the category's icon.
const placeholders: Record<
  string,
  { icon: ComponentType<{ size?: number }>; tint: string }
> = {
  Смартфоны: { icon: PhoneIcon, tint: "phones" },
  Ноутбуки: { icon: LaptopIcon, tint: "laptops" },
  Наушники: { icon: HeadphonesIcon, tint: "headphones" },
};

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
  const { icon: Icon, tint } = placeholders[category] ?? {
    icon: PhoneIcon,
    tint: "other",
  };
  return (
    <div className={`${className} listing-media--${tint}`} aria-hidden="true">
      <Icon size={large ? 72 : 48} />
    </div>
  );
}
