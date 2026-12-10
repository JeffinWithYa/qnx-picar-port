"""Enroll and locate specific demo objects in images from PiCar's camera."""

import argparse
from pathlib import Path
import re


WIDTH = 320
MIN_SCORE = 0.76
CENTER_MIN, CENTER_MAX = 0.26, 0.74
DEFAULT_OBJECTS = Path.home() / "models/picar-mission/objects"


def read_view(cv, path):
    image = cv.imread(str(path), cv.IMREAD_GRAYSCALE)
    if image is None:
        raise ValueError(f"unreadable camera image: {path}")
    height, width = image.shape
    return cv.resize(image, (WIDTH, max(1, round(height * WIDTH / width))), interpolation=cv.INTER_AREA)


def enroll(cv, source, box, label, directory):
    if not re.fullmatch(r"[a-z]+(?: [a-z]+){0,3}", label):
        raise ValueError("use a short lowercase object name")
    x0, y0, x1, y1 = box
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        raise ValueError("box coordinates must increase from 0 to 1")
    image = read_view(cv, source)
    h, w = image.shape
    template = image[round(y0*h):round(y1*h), round(x0*w):round(x1*w)]
    if min(template.shape) < 16 or template.std() < 12:
        raise ValueError("select a larger patch with a distinctive outline or texture")
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (label + ".png")
    ok, encoded = cv.imencode(".png", template)
    if not ok:
        raise ValueError("could not encode reference image")
    with path.open("xb") as output:
        output.write(encoded.tobytes())
    return path


class Objects:
    def __init__(self, directory, scales=(0.70, 0.85, 1.0, 1.18, 1.4)):
        import cv2
        self.cv = cv2
        cv2.setNumThreads(1)
        self.templates = {}
        for path in sorted((*directory.glob("*.png"), *directory.glob("*/*.png"))):
            label = path.stem if path.parent == directory else path.parent.name
            image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
            if (not re.fullmatch(r"[a-z]+(?: [a-z]+){0,3}", label) or image is None
                    or min(image.shape) < 16 or image.std() < 12):
                raise ValueError(f"invalid object reference: {path}")
            self.templates.setdefault(label, []).extend(
                cv2.resize(image, None, fx=s, fy=s, interpolation=cv2.INTER_LINEAR) for s in scales)
        if not self.templates:
            raise ValueError(f"no enrolled objects in {directory}")

    def detect(self, path):
        cv = self.cv
        image = read_view(cv, path)
        return self.detect_gray(image)

    def detect_gray(self, image):
        """Locate enrolled objects in a WIDTH-wide grayscale camera frame."""
        cv = self.cv
        mean, spread = cv.meanStdDev(image)
        if mean.item() < 8 and spread.item() < 8:
            print("Camera view is too dark for object recognition.", flush=True)
            return {}
        found = {}
        for label, templates in self.templates.items():
            peaks = []
            for template in templates:
                h, w = template.shape
                if h > image.shape[0] or w > image.shape[1]:
                    continue
                scores = cv.matchTemplate(image, template, cv.TM_CCOEFF_NORMED)
                for _ in range(2):
                    _, score, _, (x, y) = cv.minMaxLoc(scores)
                    if score < MIN_SCORE:
                        break
                    peaks.append((score, x + w/2, y + h/2, w, h))
                    scores[max(0, y-h//2):y+h//2+1, max(0, x-w//2):x+w//2+1] = -1
            if not peaks:
                continue
            score, cx, cy, w, h = max(peaks)
            multiple = any(abs(x-cx) > w/2 or abs(y-cy) > h/2 for _, x, y, _, _ in peaks)
            x = round(cx / image.shape[1], 3)
            location = "left" if x < CENTER_MIN else "right" if x > CENTER_MAX else "center"
            found[label] = {"position": "ambiguous" if multiple else location,
                            "x": x, "score": round(score, 3),
                            "left": round((cx-w/2)/image.shape[1], 3),
                            "right": round((cx+w/2)/image.shape[1], 3)}
        return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--objects", type=Path, default=DEFAULT_OBJECTS)
    parser.add_argument("--enroll", metavar="NAME", help="save a labeled reference crop")
    parser.add_argument("--box", nargs=4, type=float, metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"))
    args = parser.parse_args()
    if bool(args.enroll) != bool(args.box):
        parser.error("--enroll and --box must be used together")
    if args.enroll:
        import cv2
        print(enroll(cv2, args.image, args.box, args.enroll, args.objects))
    else:
        import json
        print(json.dumps(Objects(args.objects).detect(args.image)))


if __name__ == "__main__":
    main()
