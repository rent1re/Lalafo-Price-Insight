const MONTHS = [
  "января",
  "февраля",
  "марта",
  "апреля",
  "мая",
  "июня",
  "июля",
  "августа",
  "сентября",
  "октября",
  "ноября",
  "декабря",
];

// «на сайте с декабря 2026»: month in the genitive case, as it is said in Russian.
export function onSiteSince(iso: string) {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return `на сайте с ${MONTHS[date.getMonth()]} ${date.getFullYear()}`;
}
