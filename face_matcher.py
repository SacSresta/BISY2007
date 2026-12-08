"""Consent-based, local face-template extraction and comparison.

LBPH is a lightweight classical recognition method for a demonstration. It is
not suitable for production authentication, identity proofing, or surveillance.
"""

from __future__ import annotations

import base64
import binascii
import re
from dataclasses import dataclass
from io import BytesIO

import cv2
import numpy as np
from PIL import Image, UnidentifiedImageError


class FaceInputError(ValueError):
    """Raised when the supplied image cannot be used for a face comparison."""


@dataclass(frozen=True)
class FaceMatch:
    employee: object
    distance: float


class FaceMatcher:
    algorithm_version = "opencv-lbph-v1"
    max_image_bytes = 1_500_000
    allowed_data_url = re.compile(r"^data:image/(?:jpeg|png|webp);base64,([A-Za-z0-9+/=]+)$")

    @classmethod
    def extract_template(cls, data_url: str) -> bytes:
        match = cls.allowed_data_url.fullmatch(data_url)
        if match is None:
            raise FaceInputError("Upload a JPEG, PNG, or WebP camera image.")
        try:
            image_bytes = base64.b64decode(match.group(1), validate=True)
        except (binascii.Error, ValueError) as exc:
            raise FaceInputError("The camera image could not be decoded.") from exc
        if not image_bytes or len(image_bytes) > cls.max_image_bytes:
            raise FaceInputError("Image must be smaller than 1.5 MB.")

        try:
            with Image.open(BytesIO(image_bytes)) as source:
                if source.width < 100 or source.height < 100:
                    raise FaceInputError(
                        "Image is too small. Use a clear image at least 100 × 100 pixels."
                    )
                if source.width * source.height > 4_000_000:
                    raise FaceInputError("Image dimensions are too large.")
                source.verify()
            with Image.open(BytesIO(image_bytes)) as source:
                gray = np.asarray(source.convert("L"), dtype=np.uint8)
        except FaceInputError:
            raise
        except (UnidentifiedImageError, OSError, ValueError) as exc:
            raise FaceInputError("The uploaded file is not a valid image.") from exc

        detector = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        )
        if detector.empty():
            raise RuntimeError("OpenCV face detector could not be loaded")
        faces = detector.detectMultiScale(
            gray, scaleFactor=1.1, minNeighbors=5, minSize=(80, 80)
        )
        if len(faces) == 0:
            raise FaceInputError(
                "No face detected. Face the camera in even lighting and try again."
            )
        if len(faces) > 1:
            raise FaceInputError("More than one face detected. Capture one person at a time.")

        x, y, width, height = (int(value) for value in faces[0])
        face = gray[y : y + height, x : x + width]
        face = cv2.equalizeHist(cv2.resize(face, (128, 128), interpolation=cv2.INTER_AREA))
        return cls._histogram(face).astype("<f4", copy=False).tobytes()

    @staticmethod
    def _histogram(face: np.ndarray) -> np.ndarray:
        recognizer = cv2.face.LBPHFaceRecognizer_create(
            radius=1, neighbors=8, grid_x=8, grid_y=8
        )
        recognizer.train([face], np.array([0], dtype=np.int32))
        return np.asarray(recognizer.getHistograms()[0], dtype=np.float32).reshape(1, -1)

    @classmethod
    def best_match(cls, probe: bytes, candidates: list[tuple[object, object]]) -> FaceMatch | None:
        if not probe or len(probe) % 4:
            return None
        probe_histogram = (
            np.frombuffer(probe, dtype="<f4")
            .astype(np.float32, copy=False)
            .reshape(1, -1)
        )
        best: FaceMatch | None = None
        for biometric, employee in candidates:
            template = biometric.face_template
            if not template or len(template) != len(probe):
                continue
            stored = (
                np.frombuffer(template, dtype="<f4")
                .astype(np.float32, copy=False)
                .reshape(1, -1)
            )
            distance = float(cv2.compareHist(probe_histogram, stored, cv2.HISTCMP_CHISQR))
            if np.isfinite(distance) and (best is None or distance < best.distance):
                best = FaceMatch(employee=employee, distance=distance)
        return best
