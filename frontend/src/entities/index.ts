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
  // "brand" or "category": the model was not recognized, the numbers mix different models.
  match?: "model" | "brand" | "category";
  quick_sale_price: number;
  data_source: DataSource;
  similar: Similar[];
  label?: Label;
  // Prices from fair_min to fair_max (som) count as «рыночная»: from the API, not recomputed here.
  fair_min: number;
  fair_max: number;
};
export type Similar = { title: string; price: number; source_url: string };
export const hints: Record<Label, string> = {
  below_market: "Ваша цена ниже рынка",
  fair: "Ваша цена в рынке",
  overpriced: "Ваша цена выше рынка",
};
// The signed-in user. Sessions saved before profiles existed have no display_name.
export type User = {
  id: string;
  email: string;
  display_name?: string;
  avatar_url?: string; // "" or a path under /api/photos
  // Sessions saved before email confirmation existed lack it: treated as confirmed.
  email_verified?: boolean;
};
// POST /api/search/by-photo: a feed card plus how close its photo is (0..1).
export type PhotoMatch = Listing & { similarity: number };
// GET /api/health → features: which switchable parts are on.
export type Features = {
  email_verification: boolean; // confirmation emails really go out
  email_verification_required: boolean; // publishing waits for a confirmed email
  photo_search: boolean;
};
export const NO_FEATURES: Features = {
  email_verification: false,
  email_verification_required: false,
  photo_search: false,
};
// What a listing shows about its seller: only public fields, never the email.
export type Seller = {
  id: string;
  display_name: string;
  city: string;
  avatar_url?: string;
};
// GET /api/sellers/{id}
export type SellerProfile = Seller & {
  about: string;
  created_at: string;
  listings_count: number;
};
// GET and PATCH /api/users/me: the only place with the email.
export type MyProfile = User & {
  display_name: string;
  city: string;
  about: string;
  created_at: string;
  avatar_url: string;
};
export type ProfileDraft = Pick<
  MyProfile,
  "display_name" | "city" | "about" | "avatar_url"
>;
export type DataSource = "real" | "demo";
export const dataNotes: Record<DataSource, string> = {
  real: "Оценки по реальным объявлениям Lalafo",
  demo: "Оценки на тестовых данных",
};
export type Listing = Draft & {
  price: number;
  id: string;
  owner_id: string | null;
  seller: Seller | null;
  source: "user" | "lalafo" | "synthetic";
  source_url: string;
  photo_url: string;
  // null: fewer than 3 similar listings, the service gives no price («нет данных»).
  market_price: number | null;
  label: Label | null;
};
// GET /api/listings/{id}: the feed fields plus the estimate range, similar and is_owner.
export type ListingDetail = Listing & {
  model: string;
  storage_gb: string;
  similar: Similar[];
  is_owner: boolean;
} & (
    | (Pick<
        Estimate,
        | "range_min"
        | "range_max"
        | "sample_size"
        | "confidence"
        | "match"
        | "quick_sale_price"
        | "data_source"
        | "fair_min"
        | "fair_max"
      > & { market_price: number })
    | { market_price: null; range_min: null }
  );
