"""Leikkaa Clocklings-hahmot sovelluksen web-kuvista läpinäkyviksi WebP-kuviksi.

Lähteenä on kuvakaappauskansion `web/`-alikansio (esim.
`clocklings-references/screenshots/samsung-en-2026-12-02/web`), jossa jokainen
hahmo ja asu on omana 940 x 940 pikselin kuvanaan valkoisella taustalla. Taustaan
yhteydessä olevat pikselit (myös pehmeä varjo) erotetaan valkoisesta, jolloin
reunat ja varjo saavat osittaisen läpinäkyvyyden. Hahmon sisäosat säilyvät
läpinäkymättöminä, myös valkoiset kohdat kuten yksisarvisen turkki.

Käyttö: python tools/cutout_characters.py <web-kansio> assets/img/characters
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

BG = np.array([255, 255, 255], dtype=np.float32)
SHADOW_THRESHOLD = 60  # taustan ja varjon suurin etäisyys taustaväristä
TARGET_HEIGHT = 720
# Sivu skaalaa hahmot korkeuden mukaan. Leveän hahmon (auto) yläpuolelle lisätään
# läpinäkyvää tilaa, jotta se ei kasva muita leveämmäksi ja peitä näyttämön kelloa.
MAX_ASPECT = 1.0

# (lähdekuva web-kansiossa, tulosnimi[, taskut]). Perushahmojen nimet vastaavat main.js:n
# COMPANIONS-listaa. Taskut ovat (x, y)-pisteitä lähdekuvassa: hahmon sulkemia taustan
# alueita, joita reunasta alkava täyttö ei tavoita (esim. jalkojen väli heilurin takana).
PICKS = [
    ("doll/companion.png", "doll"),
    ("cat/companion.png", "cat"),
    ("dog/companion.png", "dog"),
    ("robot/companion.png", "robot"),
    ("dragon/companion.png", "dragon"),
    ("dinosaur/companion.png", "dinosaur"),
    ("bunny/companion.png", "bunny"),
    ("unicorn/companion.png", "unicorn"),
    ("car/companion.png", "car"),
    # Asuosion esimerkit (page.html, outfits.alt1-4)
    ("doll/transformations/vet-with-puppy.png", "doll-vet"),
    ("cat/transformations/kitten-detective.png", "cat-detective"),
    ("dinosaur/transformations/hatching-egg.png", "dinosaur-egg"),
    ("robot/transformations/cuckoo-clock.png", "robot-cuckoo", [(435, 790), (495, 760)]),
]


def cutout(img, pockets=()):
    rgb = np.asarray(img, dtype=np.float32)
    dist = np.sqrt(((rgb - BG) ** 2).sum(axis=2))

    # Taustaan kuuluva alue: lähes valkoiset ja varjon harmaat pikselit, jotka ovat
    # yhteydessä kuvan reunaan. Varjo on neutraalin tai kylmän harmaa, joten värikkäät
    # ja lämpimän valkoiset pikselit (yksisarvisen turkki, kengät) rajautuvat pois.
    sat = rgb.max(axis=2) - rgb.min(axis=2)
    warm = rgb[..., 0] - rgb[..., 2] > 3
    bg_like = (dist < SHADOW_THRESHOLD) & (sat < 14) & ~warm
    labels, _ = ndimage.label(bg_like)
    edge = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    region = np.isin(labels, edge[edge > 0])
    # Muuta hahmon sisään jäävää valkoista ei poisteta: se on silmänvalkuaisia ja kiiltokohtia.
    region |= np.isin(labels, [labels[y, x] for x, y in pockets if labels[y, x]])
    band = ndimage.binary_dilation(region, iterations=2)

    # Valkoista taustaa vasten alpha on kanavien suurin tummuma taustasta.
    alpha_unmix = np.clip((BG - rgb).max(axis=2) / 255, 0, 1)
    alpha = np.where(band, alpha_unmix, 1.0)
    a = np.maximum(alpha, 1e-4)[..., None]
    color = np.clip((rgb - (1 - a) * BG) / a, 0, 255)
    rgba = np.dstack([color, alpha * 255]).astype(np.uint8)
    out = Image.fromarray(rgba, "RGBA")
    # rajataan näkyvään sisältöön (hyvin haaleaa varjon reunaa ei lasketa mukaan)
    visible = Image.fromarray(((alpha > 0.03) * 255).astype(np.uint8))
    out = out.crop(visible.getbbox())
    if out.width > out.height * MAX_ASPECT:
        padded = Image.new("RGBA", (out.width, round(out.width / MAX_ASPECT)), (0, 0, 0, 0))
        padded.paste(out, (0, padded.height - out.height))
        out = padded
    scale = TARGET_HEIGHT / out.height
    if scale < 1:
        out = out.resize((round(out.width * scale), TARGET_HEIGHT), Image.LANCZOS)
    return out


def main(src, dst):
    src, dst = Path(src), Path(dst)
    dst.mkdir(parents=True, exist_ok=True)
    for path, out_name, *pockets in PICKS:
        result = cutout(Image.open(src / path).convert("RGB"), *pockets)
        result.save(dst / f"{out_name}.webp", "WEBP", quality=88, method=6)
        print(out_name, result.size)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
