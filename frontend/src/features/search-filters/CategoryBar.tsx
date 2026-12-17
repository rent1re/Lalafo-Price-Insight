import { categoryLook } from "../../shared/ui/categoryIcons";
import { GridIcon } from "../../shared/ui/icons";

// A horizontal strip of categories with icons, as on classified sites: one tap filters the feed.
// It scrolls sideways on a phone.
export function CategoryBar({
  categories,
  value,
  change,
}: {
  categories: string[];
  value: string;
  change: (category: string) => void;
}) {
  return (
    <nav className="category-bar" aria-label="Категории">
      {["", ...categories].map((c) => {
        const Icon = c ? categoryLook(c).icon : GridIcon;
        return (
          <button
            key={c || "all"}
            type="button"
            className="category-bar__item"
            aria-pressed={value === c}
            onClick={() => change(c)}
          >
            <span className="category-bar__icon" aria-hidden="true">
              <Icon size={26} />
            </span>
            {c || "Все"}
          </button>
        );
      })}
    </nav>
  );
}
