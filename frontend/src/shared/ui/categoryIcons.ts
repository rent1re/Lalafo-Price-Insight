import type { ComponentType } from "react";
import {
  BikeIcon,
  BoxIcon,
  GamepadIcon,
  HeadphonesIcon,
  LaptopIcon,
  PhoneIcon,
  StrollerIcon,
  TabletIcon,
  TireIcon,
  WatchIcon,
} from "./icons";

// One icon and placeholder tint per category; a category the list does not know gets a box.
// The categories themselves always come from GET /api/categories.
const known: Record<
  string,
  { icon: ComponentType<{ size?: number }>; tint: string }
> = {
  Смартфоны: { icon: PhoneIcon, tint: "phones" },
  Ноутбуки: { icon: LaptopIcon, tint: "laptops" },
  Наушники: { icon: HeadphonesIcon, tint: "headphones" },
  Планшеты: { icon: TabletIcon, tint: "laptops" },
  "Смарт-часы": { icon: WatchIcon, tint: "headphones" },
  "Игровые приставки": { icon: GamepadIcon, tint: "phones" },
  Шины: { icon: TireIcon, tint: "other" },
  Велосипеды: { icon: BikeIcon, tint: "other" },
  "Детские коляски": { icon: StrollerIcon, tint: "other" },
};

export function categoryLook(category: string) {
  return known[category] ?? { icon: BoxIcon, tint: "other" };
}
