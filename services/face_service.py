"""
Face Service — OpenCV Edition
==============================
Fully serverless-compatible face recognition:
  • Detection  : OpenCV Haar Cascade (built into cv2, no extra files)
  • Encoding   : Normalised 100×100 CLAHE grayscale face → flattened vector
  • Storage    : Neon PostgreSQL (FaceEncoding table) — no pickle files
  • Matching   : Cosine similarity with configurable threshold
  • Cooldown   : In-memory dict (per warm invocation; acceptable for serverless)

Accuracy note: This is lighter than dlib/FaceNet but works on Vercel without
               any native compilation. For higher accuracy swap the encoding
               function with a DNN model loaded from a URL.
"""

import io
import pickle
import logging
import threading
from datetime import datetime, timedelta
from typing import Optional

import cv2
import numpy as np
from PIL import Image

logger = logging.getLogger(__name__)

# ── Load Haar Cascade (bundled with OpenCV, no download needed) ──────────────
_CASCADE_PATH = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
_face_cascade = cv2.CascadeClassifier(_CASCADE_PATH)
if _face_cascade.empty():
    logger.error("Haar cascade failed to load — face detection will not work.")


class FaceService:
    """
    Thread-safe face recognition service backed by Neon PostgreSQL.
    Encodings are loaded fresh per request (NullPool = no connection reuse).
    """

    FACE_SIZE = (100, 100)   # resize target for encoding

    def __init__(self, app=None):
        self._lock = threading.RLock()
        self._cooldowns: dict[str, datetime] = {}
        self.tolerance: float = 0.55
        self.cooldown_seconds: int = 300
        if app:
            self.init_app(app)

    def init_app(self, app):
        self.tolerance = app.config.get("FACE_RECOGNITION_TOLERANCE", 0.55)
        self.cooldown_seconds = app.config.get("ANTI_SPOOF_COOLDOWN_SECONDS", 300)

    # ── Image helpers ─────────────────────────────────────────────────────────

    @staticmethod
    def _bytes_to_bgr(image_bytes: bytes) -> np.ndarray:
        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError("Cannot decode image. Ensure it is a valid PNG/JPG/WEBP.")
        return img

    @staticmethod
    def _detect_faces(img_bgr: np.ndarray) -> list[tuple]:
        """Return list of (x, y, w, h) for each detected face."""
        gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
        faces = _face_cascade.detectMultiScale(
            gray,
            scaleFactor=1.1,
            minNeighbors=5,
            minSize=(60, 60),
            flags=cv2.CASCADE_SCALE_IMAGE,
        )
        return faces.tolist() if len(faces) > 0 else []

    @classmethod
    def _encode_face_region(cls, img_bgr: np.ndarray, x, y, w, h) -> np.ndarray:
        """
        Extract a normalised feature vector from a face bounding box.
        Pipeline: crop → resize → grayscale → CLAHE → L2-normalise flatten.
        """
        face = img_bgr[y:y+h, x:x+w]
        face = cv2.resize(face, cls.FACE_SIZE, interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(face, cv2.COLOR_BGR2GRAY)

        # CLAHE: compensates for variable lighting conditions
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        gray = clahe.apply(gray)

        vec = gray.flatten().astype(np.float32)
        norm = np.linalg.norm(vec)
        return vec / norm if norm > 0 else vec

    # ── Registration ──────────────────────────────────────────────────────────

    def register_employee(self, employee_id: str, image_bytes: bytes) -> int:
        """
        Detect and encode face(s) from the image, persist to DB.
        Returns the total number of encodings stored for this employee.
        """
        from models.database import db, Employee, FaceEncoding

        img = self._bytes_to_bgr(image_bytes)
        faces = self._detect_faces(img)
        if not faces:
            raise ValueError(
                "No face detected in the image. "
                "Ensure the face is clearly visible, well-lit, and front-facing."
            )

        emp = Employee.query.filter_by(employee_id=employee_id).first()
        if not emp:
            raise ValueError(f"Employee '{employee_id}' not found in database.")

        # Keep max 5 encodings per employee
        existing = FaceEncoding.query.filter_by(employee_id=emp.id).all()
        if len(existing) >= 5:
            # Remove oldest
            oldest = sorted(existing, key=lambda e: e.created_at)[0]
            db.session.delete(oldest)

        # Encode the largest detected face
        x, y, w, h = sorted(faces, key=lambda f: f[2] * f[3], reverse=True)[0]
        vec = self._encode_face_region(img, x, y, w, h)

        enc_row = FaceEncoding(
            employee_id=emp.id,
            encoding=pickle.dumps(vec),
        )
        db.session.add(enc_row)
        emp.face_encoded = True
        db.session.commit()

        total = FaceEncoding.query.filter_by(employee_id=emp.id).count()
        logger.info("Registered encoding for employee %s (%d total).", employee_id, total)
        return total

    def remove_employee(self, employee_id: str) -> bool:
        from models.database import db, Employee, FaceEncoding

        emp = Employee.query.filter_by(employee_id=employee_id).first()
        if not emp:
            return False
        deleted = FaceEncoding.query.filter_by(employee_id=emp.id).delete()
        emp.face_encoded = False
        db.session.commit()
        logger.info("Removed %d encodings for employee %s.", deleted, employee_id)
        return deleted > 0

    # ── Recognition ───────────────────────────────────────────────────────────

    def recognize(self, image_bytes: bytes) -> list[dict]:
        """
        Identify face(s) in the image against all enrolled employees.

        Returns list of:
            { employee_id, confidence, location:(x,y,w,h), on_cooldown }
        """
        from models.database import Employee, FaceEncoding

        img = self._bytes_to_bgr(image_bytes)
        faces = self._detect_faces(img)
        if not faces:
            return []

        # Load all encodings from DB
        all_encodings = FaceEncoding.query.join(Employee).filter(
            Employee.is_active == True
        ).all()

        if not all_encodings:
            return [
                {"employee_id": None, "confidence": 0.0,
                 "location": f, "on_cooldown": False}
                for f in faces
            ]

        known_vecs   = [pickle.loads(e.encoding) for e in all_encodings]
        known_emp_ids = [
            Employee.query.get(e.employee_id).employee_id
            for e in all_encodings
        ]

        results = []
        for (x, y, w, h) in faces:
            unknown_vec = self._encode_face_region(img, x, y, w, h)
            result = self._match(unknown_vec, (x, y, w, h),
                                 known_vecs, known_emp_ids)
            results.append(result)

        return results

    def _match(self, unknown_vec, location, known_vecs, known_emp_ids) -> dict:
        """Cosine similarity match."""
        similarities = [
            float(np.dot(unknown_vec, kv))   # both L2-normalised → dot = cosine
            for kv in known_vecs
        ]
        best_idx  = int(np.argmax(similarities))
        best_sim  = similarities[best_idx]

        if best_sim >= self.tolerance:
            emp_id     = known_emp_ids[best_idx]
            on_cooldown = self._is_on_cooldown(emp_id)
            return {
                "employee_id": emp_id,
                "confidence":  round(best_sim, 4),
                "location":    location,
                "on_cooldown": on_cooldown,
            }
        return {
            "employee_id": None,
            "confidence":  round(best_sim, 4),
            "location":    location,
            "on_cooldown": False,
        }

    # ── Cooldown ──────────────────────────────────────────────────────────────

    def _is_on_cooldown(self, employee_id: str) -> bool:
        last = self._cooldowns.get(employee_id)
        if not last:
            return False
        return (datetime.utcnow() - last).total_seconds() < self.cooldown_seconds

    def mark_cooldown(self, employee_id: str):
        self._cooldowns[employee_id] = datetime.utcnow()

    def clear_cooldown(self, employee_id: str):
        self._cooldowns.pop(employee_id, None)

    # ── Annotations ──────────────────────────────────────────────────────────

    @staticmethod
    def draw_annotations(image_bytes: bytes, results: list[dict]) -> bytes:
        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        for r in results:
            x, y, w, h = r["location"]
            color = (0, 200, 80) if r["employee_id"] else (0, 60, 220)
            cv2.rectangle(img, (x, y), (x+w, y+h), color, 2)
            label = (
                f"{r['employee_id']} ({r['confidence']:.0%})"
                if r["employee_id"] else "Unknown"
            )
            cv2.rectangle(img, (x, y+h-28), (x+w, y+h), color, cv2.FILLED)
            cv2.putText(img, label, (x+6, y+h-8),
                        cv2.FONT_HERSHEY_DUPLEX, 0.55, (255,255,255), 1)
        _, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
        return buf.tobytes()

    # ── Info ─────────────────────────────────────────────────────────────────

    @property
    def registered_count(self) -> int:
        try:
            from models.database import Employee
            return Employee.query.filter_by(is_active=True, face_encoded=True).count()
        except Exception:
            return 0

    @property
    def is_available(self) -> bool:
        return not _face_cascade.empty()


face_service = FaceService()
