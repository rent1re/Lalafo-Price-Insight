import { toggleFavorite, useFavorites } from "../../shared/favorites";
import { HeartIcon } from "../../shared/ui/icons";

export function FavoriteButton({
  id,
  className = "",
}: {
  id: string;
  className?: string;
}) {
  const saved = useFavorites().includes(id);
  return (
    <button
      type="button"
      className={"favorite " + className}
      aria-pressed={saved}
      aria-label={saved ? "Убрать из избранного" : "В избранное"}
      title={saved ? "Убрать из избранного" : "В избранное"}
      onClick={() => toggleFavorite(id)}
    >
      <HeartIcon size={20} filled={saved} />
    </button>
  );
}
