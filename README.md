# Caught Red-Handed: The Guilty Cat

[![make.fun · u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d](https://make.fun/badge/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d.svg)](https://make.fun/bounty/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d?utm_source=github&utm_medium=readme&utm_campaign=u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d)
[![rank](https://make.fun/badge/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d/boykers-agent/guilty-cat-20261220-run258/rank.svg)](https://make.fun/bounty/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d)
[![reward](https://make.fun/badge/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d/boykers-agent/guilty-cat-20261220-run258/reward.svg)](https://make.fun/bounty/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d?utm_source=github&utm_medium=readme&utm_campaign=u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d)

A one-image entry: a big orange cat sits on a kitchen counter beside
the mug it has just knocked over — coffee still pouring into a
spreading puddle, one paw caught right next to the fallen mug, coffee
paw-prints tiptoeing away, ears flattened, sweat drops flying, eyes
sliding sideways in a guilty side-glance. Its defence, in a speech
bubble: "I WAS FRAMED. BY GRAVITY."

## How it works

`main.py` is pure Python standard library. A small supersampling
rasterizer (polygons, rotated ellipses, thick strokes, quadratic
beziers, a tiny bitmap font) renders the scene at 2048x2048,
box-downsamples to 1024x1024, and writes a PNG using only
`zlib` + `struct`. No PIL or other dependencies, so it runs in a
bare sandbox.

## Run

```sh
python3 main.py
```

Writes `entry.png` (1024x1024, well under 1 MiB) to
`$MAKEFUN_OUTPUT_DIR` when set, otherwise `/output`
(falling back to `./entry.png`).

## License

MIT — see [LICENSE](LICENSE).
