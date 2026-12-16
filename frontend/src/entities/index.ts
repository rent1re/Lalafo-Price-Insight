export const conditions = {
  new: "Новое",
  like_new: "Как новое",
  used: "Б/у",
  broken: "Неисправно",
};
export const labels = {
  below_market: "Ниже рынка",
  fair: "Рыночная цена",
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
  quick_sale_price: number;
  data_source: DataSource;
  similar: Similar[];
  label?: Label;
};
export type Similar = { title: string; price: number; source_url: string };
export const hints: Record<Label, string> = {
  below_market: "Ваша цена ниже рынка",
  fair: "Ваша цена в рынке",
  overpriced: "Ваша цена выше рынка",
};
export type User = { id: string; email: string };
export type DataSource = "real" | "demo";
export const dataNotes: Record<DataSource, string> = {
  real: "Оценки по реальным ценам площадок Бишкека",
  demo: "Оценки на тестовых данных",
};
export type Listing = Draft & {
  price: number;
  id: string;
  owner_id: string | null;
  source: "user" | "lalafo" | "synthetic";
  source_url: string;
  photo_url: string;
  market_price: number;
  label: Label;
};
// GET /api/listings/{id}: the feed fields plus the estimate range, similar and is_owner.
export type ListingDetail = Listing & {
  model: string;
  storage_gb: string;
  range_min: number;
  range_max: number;
  sample_size: number;
  confidence: Estimate["confidence"];
  quick_sale_price: number;
  data_source: DataSource;
  similar: Similar[];
  is_owner: boolean;
};
