"""Dither a photo for a Spectra 6 panel against the panel's measured inks.

    python tools/dither.py IN OUT.png --panel 73|133 [--sideways] [--fit]
                           [--space srgb|linear] [--gamma 0.72] [--neutral 1.0]
                           [--sat 1.5] [--contrast 1.1] [--preview P.png]

The inks were measured from 200 dpi scans of stripe tests on both panels
(December 2026). E-paper "white" is a light grey-green, far darker than a
screen's, so the photo is first mapped into the panel's range: in linear
light (or gamma-encoded values, --space srgb), photo black -> panel black and
photo white -> panel white, channel by channel. Floyd-Steinberg error diffusion then runs against the measured inks.

The defaults were chosen by eye against simulations (rendered with the
measured inks) and the panels themselves: error diffused in gamma-encoded
values with midtones lifted (gamma 0.72), the photo's white aimed at a neutral
grey rather than the panel's green-tinged white, balanced colour weights, and
saturation 1.5 / contrast 1.1. Physically "accurate" linear-light dithering
looked dark and magenta on the panels.

The output is an indexed PNG in ink order black, white, yellow, red, blue,
green, with the firmware's reference colours as its palette (the PhotoPainter
firmware maps those exactly); --preview renders it with the measured inks,
i.e. roughly as the panel will look.
"""
import argparse

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

INKS = ('black', 'white', 'yellow', 'red', 'blue', 'green')
MEASURED = {  # sRGB from the scans, ink order as INKS
    '133': [(17, 7, 43), (141, 157, 147), (168, 165, 24), (90, 6, 47), (28, 53, 114), (51, 69, 62)],
    '73': [(15, 6, 43), (138, 154, 144), (162, 159, 26), (93, 7, 46), (21, 53, 120), (52, 68, 55)],
}
SIZE = {'133': (1200, 1600), '73': (800, 480)}
REFERENCE = [(0, 0, 0), (255, 255, 255), (255, 230, 0), (200, 0, 0), (0, 40, 200), (0, 140, 40)]
# Colour-distance weights. Luminance-like weights (0.3/0.6/0.1) all but ignore
# blue, so light blues dither to green and white; balanced weights keep them blue.
WEIGHTS = np.array([0.3, 0.4, 0.3])


def to_linear(srgb):
    c = np.asarray(srgb, dtype=np.float64) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def to_srgb(lin):
    c = np.clip(lin, 0, 1)
    return np.round(255 * np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)).astype(np.uint8)


def frame(img, size, sideways, fit):
    w, h = size
    if sideways or (img.width > img.height) != (w > h):
        img = img.rotate(90, expand=True)
    if fit:
        return ImageOps.pad(img, size, method=Image.LANCZOS, color='white')
    return ImageOps.fit(img, size, method=Image.LANCZOS)


def dither(img, measured, space='linear', gamma=1.0, neutral=0.0, weights=WEIGHTS):
    """Floyd-Steinberg against the measured inks. Returns ink indices, (h, w).

    space='linear' diffuses error in linear light: each area's average light
    matches the photo, which on a panel whose white is this dark looks dim.
    space='srgb' diffuses in gamma-encoded values, as most image tools do: it
    physically over-brightens midtones, which suits a dim panel. gamma < 1
    lifts midtones before either. neutral (0..1) aims the photo's white at a
    neutral grey as bright as the panel's white instead of at that white
    itself, which is green-tinged; the dither then adds red/magenta dots to
    neutralise it."""
    if space == 'linear':
        a, inks_lin = to_linear(np.asarray(img)), to_linear(measured)
    else:
        a, inks_lin = np.asarray(img, dtype=np.float64) / 255, np.asarray(measured, dtype=np.float64) / 255
    if gamma != 1.0:
        a = a ** gamma
    black, white = inks_lin[0], inks_lin[1]
    if neutral:
        white = white + neutral * (white.mean() - white)
    a = black + (white - black) * a  # photo range -> panel range, per channel
    h, w, _ = a.shape
    out = np.zeros((h, w), dtype=np.uint8)
    lo, hi = inks_lin.min(axis=0), inks_lin.max(axis=0)
    for y in range(h):
        row = a[y]
        nxt = a[y + 1] if y + 1 < h else None
        for x in range(w):
            # keep accumulated error inside what the inks can reach, or colours
            # outside the panel's gamut pile it up into blotches
            px = np.clip(row[x], lo, hi)
            d = ((inks_lin - px) ** 2 * weights).sum(axis=1)
            k = int(d.argmin())
            out[y, x] = k
            err = px - inks_lin[k]
            if x + 1 < w:
                row[x + 1] += err * (7 / 16)
            if nxt is not None:
                if x > 0:
                    nxt[x - 1] += err * (3 / 16)
                nxt[x] += err * (5 / 16)
                if x + 1 < w:
                    nxt[x + 1] += err * (1 / 16)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src')
    ap.add_argument('out')
    ap.add_argument('--panel', choices=sorted(MEASURED), required=True)
    ap.add_argument('--sideways', action='store_true', help='turn the photo 90 degrees anticlockwise')
    ap.add_argument('--fit', action='store_true', help='show the whole photo on white instead of cropping')
    ap.add_argument('--sat', type=float, default=1.5)
    ap.add_argument('--contrast', type=float, default=1.1)
    ap.add_argument('--space', choices=['linear', 'srgb'], default='srgb')
    ap.add_argument('--gamma', type=float, default=0.72)
    ap.add_argument('--neutral', type=float, default=1.0, help='0..1: correct the green tint of the panel white')
    ap.add_argument('--preview')
    a = ap.parse_args()
    img = ImageOps.exif_transpose(Image.open(a.src)).convert('RGB')
    img = frame(img, SIZE[a.panel], a.sideways, a.fit)
    img = img.filter(ImageFilter.UnsharpMask(radius=1.2, percent=40, threshold=2))
    img = ImageEnhance.Color(ImageEnhance.Contrast(img).enhance(a.contrast)).enhance(a.sat)
    idx = dither(img, MEASURED[a.panel], a.space, a.gamma, a.neutral)
    out = Image.fromarray(idx, 'P')
    out.putpalette([v for rgb in REFERENCE for v in rgb])
    out.save(a.out, bits=4, optimize=True)
    if a.preview:
        Image.fromarray(np.asarray(MEASURED[a.panel], dtype=np.uint8)[idx], 'RGB').save(a.preview)


if __name__ == '__main__':
    main()
