from abc import ABC, abstractmethod
import logging
from pathlib import Path
from typing import Optional
import cv2
import numpy as np

from .config import ModelConfig

logger = logging.getLogger("smart_scale.classifier")


class BaseFeatureExtractor(ABC):
    @abstractmethod
    def extract(self, frame: np.ndarray, weight_g: float, image_size: int = 224) -> np.ndarray:
        """Converts BGR frame to a 2D float32 array of shape (1, n_raw_features)."""


class ClassicalFeatureExtractor(BaseFeatureExtractor):
    """Exact 2,048-dim feature pipeline: Color HSV (256) + LBP (28) + HOG (1,764)."""

    def __init__(self) -> None:
        from skimage.feature import local_binary_pattern

        self._lbp = local_binary_pattern
        self._hog = cv2.HOGDescriptor((128, 128), (32, 32), (16, 16), (16, 16), 9)

    @staticmethod
    def _preprocess(bgr: np.ndarray, size: int = 224, pad_value: int = 114) -> np.ndarray:
        """Letterbox resize BGR -> RGB (size x size) with gray=114 padding."""
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        h, w = rgb.shape[:2]
        scale = size / max(h, w)
        new_w = max(1, int(round(w * scale)))
        new_h = max(1, int(round(h * scale)))
        interp = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_LINEAR
        resized = cv2.resize(rgb, (new_w, new_h), interpolation=interp)

        canvas = np.full((size, size, 3), pad_value, dtype=np.uint8)
        top = (size - new_h) // 2
        left = (size - new_w) // 2
        canvas[top : top + new_h, left : left + new_w] = resized
        return canvas

    @staticmethod
    def _color_features(img: np.ndarray, mask: np.ndarray) -> np.ndarray:
        hsv = cv2.cvtColor(img, cv2.COLOR_RGB2HSV)
        q1, q3 = img.shape[0] // 4, (3 * img.shape[0]) // 4  # 56:168 for 224
        center = np.zeros_like(mask)
        center[q1:q3, q1:q3] = mask[q1:q3, q1:q3]
        hists = [
            cv2.calcHist([hsv], [0, 1, 2], m, [8, 4, 4], [0, 180, 0, 256, 0, 256]).ravel()
            / max(1, int(m.sum()))
            for m in (mask, center)
        ]
        return np.sqrt(np.concatenate(hists))

    def _texture_features(self, gray: np.ndarray, mask: np.ndarray) -> np.ndarray:
        result = []
        for points, radius in [(8, 1), (16, 2)]:
            lbp = self._lbp(gray, points, radius, "uniform")[mask > 0]
            result.append(np.bincount(lbp.astype(int), minlength=points + 2) / max(1, len(lbp)))
        return np.concatenate(result)

    def _shape_features(self, gray: np.ndarray) -> np.ndarray:
        return self._hog.compute(cv2.resize(gray, (128, 128), interpolation=cv2.INTER_AREA)).ravel()

    def extract(self, frame: np.ndarray, weight_g: float, image_size: int = 224) -> np.ndarray:
        img = self._preprocess(frame, size=image_size)
        gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
        mask = (img != 114).any(axis=2).astype(np.uint8)
        vec = np.concatenate([
            self._color_features(img, mask),
            self._texture_features(gray, mask),
            self._shape_features(gray),
        ]).astype(np.float32)
        return vec.reshape(1, -1)


class BaseClassifier(ABC):
    @property
    def model_name(self) -> str:
        return self.__class__.__name__

    def warmup(self) -> None:
        """Optional warm-up pass at startup."""

    @abstractmethod
    def predict(self, frame: np.ndarray, weight_g: float) -> tuple[str, float]:
        """Returns (label, confidence)."""


class DummyClassifier(BaseClassifier):
    @property
    def model_name(self) -> str:
        return "dummy"

    def predict(self, frame: np.ndarray, weight_g: float) -> tuple[str, float]:
        return "apple_dummy", 0.99


class SklearnJoblibClassifier(BaseClassifier):
    def __init__(self, cfg: ModelConfig, extractor: BaseFeatureExtractor):
        import joblib
        import sklearn

        model_path = Path(cfg.model_path)
        if not model_path.exists():
            raise FileNotFoundError(f"Joblib model not found: {model_path.resolve()}")

        self._cfg = cfg
        self._model_name = model_path.name
        self._extractor = extractor
        try:
            loaded = joblib.load(model_path)
        except Exception as exc:
            raise RuntimeError(
                f"Failed to load '{model_path.name}' with scikit-learn {sklearn.__version__}: {exc}"
            ) from exc

        self._columns: Optional[np.ndarray] = None
        self._image_size: int = 224
        self._label_names: Optional[list[str]] = None
        self._model = None
        self._vote_models: Optional[dict] = None
        self._tie_breaker: Optional[str] = None
        self._model_classes: list = []

        if isinstance(loaded, dict):
            self._image_size = int(loaded.get("size", 224))

            if loaded.get("columns") is not None:
                self._columns = np.asarray(loaded["columns"], dtype=int)

            if loaded.get("classes") is not None:
                self._label_names = [str(c) for c in loaded["classes"]]

            saved_ver = loaded.get("sklearn")
            if saved_ver and saved_ver != sklearn.__version__:
                logger.warning(
                    "Model trained with scikit-learn %s, runtime has %s.",
                    saved_ver,
                    sklearn.__version__,
                )

            if "models" in loaded and isinstance(loaded["models"], dict):
                if not loaded["models"]:
                    raise ValueError("Joblib dict 'models' is empty.")
                self._vote_models = loaded["models"]
                self._tie_breaker = loaded.get("tie_breaker")
                first_model = next(iter(self._vote_models.values()))
                if hasattr(first_model, "classes_"):
                    self._model_classes = list(first_model.classes_)
                display_classes = (
                    self._label_names if self._label_names is not None else [str(c) for c in self._model_classes]
                )
                logger.info(
                    "Loaded vote ensemble '%s' | size=%d | selected_cols=%s | sub_models=%s | tie_breaker=%s | classes=%s",
                    model_path.name,
                    self._image_size,
                    len(self._columns) if self._columns is not None else "all",
                    list(self._vote_models.keys()),
                    self._tie_breaker,
                    display_classes,
                )
            elif "model" in loaded:
                self._model = loaded["model"]
            else:
                raise ValueError(f"Joblib dict missing 'model'/'models' key. Found keys: {list(loaded.keys())}")
        else:
            self._model = loaded

        if self._vote_models is None:
            if not hasattr(self._model, "classes_"):
                raise ValueError("Loaded model has no 'classes_' attribute.")

            self._model_classes = list(self._model.classes_)
            display_classes = (
                self._label_names if self._label_names is not None else [str(c) for c in self._model_classes]
            )
            logger.info(
                "Loaded sklearn model '%s' | size=%d | selected_cols=%s | classes=%s",
                model_path.name,
                self._image_size,
                len(self._columns) if self._columns is not None else "all",
                display_classes,
            )

    @property
    def model_name(self) -> str:
        return self._model_name

    def _map_class_to_label(self, raw_class) -> str:
        if self._label_names is not None and isinstance(raw_class, (int, np.integer)):
            idx = int(raw_class)
            if 0 <= idx < len(self._label_names):
                return self._label_names[idx]
        return str(raw_class)

    def _prepare_features(self, frame: np.ndarray, weight_g: float) -> np.ndarray:
        raw_features = self._extractor.extract(frame, weight_g, image_size=self._image_size)
        if raw_features.ndim == 1:
            raw_features = raw_features.reshape(1, -1)

        if self._columns is not None:
            max_col = int(np.max(self._columns))
            if raw_features.shape[1] <= max_col:
                raise ValueError(
                    f"Extractor returned {raw_features.shape[1]} features, "
                    f"but bundle['columns'] indexes up to {max_col}."
                )
            return raw_features[:, self._columns]

        return raw_features

    def warmup(self) -> None:
        dummy_frame = np.zeros((480, 640, 3), dtype=np.uint8)
        features = self._prepare_features(dummy_frame, 0.0)

        if self._vote_models is not None:
            for name, m in self._vote_models.items():
                expected = getattr(m, "n_features_in_", None)
                if expected is not None and features.shape[1] != expected:
                    raise ValueError(
                        f"Feature mismatch in '{name}': got {features.shape[1]} features, model expects {expected}."
                    )
        else:
            expected = getattr(self._model, "n_features_in_", None)
            if expected is not None and features.shape[1] != expected:
                raise ValueError(
                    f"Feature mismatch: got {features.shape[1]} features, model expects {expected}."
                )

        self.predict(dummy_frame, 0.0)
        logger.info("Sklearn classifier warm-up complete (n_features=%d).", features.shape[1])

    def _predict_vote(self, features: np.ndarray) -> tuple[str, float]:
        from collections import Counter

        votes: dict[str, str] = {}
        raw_preds: dict[str, int] = {}
        for name, model in self._vote_models.items():
            pred = model.predict(features)[0]
            label = self._map_class_to_label(pred)
            votes[name] = label
            raw_preds[name] = int(pred) if isinstance(pred, (int, np.integer)) else 0

        counts = Counter(votes.values())
        top_count = max(counts.values())
        tied_labels = [lbl for lbl, cnt in counts.items() if cnt == top_count]

        if len(tied_labels) == 1:
            winner = tied_labels[0]
        elif self._tie_breaker and self._tie_breaker in votes and votes[self._tie_breaker] in tied_labels:
            winner = votes[self._tie_breaker]
        else:
            winner = tied_labels[0]

        confidence = top_count / len(self._vote_models)
        logger.info("Vote breakdown: %s -> winner=%s (%d/%d, conf=%.2f)",
                    votes, winner, top_count, len(self._vote_models), confidence)

        if confidence < self._cfg.confidence_threshold:
            return "unknown", round(confidence, 4)

        return winner, round(confidence, 4)

    def predict(self, frame: np.ndarray, weight_g: float) -> tuple[str, float]:
        features = self._prepare_features(frame, weight_g)

        if self._vote_models is not None:
            return self._predict_vote(features)

        if hasattr(self._model, "predict_proba"):
            probs = self._model.predict_proba(features)[0]
            best_idx = int(np.argmax(probs))
            confidence = float(probs[best_idx])
            label = self._map_class_to_label(self._model_classes[best_idx])
        else:
            pred = self._model.predict(features)[0]
            label = self._map_class_to_label(pred)
            confidence = 1.0

        if confidence < self._cfg.confidence_threshold:
            return "unknown", round(confidence, 4)

        return label, round(confidence, 4)


def create_classifier(cfg: ModelConfig) -> BaseClassifier:
    kind = cfg.type.lower().strip()
    if kind == "dummy":
        return DummyClassifier()
    if kind == "sklearn":
        return SklearnJoblibClassifier(cfg, extractor=ClassicalFeatureExtractor())
    raise ValueError(f"Unsupported model type '{cfg.type}'. Use 'dummy' or 'sklearn'.")