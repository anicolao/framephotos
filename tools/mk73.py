"""Make an 800x480 indexed PNG for the 7.3" Spectra 6 PhotoPainter frame.

    python tools/mk73.py IN OUT.png [--sideways] [--top 0.125] [--sat 1.0] [--contrast 1.05] [--gamma 1.0]

--sideways turns a portrait photo so it fills the landscape panel (the frame is
then viewed turned 90 degrees clockwise). The image is centre-cropped (horizontally) to a full-width 5:3 band starting
--top of the way down, Floyd-Steinberg dithered against the panel's perceived
inks, and written as a 4-bit indexed PNG whose palette is the firmware's
reference colours (photopainter firmware/main/png.c, hm target spectra6), so
the frame maps every pixel exactly. HEIC input: convert first with
`magick photo.heic -auto-orient photo.png`.
"""
import argparse

from PIL import Image, ImageEnhance, ImageFilter, ImageOps

W, H = 800, 480
# index order: black, white, yellow, red, blue, green
PERCEIVED = [(0, 0, 0), (255, 255, 255), (230, 210, 0), (180, 20, 20), (20, 60, 170), (30, 110, 60)]
REFERENCE = [(0, 0, 0), (255, 255, 255), (255, 230, 0), (200, 0, 0), (0, 40, 200), (0, 140, 40)]


def palette(cols):
    p = Image.new('P', (1, 1))
    flat = [c for rgb in cols for c in rgb]
    p.putpalette(flat + flat[:3] * (256 - len(cols)))
    return p


def atkinson(img, cols):
    """Atkinson dithering: spreads only 6/8 of the error, to 6 nearby pixels.
    Calmer than Floyd-Steinberg on small panels; deep shadows clip sooner."""
    w, h = img.size
    raw = img.tobytes()
    px = [[float(raw[j]), float(raw[j + 1]), float(raw[j + 2])] for j in range(0, len(raw), 3)]
    out = bytearray(w * h)
    taps = ((1, 0), (2, 0), (-1, 1), (0, 1), (1, 1), (0, 2))
    for y in range(h):
        for x in range(w):
            i = y * w + x
            r, g, b = px[i]
            best, bd = 0, 1e18
            for k, (cr, cg, cb) in enumerate(cols):
                d = 3 * (r - cr) ** 2 + 4 * (g - cg) ** 2 + 2 * (b - cb) ** 2
                if d < bd:
                    best, bd = k, d
            out[i] = best
            cr, cg, cb = cols[best]
            er, eg, eb = (r - cr) / 8, (g - cg) / 8, (b - cb) / 8
            for dx, dy in taps:
                xx, yy = x + dx, y + dy
                if 0 <= xx < w and yy < h:
                    q = px[yy * w + xx]
                    q[0] += er; q[1] += eg; q[2] += eb
    return Image.frombytes('P', (w, h), bytes(out))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src')
    ap.add_argument('out')
    ap.add_argument('--top', type=float, default=0.125)
    ap.add_argument('--sat', type=float, default=1.0)
    ap.add_argument('--contrast', type=float, default=1.05)
    ap.add_argument('--gamma', type=float, default=1.0,
                    help='below 1 lifts the midtones (the panel prints darker than a screen)')
    ap.add_argument('--sideways', action='store_true',
                    help='turn a portrait photo 90 degrees anticlockwise (its top on the left)')
    ap.add_argument('--box', help='crop x0,y0,width as fractions of the (turned) image; height follows from 5:3')
    ap.add_argument('--dither', choices=['fs', 'atkinson'], default='fs')
    ap.add_argument('--blur', type=float, default=0, help='Gaussian blur radius (output pixels) before dithering')
    ap.add_argument('--preview', help='also write an RGB preview here')
    a = ap.parse_args()
    img = ImageOps.exif_transpose(Image.open(a.src)).convert('RGB')
    if a.sideways:
        img = img.rotate(90, expand=True)
    if a.box:
        bx, by, bw = (float(v) for v in a.box.split(','))
        cw = int(img.width * bw)
        ch = cw * H // W
        x0, y0 = int(img.width * bx), int(img.height * by)
        img = img.crop((x0, y0, x0 + cw, y0 + ch))
    elif img.width * H >= img.height * W:  # wider than 5:3: crop the sides
        cw = img.height * W // H
        x0 = (img.width - cw) // 2
        img = img.crop((x0, 0, x0 + cw, img.height))
    else:  # taller: take a band starting --top of the way down
        ch = img.width * H // W
        y0 = min(int(img.height * a.top), img.height - ch)
        img = img.crop((0, y0, img.width, y0 + ch))
    img = img.resize((W, H), Image.LANCZOS)
    if a.gamma != 1.0:
        lut = [round(255 * (i / 255.0) ** a.gamma) for i in range(256)]
        img = img.point(lut * 3)
    img = ImageEnhance.Color(ImageEnhance.Contrast(img).enhance(a.contrast)).enhance(a.sat)
    if a.blur:
        img = img.filter(ImageFilter.GaussianBlur(a.blur))
    if a.dither == 'atkinson':
        q = atkinson(img, PERCEIVED)
    else:
        q = img.quantize(palette=palette(PERCEIVED), dither=Image.Dither.FLOYDSTEINBERG)
    out = Image.frombytes('P', (W, H), q.tobytes())
    out.putpalette([c for rgb in REFERENCE for c in rgb])
    out.save(a.out, bits=4, optimize=True)
    if a.preview:
        q.putpalette([c for rgb in PERCEIVED for c in rgb])
        q.convert('RGB').save(a.preview)


if __name__ == '__main__':
    main()
