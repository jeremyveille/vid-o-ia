import pathlib
import cv2
import numpy as np

sc_dir = pathlib.Path(r"C:\Users\jerem\vidéo ia\abeille-voyageuse\production\v8\scenes")
for p in sorted(sc_dir.glob("sc_*.mp4")):
    c = cv2.VideoCapture(str(p))
    prev = None
    i = 0
    bursts = []
    cur = []
    while True:
        ok, f = c.read()
        if not ok:
            break
        g = cv2.resize(f, (128, 72)).astype(np.float32)
        if prev is not None:
            d = float(np.mean(np.abs(g - prev)))
            if d > 3.2:
                cur.append((i, round(d, 1)))
            else:
                if len(cur) >= 3:
                    bursts.append((cur[0][0], cur[-1][0], round(cur[0][0]/30.0, 2), len(cur), max(x[1] for x in cur)))
                cur = []
        prev = g
        i += 1
    if len(cur) >= 3:
        bursts.append((cur[0][0], cur[-1][0], round(cur[0][0]/30.0, 2), len(cur), max(x[1] for x in cur)))
    c.release()
    if bursts:
        print(f"{p.name}: {bursts}")
