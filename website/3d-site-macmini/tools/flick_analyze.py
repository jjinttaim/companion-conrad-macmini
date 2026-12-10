# Per-pixel flip score: how many times the brightness jumps back and forth by more than TH between consecutive frames.
import sys, os, glob, numpy as np
from PIL import Image
TH = 36
if len(sys.argv) > 3: os.makedirs(sys.argv[3], exist_ok=True)   # folder for the maps of flipping pixels
def load(d, s):
    fs = sorted(glob.glob(f'{d}/s{s}_*.png'))
    return np.stack([np.asarray(Image.open(f).convert('L'), dtype=np.int16) for f in fs])
for d in sys.argv[1:3]:
    print(d)
    for s in range(8):
        a = load(d, s)
        dd = np.diff(a, axis=0)                 # frame-to-frame change
        big = np.abs(dd) > TH
        sign = np.sign(dd) * big
        # a flip = a big change followed (next or the one after) by a big change of the opposite sign
        flips = np.zeros(a.shape[1:], dtype=np.int16)
        for k in range(sign.shape[0] - 1):
            flips += ((sign[k] != 0) & (sign[k + 1] == -sign[k])).astype(np.int16)
            if k + 2 < sign.shape[0]:
                flips += ((sign[k] != 0) & (sign[k + 1] == 0) & (sign[k + 2] == -sign[k])).astype(np.int16)
        n1 = int((flips >= 1).sum()); n2 = int((flips >= 2).sum()); n3 = int((flips >= 3).sum())
        anybig = int(big.any(axis=0).sum())
        print(f'  scene {s}: frames {a.shape[0]}  pixels with any big change {anybig:6d}  flips>=1 {n1:6d}  >=2 {n2:6d}  >=3 {n3:6d}')
        if len(sys.argv) > 3 and n2 > 0:
            m = (flips >= 2).astype(np.uint8) * 255
            ys, xs = np.nonzero(flips >= 2)
            print(f'     flips>=2 bbox x {xs.min()}..{xs.max()} y {ys.min()}..{ys.max()}')
            Image.fromarray(m).save(f'{sys.argv[3]}/{d.rstrip("/").split("/")[-1]}_s{s}_flip.png')
