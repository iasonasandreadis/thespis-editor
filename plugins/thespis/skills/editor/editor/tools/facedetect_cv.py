"""Face and eye boxes for sampled frames off a Mac (Claude's cloud), with OpenCV's own face finder.

The stand-in for editor/bin/facedetect (Apple Vision, Mac only): the same command and the same lines, so sfe.py's face
check reads them unchanged.
    python3 facedetect_cv.py frame1.png frame2.png ...
One JSON object per line, per frame, in the order given:
    {"file": "frame1.png", "w": 540, "h": 960, "faces": [{"box": [x, y, w, h], "confidence": 0.8,
                                                          "eye_top": y, "eye_bottom": y}]}
Pixels with a top-left origin, in the frame's own size. A frame it can't read: {"file", "faces": [], "error"}.

The face finder is OpenCV's Haar cascade that ships inside the opencv-python-headless package (cv2.data.haarcascades):
nothing to download. Only OpenCV 4 has them (OpenCV 5 dropped them). setup.py --cloud installs the package into
~/.thespis/editor/py; sfe.py runs this file with that folder on PYTHONPATH. Eyes come from OpenCV's eye cascade inside
the top of the face; when it finds none, the eye band is the face's usual eye line (a little wider than Apple Vision's,
so it errs toward catching a picture over the eyes).
Exit 3 when OpenCV can't be loaded here or has no face finder."""
import json
import sys

DETECT_W = 480        # frames are searched at this width at most (the clean proxy is 540 wide): fast, same faces
MIN_FACE = 0.12       # a face narrower than this share of the frame isn't the talking head (and Haar's small finds are noise)


def cascade(cv2, *names):
    """The first of these Haar finders this OpenCV has, or None (OpenCV 5 dropped them: setup installs 4.x)."""
    where = getattr(getattr(cv2, "data", None), "haarcascades", None)
    if not where or not hasattr(cv2, "CascadeClassifier"):
        return None
    for n in names:
        c = cv2.CascadeClassifier(where + n)
        if not c.empty():
            return c
    return None


def eye_band(cv2, eyes_cc, gray, x, y, w, h):
    """The eyes' top and bottom inside a face box (frame pixels at the search size), or None."""
    top = gray[y:y + int(h * 0.6), x:x + w]
    if eyes_cc is None or top.size == 0:
        return None
    found = eyes_cc.detectMultiScale(top, scaleFactor=1.1, minNeighbors=5, minSize=(max(8, w // 10), max(8, w // 10)),
                                     maxSize=(w // 2, w // 2))
    # an eye's box takes in the lids and brow around it: the eye itself is its middle half
    spans = [(y + ey + eh * 0.25, y + ey + eh * 0.75) for ex, ey, ew, eh in found if ey + eh / 2 < h * 0.55]
    if not spans:
        return None
    return min(s[0] for s in spans), max(s[1] for s in spans)


def frame(cv2, faces_cc, eyes_cc, path):
    out = {"file": path, "faces": []}
    img = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
    if img is None:
        out["error"] = "unreadable"
        return out
    H, W = img.shape[:2]
    out["w"], out["h"] = W, H
    k = min(1.0, DETECT_W / W)
    gray = cv2.resize(img, (max(1, round(W * k)), max(1, round(H * k))), interpolation=cv2.INTER_AREA) if k < 1 else img
    gray = cv2.equalizeHist(gray)
    side = max(24, int(gray.shape[1] * MIN_FACE))
    boxes, hits = faces_cc.detectMultiScale2(gray, scaleFactor=1.1, minNeighbors=5, minSize=(side, side))
    px = lambda v: round(float(v) / k, 1)  # back to the frame's own pixels
    for (x, y, w, h), n in zip(boxes, hits):
        band = eye_band(cv2, eyes_cc, gray, int(x), int(y), int(w), int(h))
        if band is None:  # the eye line of a Haar face box: about 30-45 % down from its top
            band = (y + h * 0.30, y + h * 0.45)
        # Haar gives no probability: how many overlapping finds agreed, as a rough 0-1 score
        out["faces"].append({"box": [px(x), px(y), px(w), px(h)], "confidence": round(min(1.0, float(n) / 30), 3),
                             "eye_top": px(band[0]), "eye_bottom": px(band[1])})
    return out


def main(argv):
    try:
        import cv2
    except Exception as e:  # not installed, or its libraries are missing on this computer
        print(f"error: OpenCV isn't usable here ({e})", file=sys.stderr)
        return 3
    faces_cc = cascade(cv2, "haarcascade_frontalface_alt2.xml", "haarcascade_frontalface_default.xml")
    if faces_cc is None:
        print("error: OpenCV's face finder isn't in this install", file=sys.stderr)
        return 3
    eyes_cc = cascade(cv2, "haarcascade_eye.xml")
    for path in argv:
        print(json.dumps(frame(cv2, faces_cc, eyes_cc, path)), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
