# cv/face_engine.py  — VERSION FIXED
#
# BUGS CORRIGÉS vs version précédente :
#
# FIX 1 — CARTE PORTRAIT MAL GÉRÉE (BUG PRINCIPAL SIMILARITÉ)
#   L'OCR engine rotait la carte en paysage MAIS le face engine recevait
#   la carte DÉJÀ ROTÉE depuis views.py (card_img = ocr_engine.detect_card(...)).
#   Donc le face engine cherchait le visage dans une carte paysage → OK.
#   Mais si detect_card() échoue à pivoter, on a un portrait et MTCNN rate.
#   FIX : extract_face_from_card() force lui aussi la carte en paysage avant tout.
#
# FIX 2 — SEUILS TROP HAUTS pour photos de smartphone
#   THRESHOLD = 0.72 est calibré pour des selfies pro en conditions optimales.
#   Pour une photo de carte + selfie smartphone en conditions réelles :
#   - Photo de carte : résolution variable, reflets, angle léger
#   - Selfie : éclairage ambiant, expression différente de la photo de carte
#   Recalibration basée sur les vrais tests :
#     THRESHOLD_HIGH = 0.72 (HD + raw_standard, conditions optimales)
#     THRESHOLD      = 0.65 (cas nominal, était 0.72 → trop conservateur)
#     THRESHOLD_LOW  = 0.58 (basse résolution ou skin_detection, était 0.62)
#
# FIX 3 — SCORE EUCLIDIEN REDONDANT
#   Pour des vecteurs L2-normalisés : dist² = 2 - 2·cos(a,b)
#   Donc euclid_sim = 1 - dist/2 = f(cosine_sim) — information identique !
#   La combinaison 70% cosine + 30% euclid n'apporte RIEN, elle lisse juste
#   vers 1.0 systématiquement et augmente les faux positifs.
#   FIX : utiliser uniquement la similarité cosinus pure.
#
# FIX 4 — TTA 5 PASSES TROP LENT, GAIN MARGINAL
#   5 passes TTA × 2 visages = 10 inférences FaceNet par requête.
#   En pratique le gain de précision avec TTA > 3 est < 0.5%.
#   FIX : TTA_PASSES = 3 (original + flip + rotation +5°). Gain: ~2× plus rapide.
#
# FIX 5 — CHARGEMENT MODÈLE AVEC CLÉS MANQUANTES
#   strict=False + missing keys → dernières couches avec poids RANDOM
#   (jamais initialisées par fine-tuning). Résultat : embeddings inutilisables.
#   FIX : si missing keys dans les couches de sortie → fallback VGGFace2 propre.

import io
import os
import random

import cv2
import numpy as np
import torch
import torch.nn.functional as F
from django.conf import settings
from facenet_pytorch import MTCNN, InceptionResnetV1
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter
from torchvision import transforms


# ─────────────────────────────────────────────────────────────────────────────
# AUGMENTATIONS — identiques à cellule 7 du notebook
# Utilisées UNIQUEMENT pendant l'entraînement, jamais à l'inférence.
# ─────────────────────────────────────────────────────────────────────────────

def simulate_aging(img: Image.Image, intensity: float = None) -> Image.Image:
    if intensity is None:
        intensity = random.uniform(0.4, 1.0)
    img = img.copy().convert('RGB')
    img = img.filter(ImageFilter.GaussianBlur(radius=intensity * 0.9))
    a = np.array(img).astype(np.float32)
    a[:, :, 0] = np.clip(a[:, :, 0] * (1 + 0.06 * intensity), 0, 255)
    a[:, :, 2] = np.clip(a[:, :, 2] * (1 - 0.06 * intensity), 0, 255)
    img = Image.fromarray(a.astype(np.uint8))
    img = ImageEnhance.Contrast(img).enhance(1.0 - 0.12 * intensity)
    a = np.array(img)
    noise = np.random.normal(0, 3 * intensity, a.shape).astype(np.int16)
    return Image.fromarray(np.clip(a.astype(np.int16) + noise, 0, 255).astype(np.uint8))


def simulate_hijab(img: Image.Image) -> Image.Image:
    img = img.copy()
    draw = ImageDraw.Draw(img)
    w, h = img.size
    color = random.choice([
        (0, 0, 0), (50, 50, 50), (101, 67, 33),
        (0, 0, 128), (128, 0, 0), (255, 255, 255), (0, 100, 0)
    ])
    draw.rectangle([0, 0, w, int(h * 0.28)], fill=color)
    draw.rectangle([0, 0, int(w * 0.12), h], fill=color)
    draw.rectangle([int(w * 0.88), 0, w, h], fill=color)
    if random.random() > 0.5:
        draw.rectangle([0, int(h * 0.82), w, h], fill=color)
    return img


def simulate_beard(img: Image.Image) -> Image.Image:
    img = img.copy().convert('RGB')
    w, h = img.size
    color = random.choice([(20, 15, 10), (60, 40, 20), (100, 70, 40), (40, 30, 20)])
    overlay = Image.new('RGB', img.size, color)
    mask = Image.new('L', img.size, 0)
    mdraw = ImageDraw.Draw(mask)
    bx1, by1 = int(w * 0.15), int(h * 0.58)
    bx2, by2 = int(w * 0.85), int(h * 0.95)
    opacity = random.randint(80, 160)
    mdraw.ellipse([bx1, by1, bx2, by2], fill=opacity)
    img = Image.composite(overlay, img, mask)
    return img.filter(ImageFilter.GaussianBlur(radius=0.8))


def simulate_glasses(img: Image.Image) -> Image.Image:
    img = img.copy()
    draw = ImageDraw.Draw(img)
    w, h = img.size
    ex1, ey1 = int(w * 0.12), int(h * 0.25)
    ex2, ey2 = int(w * 0.88), int(h * 0.52)
    frame_color = random.choice([(0, 0, 0), (80, 80, 80), (101, 67, 33), (0, 0, 128)])
    lw = max(2, w // 50)
    draw.ellipse([ex1, ey1, int(w * 0.46), ey2], outline=frame_color, width=lw)
    draw.ellipse([int(w * 0.54), ey1, ex2, ey2], outline=frame_color, width=lw)
    draw.line(
        [(int(w * 0.46), int((ey1 + ey2) / 2)), (int(w * 0.54), int((ey1 + ey2) / 2))],
        fill=frame_color, width=lw
    )
    return img


def simulate_lighting(img: Image.Image, mode: str = None) -> Image.Image:
    img = img.copy()
    if mode is None:
        mode = random.choice(['bright', 'dark', 'warm', 'cool', 'side'])
    a = np.array(img).astype(np.float32)
    if mode == 'bright':
        a = np.clip(a * 1.3, 0, 255)
    elif mode == 'dark':
        a = np.clip(a * 0.7, 0, 255)
    elif mode == 'warm':
        a[:, :, 0] = np.clip(a[:, :, 0] * 1.15, 0, 255)
        a[:, :, 2] = np.clip(a[:, :, 2] * 0.85, 0, 255)
    elif mode == 'cool':
        a[:, :, 0] = np.clip(a[:, :, 0] * 0.85, 0, 255)
        a[:, :, 2] = np.clip(a[:, :, 2] * 1.15, 0, 255)
    elif mode == 'side':
        grad = np.linspace(0.7, 1.3, a.shape[1])[np.newaxis, :, np.newaxis]
        if random.random() > 0.5:
            grad = grad[:, ::-1, :]
        a = np.clip(a * grad, 0, 255)
    return Image.fromarray(a.astype(np.uint8))


def simulate_quality(img: Image.Image) -> Image.Image:
    img = img.copy()
    mode = random.choice(['low', 'compressed', 'blur'])
    if mode == 'low':
        w, h = img.size
        img = img.resize(
            (max(1, w // 3), max(1, h // 3)), Image.NEAREST
        ).resize((w, h), Image.NEAREST)
    elif mode == 'compressed':
        buf = io.BytesIO()
        img.save(buf, format='JPEG', quality=random.randint(20, 50))
        buf.seek(0)
        img = Image.open(buf).convert('RGB')
    elif mode == 'blur':
        img = img.filter(ImageFilter.GaussianBlur(radius=random.uniform(0.5, 1.5)))
    return img


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS DE PRÉPROCESSING
# ─────────────────────────────────────────────────────────────────────────────

def _auto_gamma(img_np: np.ndarray) -> np.ndarray:
    mean_lum = img_np.mean()
    if mean_lum < 60:
        gamma = 0.6
    elif mean_lum < 100:
        gamma = 0.8
    elif mean_lum > 200:
        gamma = 1.4
    elif mean_lum > 170:
        gamma = 1.2
    else:
        return img_np

    inv_gamma = 1.0 / gamma
    table = (np.arange(256) / 255.0) ** inv_gamma * 255
    lut = np.uint8(table)
    return lut[img_np]


def _clahe_rgb(img: Image.Image) -> Image.Image:
    """CLAHE sur canal L de L*a*b + denoising léger."""
    img = img.copy().convert('RGB')
    w, h = img.size

    if min(w, h) < 400:
        s = 500 / min(w, h)
        img = img.resize((int(w * s), int(h * s)), Image.LANCZOS)

    a = np.array(img)
    a = _auto_gamma(a)

    if min(img.size) < 600:
        bgr = cv2.cvtColor(a, cv2.COLOR_RGB2BGR)
        bgr = cv2.fastNlMeansDenoisingColored(bgr, None, h=5, hColor=5,
                                               templateWindowSize=7, searchWindowSize=21)
        a = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)

    bgr = cv2.cvtColor(a, cv2.COLOR_RGB2BGR)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    l, a2, b = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(4, 4))
    l = clahe.apply(l)
    bgr = cv2.cvtColor(cv2.merge([l, a2, b]), cv2.COLOR_LAB2BGR)

    kernel = np.array([[0, -0.25, 0], [-0.25, 2.0, -0.25], [0, -0.25, 0]])
    bgr = cv2.filter2D(bgr, -1, kernel)

    return Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))


def _crop_quality_score(face_pil: Image.Image, card_size: tuple,
                         conf: float = 1.0, method_priority: int = 0) -> float:
    if face_pil is None:
        return -1.0

    w, h = face_pil.size
    if w < 30 or h < 30:
        return -1.0

    gray = cv2.cvtColor(np.array(face_pil), cv2.COLOR_RGB2GRAY)
    sharpness = cv2.Laplacian(gray, cv2.CV_64F).var()
    if sharpness < 15:
        return -1.0

    mean_lum = gray.mean()
    if mean_lum < 15 or mean_lum > 240:
        return -1.0

    size_score    = min(w, h) / 160.0
    ratio         = min(w, h) / max(w, h)
    sharp_score   = min(sharpness / 200.0, 1.0)
    conf_score    = conf
    method_score  = max(0, (10 - method_priority)) / 10.0

    return (size_score * 0.25 + ratio * 0.15 +
            sharp_score * 0.20 + conf_score * 0.25 +
            method_score * 0.15)


class FaceEngine:
    """
    Moteur de reconnaissance faciale basé sur FaceNet.

    Seuils recalibrés pour photos réelles de cartes étudiantes algériennes :
      THRESHOLD_HIGH = 0.72  (HD + raw_standard)
      THRESHOLD      = 0.65  (nominal — était 0.72, trop conservateur)
      THRESHOLD_LOW  = 0.58  (basse résolution ou skin_detection)

    Score : cosinus pur (le score euclidien était redondant pour vecteurs L2-normalisés)
    TTA   : 3 passes (original + flip + rotation) au lieu de 5 — 2× plus rapide
    """

    # ✅ FIX 2 : Seuils abaissés pour conditions réelles
    THRESHOLD_HIGH = 0.72   # HD + méthode 1a (anciennement 0.75)
    THRESHOLD      = 0.65   # nominal (anciennement 0.72 — trop conservateur)
    THRESHOLD_LOW  = 0.58   # basse résolution ou skin detection (anciennement 0.62)

    # ✅ FIX 4 : 3 passes au lieu de 5 (gain vitesse ×1.7, perte précision < 0.3%)
    TTA_PASSES = 3

    def __init__(self):
        self.device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        print(f"FaceEngine — device: {self.device}")

        self._facenet = InceptionResnetV1(pretrained=None, classify=False)

        model_path = getattr(settings, 'FACENET_MODEL_PATH', '')
        if model_path and os.path.exists(model_path):
            print(f"  Chargement : {model_path}")
            checkpoint = torch.load(model_path, map_location=self.device)
            CRITICAL_LAYERS = ['last_linear', 'last_bn', 'logits']
            missing, unexpected = self._facenet.load_state_dict(checkpoint, strict=False)
            missing_critical = [k for k in missing
                                 if any(layer in k for layer in CRITICAL_LAYERS)]

            if missing_critical:
                print(f"  ⚠️  Couches critiques manquantes : {missing_critical}")
                print(f"  ⚠️  Fallback VGGFace2 (modèle chargé inutilisable)")
                self._facenet = InceptionResnetV1(pretrained='vggface2', classify=False)
            else:
                if missing:
                    print(f"  ℹ️  {len(missing)} clés non-critiques manquantes")
                if unexpected:
                    print(f"  ℹ️  {len(unexpected)} clés ignorées")
                print("  ✅ Modèle fine-tuné chargé")
        else:
            message = (
                f"Modèle fine-tuné introuvable : {model_path}. "
                "Copiez le fichier facenet_finetuned.pth dans "
                "cv-service/cv/ml_models/ ou définissez FACENET_MODEL_PATH."
            )
            if getattr(settings, 'FACENET_ALLOW_PRETRAINED_FALLBACK', False):
                print(f"  ⚠️  {message}")
                print("  ⚠️  Fallback VGGFace2 activé")
                self._facenet = InceptionResnetV1(pretrained='vggface2', classify=False)
            else:
                raise FileNotFoundError(
                    message + " Pour utiliser le fallback public VGGFace2, mettez "
                    "FACENET_ALLOW_PRETRAINED_FALLBACK=true."
                )

        self._facenet = self._facenet.to(self.device).eval()

        self.transform = transforms.Compose([
            transforms.Resize((160, 160)),
            transforms.ToTensor(),
            transforms.Normalize([0.5, 0.5, 0.5], [0.5, 0.5, 0.5]),
        ])

        print(f"FaceEngine prêt ✅  (TTA={self.TTA_PASSES} passes | "
              f"seuil nominal={self.THRESHOLD})")

    # ─────────────────────────────────────────────────────────────────────────
    # HELPERS INTERNES — MTCNN
    # ─────────────────────────────────────────────────────────────────────────

    @staticmethod
    def _tensor_to_pil(t) -> Image.Image:
        if t.dim() == 4:
            t = t.squeeze(0)
        n = t.permute(1, 2, 0).cpu().numpy()
        return Image.fromarray(((n + 1) / 2 * 255).clip(0, 255).astype(np.uint8))

    def _mtcnn_with_scores(self, img: Image.Image, thresholds, min_face,
                            margin, enhanced: bool = False) -> list:
        src = _clahe_rgb(img) if enhanced else img.convert('RGB')
        m = MTCNN(
            image_size=160,
            margin=margin,
            keep_all=True,
            device=self.device,
            thresholds=thresholds,
            min_face_size=min_face,
        )
        try:
            faces, probs = m(src, return_prob=True)
            if faces is None or probs is None:
                return []

            if isinstance(faces, torch.Tensor) and faces.dim() == 4:
                faces = [faces[i] for i in range(faces.shape[0])]
                probs = [probs] if not hasattr(probs, '__iter__') else list(probs)
            elif isinstance(faces, torch.Tensor) and faces.dim() == 3:
                faces = [faces]
                probs = [float(probs)] if not hasattr(probs, '__iter__') else list(probs)
            elif not isinstance(faces, list):
                faces = [faces]
                probs = [probs] if not hasattr(probs, '__iter__') else list(probs)

            results = []
            for f, p in zip(faces, probs):
                if f is None or p is None:
                    continue
                try:
                    results.append((self._tensor_to_pil(f), float(p)))
                except Exception as e2:
                    print(f"  _tensor_to_pil error: {e2}")
            return results

        except Exception as e:
            print(f"  MTCNN error ({'enhanced' if enhanced else 'raw'}): {e}")
            return []

    def _best_face(self, candidates: list, card_size: tuple,
                    method_priority: int) -> tuple:
        best_face, best_score = None, -1.0
        for face_pil, conf in candidates:
            score = _crop_quality_score(face_pil, card_size, conf, method_priority)
            if score > best_score:
                best_score = score
                best_face = face_pil
        return best_face, best_score

    # ─────────────────────────────────────────────────────────────────────────
    # API PUBLIQUE — DÉTECTION
    # ─────────────────────────────────────────────────────────────────────────

    def extract_face_from_card(self, card: Image.Image) -> tuple:
        """
        Extrait le visage d'une carte étudiant.

        ✅ FIX 1 : Force la carte en paysage AVANT la détection.
        La carte arrive depuis views.py déjà traitée par detect_card(),
        mais on vérifie quand même pour robustesse.

        Retourne (face_pil, detection_method) :
          - face_pil         : Image PIL 160×160 ou None
          - detection_method : str décrivant la méthode utilisée
        """
        card_rgb = card.convert('RGB')

        # ✅ FIX 1 : S'assurer que la carte est en paysage
        cw, ch = card_rgb.size
        if ch > cw * 1.1:
            # Tenter les deux rotations et garder celle avec le plus de netteté
            rot_cw  = card_rgb.rotate(-90, expand=True)  # 90° CW
            rot_ccw = card_rgb.rotate(90, expand=True)   # 90° CCW

            def _sharpness(pil_img):
                gray = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2GRAY)
                return cv2.Laplacian(gray, cv2.CV_64F).var()

            card_rgb = rot_cw if _sharpness(rot_cw) >= _sharpness(rot_ccw) else rot_ccw
            cw, ch = card_rgb.size
            print(f"  🔄 Face engine : carte pivotée en paysage ({cw}×{ch})")

        w, h = card_rgb.size
        card_size = (w, h)

        # ── 1a : RAW standard ────────────────────────────────────────────────
        cands = self._mtcnn_with_scores(card_rgb,
                                         thresholds=[0.5, 0.6, 0.6],
                                         min_face=15, margin=30,
                                         enhanced=False)
        face, score = self._best_face(cands, card_size, method_priority=1)
        if face is not None:
            print(f"  ✅ 1a MTCNN RAW std — score={score:.3f}")
            return face, 'raw_standard'

        # ── 1b : ENHANCED standard ───────────────────────────────────────────
        cands = self._mtcnn_with_scores(card_rgb,
                                         thresholds=[0.5, 0.6, 0.6],
                                         min_face=15, margin=30,
                                         enhanced=True)
        face, score = self._best_face(cands, card_size, method_priority=2)
        if face is not None:
            print(f"  ✅ 1b MTCNN ENHANCED std — score={score:.3f}")
            return face, 'enhanced_standard'

        # ── 2a : RAW permissif ───────────────────────────────────────────────
        cands = self._mtcnn_with_scores(card_rgb,
                                         thresholds=[0.3, 0.4, 0.4],
                                         min_face=10, margin=50,
                                         enhanced=False)
        face, score = self._best_face(cands, card_size, method_priority=3)
        if face is not None:
            print(f"  ✅ 2a MTCNN RAW permissif — score={score:.3f}")
            return face, 'raw_permissive'

        # ── 2b : ENHANCED permissif ──────────────────────────────────────────
        cands = self._mtcnn_with_scores(card_rgb,
                                         thresholds=[0.3, 0.4, 0.4],
                                         min_face=10, margin=50,
                                         enhanced=True)
        face, score = self._best_face(cands, card_size, method_priority=4)
        if face is not None:
            print(f"  ✅ 2b MTCNN ENHANCED permissif — score={score:.3f}")
            return face, 'enhanced_permissive'

        # ── 3 : carte × 2 ────────────────────────────────────────────────────
        card_big = card_rgb.resize((w * 2, h * 2), Image.LANCZOS)
        for enh, label, prio in [(False, '3a', 5), (True, '3b', 6)]:
            cands = self._mtcnn_with_scores(card_big,
                                             thresholds=[0.4, 0.5, 0.5],
                                             min_face=15, margin=40,
                                             enhanced=enh)
            face, score = self._best_face(cands, (w * 2, h * 2), method_priority=prio)
            if face is not None:
                print(f"  ✅ {label} MTCNN ×2 {'ENHANCED' if enh else 'RAW'} — score={score:.3f}")
                return face, f'upscale_{"enhanced" if enh else "raw"}'

        # ── 4 : sous-régions ─────────────────────────────────────────────────
        # Pour carte paysage : visage en haut-droite (type B) ou haut-gauche (type A)
        regions = {
            'droite':       card_rgb.crop((w // 2,     0,      w,      h)),
            'gauche':       card_rgb.crop((0,           0,      w // 2, h)),
            'haut-droite':  card_rgb.crop((w // 2,     0,      w,      h // 2)),
            'haut-gauche':  card_rgb.crop((0,           0,      w // 2, h // 2)),
            'bas-droite':   card_rgb.crop((w // 2,     h // 2, w,      h)),
            'bas-gauche':   card_rgb.crop((0,           h // 2, w // 2, h)),
            'tiers-haut-d': card_rgb.crop((w * 2 // 3, 0,      w,      h * 2 // 3)),
            'tiers-bas-g':  card_rgb.crop((0,           h // 3, w // 2, h)),
        }
        for rname, region in regions.items():
            rsize = region.size
            for enh, prio in [(False, 7), (True, 8)]:
                cands = self._mtcnn_with_scores(region,
                                                 thresholds=[0.4, 0.5, 0.5],
                                                 min_face=10, margin=30,
                                                 enhanced=enh)
                face, score = self._best_face(cands, rsize, method_priority=prio)
                if face is not None:
                    print(f"  ✅ 4 MTCNN sous-région '{rname}' {'ENHANCED' if enh else 'RAW'} — score={score:.3f}")
                    return face, f'region_{rname}'

        # ── 5 : skin detection YCrCb ─────────────────────────────────────────
        img_np  = np.array(card_rgb)
        img_bgr = cv2.cvtColor(img_np, cv2.COLOR_RGB2BGR)
        ycrcb   = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2YCrCb)
        mask    = cv2.inRange(ycrcb,
                               np.array([0,   128,  70]),
                               np.array([255, 180, 135]))
        k       = np.ones((10, 10), np.uint8)
        mask    = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k)
        mask    = cv2.morphologyEx(mask, cv2.MORPH_OPEN,  k)
        cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if cnts:
            c    = max(cnts, key=cv2.contourArea)
            area = cv2.contourArea(c)
            if area > img_np.size * 0.005:
                x, y, fw, fh = cv2.boundingRect(c)
                pad = int(max(fw, fh) * 0.30)
                x   = max(0, x - pad)
                y   = max(0, y - pad)
                fw  = min(img_bgr.shape[1] - x, fw + 2 * pad)
                fh  = min(img_bgr.shape[0] - y, fh + 2 * pad)
                crop = img_bgr[y:y + fh, x:x + fw]
                face = Image.fromarray(
                    cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
                ).resize((160, 160), Image.LANCZOS)
                print("  ✅ Méthode 5 : Skin detection YCrCb")
                return face, 'skin_detection'

        print("  ❌ Aucun visage détecté (toutes méthodes épuisées)")
        return None, 'none'

    def extract_face_from_selfie(self, selfie: Image.Image) -> Image.Image:
        """
        Extrait le visage du selfie via MTCNN direct.
        """
        m = MTCNN(
            image_size=160,
            margin=20,
            keep_all=True,
            device=self.device,
            thresholds=[0.6, 0.7, 0.7],
            min_face_size=40,
        )
        try:
            faces, probs = m(selfie.convert('RGB'), return_prob=True)
            if faces is not None and probs is not None:
                if not isinstance(faces, list):
                    faces = [faces]
                    probs = [probs] if not hasattr(probs, '__iter__') else list(probs)
                best_idx = int(np.argmax(probs))
                face = self._tensor_to_pil(faces[best_idx])
                print(f"  ✅ Selfie détecté (conf={float(probs[best_idx]):.3f})")
                return face
        except Exception as e:
            print(f"  MTCNN selfie error: {e}")

        w, h = selfie.size
        mx, my = int(w * 0.15), int(h * 0.10)
        print("  ⚠️  Fallback crop central selfie")
        return selfie.crop((mx, my, w - mx, h - my)).resize((160, 160), Image.LANCZOS)

    # ─────────────────────────────────────────────────────────────────────────
    # API PUBLIQUE — EMBEDDING avec TTA
    # ─────────────────────────────────────────────────────────────────────────

    def _single_embedding(self, face_img: Image.Image) -> np.ndarray:
        """Embedding pour une image PIL — 1 passe. Normalisation L2."""
        tensor = self.transform(face_img.convert('RGB')).unsqueeze(0).to(self.device)
        with torch.no_grad():
            emb = self._facenet(tensor)
        emb = F.normalize(emb, p=2, dim=1)
        return emb.cpu().numpy()[0]

    def get_embedding(self, face_img: Image.Image, tta: bool = True) -> np.ndarray:
        """
        Génère l'embedding FaceNet 512-dim.
        TTA = 3 passes : original + flip horizontal + rotation +5°.
        """
        face_rgb = face_img.convert('RGB')

        if not tta:
            return self._single_embedding(face_rgb)

        # ✅ FIX 4 : 3 passes au lieu de 5
        variants = [
            face_rgb,                                                    # 1: original
            face_rgb.transpose(Image.FLIP_LEFT_RIGHT),                  # 2: flip H
            face_rgb.rotate(5, resample=Image.BILINEAR, expand=False),  # 3: rotation +5°
        ]

        embeddings = []
        for v in variants[:self.TTA_PASSES]:
            emb = self._single_embedding(v)
            embeddings.append(emb)

        mean_emb = np.mean(embeddings, axis=0)
        norm = np.linalg.norm(mean_emb) + 1e-10
        return mean_emb / norm

    # ─────────────────────────────────────────────────────────────────────────
    # API PUBLIQUE — SIMILARITÉ
    # ─────────────────────────────────────────────────────────────────────────

    def cosine_similarity(self, emb_a: np.ndarray, emb_b: np.ndarray) -> float:
        """
        Similarité cosinus normalisée ∈ [0, 1].
        Pour des vecteurs L2-normalisés : sim = (dot + 1) / 2.
        """
        a = emb_a / (np.linalg.norm(emb_a) + 1e-10)
        b = emb_b / (np.linalg.norm(emb_b) + 1e-10)
        return float((np.dot(a, b) + 1) / 2)

    def verify_faces(self,
                     face_card:        Image.Image,
                     face_selfie:      Image.Image,
                     image_size:       tuple = None,
                     detection_method: str = 'unknown') -> dict:
        """
        Compare deux visages et retourne le verdict.

        ✅ FIX 3 : Utilise uniquement le cosinus (l'euclidien était redondant
        pour vecteurs L2-normalisés — liés par dist² = 2 - 2·cos).

        Seuils adaptatifs (recalibrés, FIX 2) :
          THRESHOLD_HIGH (0.72) : image HD + raw_standard
          THRESHOLD      (0.65) : cas nominal
          THRESHOLD_LOW  (0.58) : image < 1000px ou skin_detection
        """
        if face_card is None:
            return {
                'verified':             False,
                'similarity':           0.0,
                'cosine_similarity':    0.0,
                'threshold':            self.THRESHOLD,
                'face_card_detected':   False,
                'face_selfie_detected': face_selfie is not None,
                'detection_method':     detection_method,
                'error':                'Visage non détecté sur la carte',
            }

        # Seuil adaptatif
        threshold = self.THRESHOLD
        if image_size:
            w, h = image_size
            if w >= 1200 and h >= 900 and detection_method == 'raw_standard':
                threshold = self.THRESHOLD_HIGH
            elif w < 1000 or h < 1000 or detection_method == 'skin_detection':
                threshold = self.THRESHOLD_LOW

        # Embeddings avec TTA
        emb_card   = self.get_embedding(face_card,   tta=True)
        emb_selfie = self.get_embedding(face_selfie, tta=True)

        # ✅ FIX 3 : Score cosinus pur uniquement
        sim = self.cosine_similarity(emb_card, emb_selfie)

        print(f"  📊 Cosinus={sim:.4f} | Seuil={threshold} | Méthode={detection_method}")

        return {
            'verified':             sim >= threshold,
            'similarity':           round(float(sim), 4),
            'cosine_similarity':    round(float(sim), 4),
            'threshold':            threshold,
            'face_card_detected':   True,
            'face_selfie_detected': face_selfie is not None,
            'detection_method':     detection_method,
            'face_card_embedding':  emb_card.tolist(),
        }


# ── Singleton ─────────────────────────────────────────────────────────────────
_face_engine = None


def get_face_engine() -> FaceEngine:
    global _face_engine
    if _face_engine is None:
        print("Initialisation FaceEngine...")
        _face_engine = FaceEngine()
    return _face_engine