"""Book names, chapter limits and routes for the Spanish Gospel Library."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ScriptureBook:
    code: str
    work: str
    name: str
    chapters: int


_BOOKS_BY_WORK = (
    ("old_testament", "ot", (
        ("gen", "Génesis", 50), ("ex", "Éxodo", 40), ("lev", "Levítico", 27),
        ("num", "Números", 36), ("deut", "Deuteronomio", 34), ("josh", "Josué", 24),
        ("judg", "Jueces", 21), ("ruth", "Rut", 4), ("1-sam", "1 Samuel", 31),
        ("2-sam", "2 Samuel", 24), ("1-kgs", "1 Reyes", 22), ("2-kgs", "2 Reyes", 25),
        ("1-chr", "1 Crónicas", 29), ("2-chr", "2 Crónicas", 36), ("ezra", "Esdras", 10),
        ("neh", "Nehemías", 13), ("esth", "Ester", 10), ("job", "Job", 42),
        ("ps", "Salmos", 150), ("prov", "Proverbios", 31), ("eccl", "Eclesiastés", 12),
        ("song", "Cantares", 8), ("isa", "Isaías", 66), ("jer", "Jeremías", 52),
        ("lam", "Lamentaciones", 5), ("ezek", "Ezequiel", 48), ("dan", "Daniel", 12),
        ("hosea", "Oseas", 14), ("joel", "Joel", 3), ("amos", "Amós", 9),
        ("obad", "Abdías", 1), ("jonah", "Jonás", 4), ("micah", "Miqueas", 7),
        ("nahum", "Nahúm", 3), ("hab", "Habacuc", 3), ("zeph", "Sofonías", 3),
        ("hag", "Hageo", 2), ("zech", "Zacarías", 14), ("mal", "Malaquías", 4),
    )),
    ("new_testament", "nt", (
        ("matt", "Mateo", 28), ("mark", "Marcos", 16), ("luke", "Lucas", 24),
        ("john", "Juan", 21), ("acts", "Hechos", 28), ("rom", "Romanos", 16),
        ("1-cor", "1 Corintios", 16), ("2-cor", "2 Corintios", 13), ("gal", "Gálatas", 6),
        ("eph", "Efesios", 6), ("philip", "Filipenses", 4), ("col", "Colosenses", 4),
        ("1-thes", "1 Tesalonicenses", 5), ("2-thes", "2 Tesalonicenses", 3),
        ("1-tim", "1 Timoteo", 6), ("2-tim", "2 Timoteo", 4), ("titus", "Tito", 3),
        ("philem", "Filemón", 1), ("heb", "Hebreos", 13), ("james", "Santiago", 5),
        ("1-pet", "1 Pedro", 5), ("2-pet", "2 Pedro", 3), ("1-jn", "1 Juan", 5),
        ("2-jn", "2 Juan", 1), ("3-jn", "3 Juan", 1), ("jude", "Judas", 1),
        ("rev", "Apocalipsis", 22),
    )),
    ("book_of_mormon", "bofm", (
        ("1-ne", "1 Nefi", 22), ("2-ne", "2 Nefi", 33), ("jacob", "Jacob", 7),
        ("enos", "Enós", 1), ("jarom", "Jarom", 1), ("omni", "Omni", 1),
        ("w-of-m", "Palabras de Mormón", 1), ("mosiah", "Mosíah", 29), ("alma", "Alma", 63),
        ("hel", "Helamán", 16), ("3-ne", "3 Nefi", 30), ("4-ne", "4 Nefi", 1),
        ("morm", "Mormón", 9), ("ether", "Éter", 15), ("moro", "Moroni", 10),
    )),
    ("doctrine_covenants", "dc-testament", (("dc", "Doctrina y Convenios", 138),)),
    ("pearl_great_price", "pgp", (
        ("moses", "Moisés", 8), ("abr", "Abraham", 5), ("js-m", "José Smith—Mateo", 1),
        ("js-h", "José Smith—Historia", 1), ("a-of-f", "Artículos de Fe", 1),
    )),
)

BOOKS = {
    f"{volume}/{slug}": ScriptureBook(f"{volume}/{slug}", work, name, chapters)
    for work, volume, books in _BOOKS_BY_WORK
    for slug, name, chapters in books
}
