export const conditions = {
  new: "Новое",
  like_new: "Как новое",
  used: "Б/у",
  broken: "Неисправно",
};
export const labels = {
  below_market: "Ниже рынка",
  fair: "В рынке",
  overpriced: "Выше рынка",
};
export type Label = keyof typeof labels;
export type Draft = {
  category: string;
  brand: string;
  condition: keyof typeof conditions;
  title: string;
  description: string;
};
export type Estimate = {
  market_price: number;
  range_min: number;
  range_max: number;
  sample_size: number;
  confidence: "low" | "medium" | "high";
  label?: Label;
};
export const hints: Record<Label, string> = {
  below_market: "Ваша цена ниже рынка",
  fair: "Ваша цена в рынке",
  overpriced: "Ваша цена выше рынка",
};
export type User = { id: string; email: string };
export type Listing = Draft & {
  price: number;
  id: string;
  owner_id: string | null;
  market_price: number;
  label: Label;
};
