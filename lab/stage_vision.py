"""One continuous viewfinder and evidence for a prop inspection or orchard pass."""

import json
import subprocess
import threading
import time

from lab.mission_vision import Objects, WIDTH
from qnx_picar.stream import read_frame


def travel_pixels(before, after):
    """Median movement of scene features that agree on the camera's motion."""
    import cv2
    import numpy as np
    detector = cv2.ORB_create(nfeatures=500, edgeThreshold=10, patchSize=21, fastThreshold=12)
    def describe(frame):
        gray = cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY)
        return detector.detectAndCompute(cv2.GaussianBlur(gray, (3, 3), .7), None)
    a, desc_a = describe(before)
    b, desc_b = describe(after)
    if desc_a is None or desc_b is None or len(b) < 2:
        return None
    pairs = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(desc_a, desc_b, k=2)
    matches = [p[0] for p in pairs if len(p) == 2 and p[0].distance < .76*p[1].distance]
    if len(matches) < 8:
        return None
    old = np.float32([a[m.queryIdx].pt for m in matches])
    new = np.float32([b[m.trainIdx].pt for m in matches])
    _, inliers = cv2.estimateAffinePartial2D(old, new, method=cv2.RANSAC, ransacReprojThreshold=2.5)
    if inliers is None or inliers.sum() < max(6, .45*len(matches)):
        return None
    return float(np.median(np.linalg.norm((new-old)[inliers.ravel().astype(bool)], axis=1)))


class Camera:
    def __init__(self, helper, unit, snapshot=None):
        import cv2
        import numpy as np
        self.cv, self.np = cv2, np
        self.condition = threading.Condition()
        self.latest = None
        self.error = None
        self.snapshot = snapshot
        self.process = subprocess.Popen([str(helper), str(unit), "-"], stdout=subprocess.PIPE)
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self):
        saved = 0.
        try:
            while True:
                w, h, data = read_frame(self.process.stdout)
                stamp = time.monotonic()
                rgb = self.np.frombuffer(data, dtype="uint8").reshape(h, w, 3)
                small = self.cv.resize(rgb, (WIDTH, max(1, round(h*WIDTH/w))), interpolation=self.cv.INTER_AREA)
                with self.condition:
                    self.latest = stamp, small
                    self.condition.notify_all()
                if self.snapshot and stamp - saved >= 1:
                    path = self.snapshot.with_suffix(".tmp.jpg")
                    if not self.cv.imwrite(str(path), self.cv.cvtColor(small, self.cv.COLOR_RGB2BGR)):
                        raise OSError("failed to encode the monitoring frame")
                    path.replace(self.snapshot)
                    saved = stamp
        except (EOFError, OSError, ValueError) as exc:
            with self.condition:
                self.error = exc
                self.condition.notify_all()

    def frame(self, after):
        with self.condition:
            if not self.condition.wait_for(lambda: self.error or (self.latest and self.latest[0] > after), 4):
                raise TimeoutError("camera produced no new frame")
            if self.error:
                raise OSError("viewfinder stopped") from self.error
            return self.latest

    def close(self):
        self.process.terminate()
        try:
            self.process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        self.reader.join(timeout=2)
        self.process.stdout.close()


class Evidence:
    def __init__(self, objects):
        self.objects = Objects(objects, scales=(.55, .68, .8, .9, 1., 1.1, 1.22, 1.36, 1.52, 1.7, 1.9, 2.12))
        cv = self.objects.cv
        self.markers = cv.aruco.ArucoDetector(cv.aruco.getPredefinedDictionary(cv.aruco.DICT_4X4_50))
        self.green_low, self.green_high = (35, 50, 24), (98, 255, 255)
        profile = objects / "green-hsv.json"
        if profile.exists():
            bounds = json.loads(profile.read_text())
            low, high = bounds["lower"], bounds["upper"]
            if (len(low) != 3 or len(high) != 3 or
                    any(type(a) is not int or type(b) is not int or not 0 <= a <= b <= maximum
                        for a, b, maximum in zip(low, high, (179, 255, 255)))):
                raise ValueError("invalid green HSV bounds")
            self.green_low, self.green_high = tuple(low), tuple(high)
        self.kernel = cv.getStructuringElement(cv.MORPH_RECT, (3, 3))
        self.previous_ids = set()
        self.trees = set()
        self.previous_blobs = []
        self.sightings = 0

    def _green_passes(self, rgb):
        # Count entry into the near viewing band. A return through another aisle
        # can see the same tree again; only numbered markers establish identity.
        cv = self.objects.cv
        h, w = rgb.shape[:2]
        hsv = cv.cvtColor(cv.medianBlur(rgb, 5), cv.COLOR_RGB2HSV)
        mask = cv.inRange(hsv, self.green_low, self.green_high)
        mask[:h//4] = 0
        mask = cv.morphologyEx(mask, cv.MORPH_OPEN, self.kernel)
        mask = cv.morphologyEx(mask, cv.MORPH_CLOSE, self.kernel)
        contours, _ = cv.findContours(mask, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)
        boxes = []
        for contour in contours:
            x, y, bw, bh = cv.boundingRect(contour)
            if (8 <= bw <= w*.45 and bh >= 16 and .18 < bw/bh < 1.45
                    and .2*bw*bh <= cv.contourArea(contour) and x+bw > 4 and x < w-4):
                boxes.append(((x+bw/2)/w, (y+bh)/h))
        old = list(self.previous_blobs)
        current = []
        for x, base in sorted(boxes, key=lambda b: -b[1]):
            matches = [(abs(px-x)+abs(py-base), i) for i, (px, py, _, _, _) in enumerate(old)
                       if abs(px-x) < .16 and abs(py-base) < .20]
            hits, counted = 1, False
            if matches:
                _, index = min(matches)
                _, _, hits, counted, _ = old.pop(index)
                hits += 1
            if not counted and hits >= 2 and base >= .60:
                self.sightings += 1
                counted = True
            current.append((x, base, hits, counted, 0))
        current.extend((x, y, hits, counted, lost+1) for x,y,hits,counted,lost in old if lost < 2)
        self.previous_blobs = current

    def observe(self, rgb, orchard):
        cv = self.objects.cv
        gray = cv.cvtColor(rgb, cv.COLOR_RGB2GRAY)
        found = self.objects.detect_gray(gray)
        if orchard:
            self._green_passes(rgb)
            corners, ids, _ = self.markers.detectMarkers(gray)
            seen = set()
            for box, ident in zip(corners, () if ids is None else ids.ravel()):
                ident = int(ident)
                if ident == 48:
                    found["deer"] = {"x": float(box[0,:,0].mean()/gray.shape[1]), "position": "tagged"}
                elif ident < 40:
                    seen.add(ident)
            self.trees |= seen & self.previous_ids
            self.previous_ids = seen
        return found
