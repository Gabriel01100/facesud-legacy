"""Curated quotations from the public-domain Reina Valera 1909 VPL edition."""

from app.models.scripture import ScriptureReference

EDITION = "Reina Valera 1909"
SOURCE_URL = "https://ebible.org/bible/details.php?id=spaRV1909"

VERSES = {
    ('ot/ps/23', 1, 4): (
        'Salmo de David. JEHOVÁ es mi pastor; nada me faltará.\n'
        'En lugares de delicados pastos me hará yacer: junto á aguas de reposo me pastoreará.\n'
        'Confortará mi alma; guiaráme por sendas de justicia por amor de su nombre.\n'
        'Aunque ande en valle de sombra de muerte, no temeré mal alguno; porque tú estarás conmigo: tu vara y tu cayado me infundirán aliento.'
    ),
    ('nt/matt/5', 14, 16): (
        'Vosotros sois la luz del mundo: una ciudad asentada sobre un monte no se puede esconder.\n'
        'Ni se enciende una lámpara y se pone debajo de un almud, mas sobre el candelero, y alumbra á todos los que están en casa.\n'
        'Así alumbre vuestra luz delante de los hombres, para que vean vuestras obras buenas, y glorifiquen á vuestro Padre que está en los cielos.'
    ),
    ('ot/isa/40', 28, 31): (
        '¿No has sabido, no has oído que el Dios del siglo es Jehová, el cual crió los términos de la tierra? No se trabaja, ni se fatiga con cansancio, y su entendimiento no hay quien lo alcance.\n'
        'El da esfuerzo al cansado, y multiplica las fuerzas al que no tiene ningunas.\n'
        'Los mancebos se fatigan y se cansan, los mozos flaquean y caen:\n'
        'Mas los que esperan á Jehová tendrán nuevas fuerzas; levantarán las alas como águilas; correrán, y no se cansarán; caminarán, y no se fatigarán.'
    ),
    ('nt/john/14', 27, None): (
        'La paz os dejo, mi paz os doy: no como el mundo [la] da, yo os [la] doy. No se turbe vuestro corazón, ni tenga miedo.'
    ),
    ('nt/john/14', 6, None): (
        'Jesús le dice: Yo soy el camino, y la verdad, y la vida: nadie viene al Padre, sino por mí.'
    ),
}


def daily_verse(reference: ScriptureReference) -> str | None:
    return VERSES.get((reference.path, reference.verse_start, reference.verse_end)) if reference.language == "spa" else None
