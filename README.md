# framephotos

Photos prepared for the [PhotoPainter](https://github.com/anicolao/photopainter)
e-ink frames, served from GitHub Pages so a frame's content URL can point at
them.

No photos are published at the moment.

Each image is already in the frame's native format: an indexed PNG of exactly
the panel size whose palette entries are the panel's reference colours, so the
firmware shows it without any further processing (see
`photopainter/firmware/main/png.c`).

## Making one

```sh
nix develop
magick photo.heic -auto-orient photo.png        # if the source is HEIC
python tools/dither.py photo.png name73.png --panel 73 --sideways --fit --preview /tmp/p.png
```

Commit the PNG and it is served at `https://anicolao.github.io/framephotos/<name>.png`.

`tools/dither.py` dithers against ink colours measured from 200 dpi scans of a
six-stripe test (one stripe per ink) on the 7.3" frame and on a 13.3" Spectra 6.
The panel's "white" is a light grey-green, far darker than a screen's, so
`--preview` (rendered with the measured inks) shows roughly what the panel will
look like. The defaults were tuned by eye on both panels: midtones lifted
(`--gamma 0.72`), the photo's white aimed at a neutral grey rather than the
panel's green-tinged white (`--neutral 1`), balanced colour weights,
`--sat 1.5 --contrast 1.1`. Portrait photos go `--sideways`; `--fit` shows the
whole photo on white instead of cropping to fill.

`tools/mk73.py` is the earlier, simpler tool (dithers against guessed ink
colours; crop band/box, Atkinson option).

## Licence

GPL-3.0 (see `LICENSE`).
