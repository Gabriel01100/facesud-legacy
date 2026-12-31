export const works = {
  old_testament: "Antiguo Testamento",
  new_testament: "Nuevo Testamento",
  book_of_mormon: "Libro de Mormón",
  doctrine_covenants: "Doctrina y Convenios",
  pearl_great_price: "Perla de Gran Precio",
} as const;

export type Work = keyof typeof works;
export type Scripture = {
  id: number;
  work: Work;
  book: string;
  chapter: number;
  verse_start: number;
  verse_end: number | null;
  source: string;
  language: string;
  official_url: string;
};

export function passageLabel(passage: Scripture) {
  return `${passage.book} ${passage.chapter}:${passage.verse_start}${passage.verse_end ? `–${passage.verse_end}` : ""}`;
}

export function scripturePreview(text: string) {
  const words = text.trim().split(/\s+/);
  const limit = Math.min(12, Math.floor(words.length / 2));
  return limit ? `${words.slice(0, limit).join(" ").replace(/[,;:.!?…]+$/, "")}…` : "";
}

export function filterScriptures(passages: Scripture[], work: Work | "", search: string) {
  const normalized = (text: string) => text.toLocaleLowerCase("es").normalize("NFD").replace(/\p{M}/gu, "");
  return passages.filter((passage) =>
    (!work || passage.work === work) && normalized(passageLabel(passage)).includes(normalized(search.trim())),
  );
}
