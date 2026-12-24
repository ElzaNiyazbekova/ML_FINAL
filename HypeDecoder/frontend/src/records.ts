import type { PredictionDetails } from "./Score";
import type { Shape } from "./Product";
export type RecordItem = {
  id: number;
  product: {
    product_id?: string;
    name: string;
    brand: string;
    functional_category: string;
    price_usd: number;
    size_ml?: number;
    ingredients: string;
  };
  saved: boolean;
  version: string;
  verdict: string;
  details?: PredictionDetails | null;
  created: string;
};
export function appearance({
  product,
}: RecordItem): [string, string, Shape, string] {
  const category = product.functional_category;
  const [shape, color]: [Shape, string] =
    category === "moisturizers"
      ? ["cream", "#bbb3ce"]
      : category === "face_serums"
        ? ["serum", "#efa978"]
        : ["toner", "#93beb1"];
  return [product.name, product.brand, shape, color];
}
