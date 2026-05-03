import os
import re
import numpy as np
import cv2
from PIL import Image

from .tasks import publish_identity_result

# Mots à ignorer lors de l'extraction nom/prénom
_IGNORE_WORDS = {
    'UMBB', 'USTHB', 'UNIVERSITE', 'UNIVERSITÉ', 'BOUMERDES', 'REPUBLIQUE',
    'ALGERIE', 'ALGERIENNE', 'DEMOCRATIQUE', 'POPULAIRE', 'MINISTERE',
    'ENSEIGNEMENT', 'SUPERIEUR', 'RECHERCHE', 'SCIENTIFIQUE', 'NATIONAL',
    'ETUDIANT', 'STUDENT', 'CARTE', 'CARD', 'ANNEE', 'YEAR', 'ACADEMIQUE',
    'ACADEMIC', 'NOM', 'PRENOM', 'MATRICULE', 'DATE', 'NAISSANCE',
    'SPECIALITE', 'THE', 'AND', 'WILAYA', 'COMMUNE', 'BORN', 'NAME',
    'FIRST', 'LAST', 'HAMLAT', 'طالب', 'بطاقة', 'جامعة', 'BLIDA',
    'USTHB', 'SETIF', 'ANNABA', 'ORAN', 'TLEMCEN',
}

# Corrections OCR pour les chiffres du matricule
_DIGIT_FIX = str.maketrans('OoIlBSZGgq', '0011852009')


def _fix_digits(s: str) -> str:
    return re.sub(r'\D', '', s.translate(_DIGIT_FIX))


def _auto_rotate(img_np: np.ndarray) -> np.ndarray:
    """
    Si la carte est en portrait (h > w × 1.15), la fait pivoter à 90°.
    On choisit la rotation CW ou CCW selon la netteté dans la moitié haute.
    Retourne TOUJOURS une image en paysage (w > h).
    """
    h, w = img_np.shape[:2]
    if h <= w * 1.15:
        return img_np   # déjà paysage

    rot_cw  = cv2.rotate(img_np, cv2.ROTATE_90_CLOCKWISE)
    rot_ccw = cv2.rotate(img_np, cv2.ROTATE_90_COUNTERCLOCKWISE)

    def sharpness(img):
        g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY) if img.ndim == 3 else img
        return cv2.Laplacian(g, cv2.CV_64F).var()

    h2 = rot_cw.shape[0] // 2
    score_cw  = sharpness(rot_cw[:h2])
    score_ccw = sharpness(rot_ccw[:h2])

    chosen = rot_cw if score_cw >= score_ccw else rot_ccw
    direction = 'CW' if score_cw >= score_ccw else 'CCW'
    print(f"  🔄 Rotation auto : {direction} (carte était en portrait {w}×{h})")
    return chosen


def _enhance(img_np: np.ndarray) -> np.ndarray:
    """CLAHE couleur (canal L de L*a*b) + légère accentuation."""
    bgr = cv2.cvtColor(img_np, cv2.COLOR_RGB2BGR)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    l   = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8)).apply(l)
    bgr = cv2.cvtColor(cv2.merge([l, a, b]), cv2.COLOR_LAB2BGR)
    k   = np.array([[0, -0.2, 0], [-0.2, 1.8, -0.2], [0, -0.2, 0]])
    bgr = cv2.filter2D(bgr, -1, k)
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)


def _upscale(img_np: np.ndarray, min_w: int = 900) -> np.ndarray:
    """Upscale LANCZOS si trop petite pour EasyOCR."""
    h, w = img_np.shape[:2]
    if w < min_w:
        scale  = min_w / w
        img_np = cv2.resize(img_np, (int(w * scale), int(h * scale)),
                             interpolation=cv2.INTER_LANCZOS4)
    return img_np


def _binarize_for_matricule(img_np: np.ndarray) -> np.ndarray:
    """
    Binarisation douce spécialisée pour extraire les chiffres.
    Utilisée UNIQUEMENT pour la passe matricule bord gauche.
    """
    gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY) if img_np.ndim == 3 else img_np
    # Binarisation adaptative + inversion si fond sombre
    binary = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 15, 8
    )
    # Si plus de pixels noirs que blancs → fond sombre, inverser
    if np.sum(binary == 0) > np.sum(binary == 255):
        binary = cv2.bitwise_not(binary)
    return cv2.cvtColor(binary, cv2.COLOR_GRAY2RGB)


class OCREngine:
    """
    Moteur OCR pour cartes étudiantes (UMBB, USTHB, Blida, etc.).
    Supporte cartes portrait (type A, visage+matricule bord gauche) 
    et paysage (type B, matricule en bas).
    """

    def __init__(self):
        import easyocr
        import logging
        import torch
        logging.getLogger('easyocr').setLevel(logging.ERROR)
        torch.set_num_threads(int(os.getenv('TORCH_NUM_THREADS', '1')))
        self.reader = easyocr.Reader(
            ['ar', 'en'],
            gpu=torch.cuda.is_available(),
            verbose=False,
        )
        print("OCREngine prêt ✅")

    # ─────────────────────────────────────────────────────────────────────────
    # DETECT CARD — redressement perspective
    # ─────────────────────────────────────────────────────────────────────────

    def detect_card(self, image: Image.Image) -> Image.Image:
        """
        Détecte et redresse la carte (supprime la main et le fond).
        Retourne TOUJOURS une image en orientation paysage.
        """
        img_np = np.array(image.convert('RGB'))
        img_cv = cv2.cvtColor(img_np, cv2.COLOR_RGB2BGR)
        h, w   = img_cv.shape[:2]

        gray    = cv2.cvtColor(img_cv, cv2.COLOR_BGR2GRAY)
        blurred = cv2.GaussianBlur(gray, (5, 5), 0)
        edges   = cv2.Canny(blurred, 30, 120)
        kernel  = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
        edges   = cv2.dilate(edges, kernel, iterations=2)

        contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL,
                                        cv2.CHAIN_APPROX_SIMPLE)
        contours = sorted(contours, key=cv2.contourArea, reverse=True)

        for c in contours[:8]:
            if cv2.contourArea(c) < w * h * 0.08:
                continue
            peri   = cv2.arcLength(c, True)
            approx = cv2.approxPolyDP(c, 0.02 * peri, True)
            if len(approx) == 4:
                pts  = approx.reshape(4, 2).astype(np.float32)
                s    = pts.sum(axis=1)
                diff = np.diff(pts, axis=1)
                rect = np.array([pts[np.argmin(s)], pts[np.argmin(diff)],
                                  pts[np.argmax(s)], pts[np.argmax(diff)]],
                                 dtype=np.float32)
                wa = np.linalg.norm(rect[2] - rect[3])
                wb = np.linalg.norm(rect[1] - rect[0])
                ha = np.linalg.norm(rect[1] - rect[2])
                hb = np.linalg.norm(rect[0] - rect[3])
                W, H = int(max(wa, wb)), int(max(ha, hb))
                if W < 10 or H < 10:
                    continue
                dst = np.array([[0,0],[W-1,0],[W-1,H-1],[0,H-1]], dtype=np.float32)
                M   = cv2.getPerspectiveTransform(rect, dst)
                out = cv2.warpPerspective(img_cv, M, (W, H))
                result = Image.fromarray(cv2.cvtColor(out, cv2.COLOR_BGR2RGB))
                print("  ✅ Carte redressée (quadrilatère détecté)")
                # ✅ FIX : s'assurer que la carte est en paysage après redressement
                rw, rh = result.size
                if rh > rw * 1.1:
                    result = result.rotate(90, expand=True)
                    print("  🔄 Carte pivotée → paysage")
                return result

        # Fallback : crop zone lumineuse
        _, mask = cv2.threshold(gray, 165, 255, cv2.THRESH_BINARY)
        k    = np.ones((40, 40), np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k)
        cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL,
                                    cv2.CHAIN_APPROX_SIMPLE)
        if cnts:
            c = max(cnts, key=cv2.contourArea)
            x, y, cw, ch = cv2.boundingRect(c)
            pad     = 15
            cropped = img_cv[max(0,y-pad):y+ch+pad, max(0,x-pad):x+cw+pad]
            result  = Image.fromarray(cv2.cvtColor(cropped, cv2.COLOR_BGR2RGB))
            print("  ⚠️  Fallback crop zone lumineuse")
            rw, rh = result.size
            if rh > rw * 1.1:
                result = result.rotate(90, expand=True)
            return result

        # Fallback final : rotation si portrait
        print("  ⚠️  Fallback : image originale")
        rw, rh = image.size
        if rh > rw * 1.1:
            image = image.rotate(90, expand=True)
        return image

    # ─────────────────────────────────────────────────────────────────────────
    # OCR INTERNE
    # ─────────────────────────────────────────────────────────────────────────

    def _ocr(self, img_np: np.ndarray, label: str = '',
             min_conf: float = 0.20) -> list:
        """
        Lance EasyOCR sur un array numpy RGB.
        Retourne [(text, conf, cx, cy), ...] trié par position verticale.
        """
        try:
            raw = self.reader.readtext(img_np)
        except Exception as e:
            print(f"  ⚠️  EasyOCR erreur ({label}): {e}")
            return []

        results = []
        for (bbox, text, conf) in raw:
            text = text.strip()
            if conf < min_conf or not text or len(text) < 2:
                continue
            pts = np.array(bbox)
            cx  = float(pts[:, 0].mean())
            cy  = float(pts[:, 1].mean())
            results.append((text, conf, cx, cy))

        results.sort(key=lambda x: x[3])
        return results

    def _run_ocr_multipass(self, card_img: Image.Image) -> list:
        """
        OCR multi-passes avec passe spéciale bord gauche pour matricule vertical.

        Passes :
          1. Original couleur (upscalé)
          2. CLAHE couleur (meilleur contraste)
          3. Niveaux de gris CLAHE
          4. Moitié droite (texte latin+arabe sur cartes paysage)
          5. Moitié inférieure (matricule en bas sur cartes paysage)
          6. [NEW] Bord gauche (15% largeur) avec rotation 90° — matricule vertical carte type A
          7. [NEW] Bande bord gauche binarisée — matricule vertical carte type A, texte petit
          8. [NEW] Bord droit (matricule vertical carte type A après rotation CCW)
        """
        base = np.array(card_img.convert('RGB'))

        # La carte doit déjà être en paysage (detect_card() gère ça)
        # Sécurité : si encore portrait, on rotate
        base = _auto_rotate(base)
        h, w = base.shape[:2]

        base     = _upscale(base, min_w=900)
        h, w     = base.shape[:2]

        light_mode = os.getenv('OCR_LIGHT_MODE', 'false').lower() in ('1', 'true', 'yes', 'on')
        if light_mode:
            print("  ⚡ OCR light mode : passes réduites pour PC sans GPU")
            all_raw = []

            print("  🔍 Light Pass 1 : couleur originale")
            all_raw += [(t, c, cx, cy, 'full') for t, c, cx, cy
                        in self._ocr(base, 'light_color_raw')]

            bottom = base[h//2:]
            print("  🔍 Light Pass 2 : zone basse")
            for t, c, cx, cy in self._ocr(bottom, 'light_bottom', min_conf=0.10):
                all_raw.append((t, c, cx, cy + h//2, 'bottom'))

            left_band_w = max(60, w // 7)
            left_band = base[:, :left_band_w]
            print("  🔍 Light Pass 3 : bord gauche")
            for t, c, cx, cy in self._ocr(left_band, 'light_left', min_conf=0.10):
                all_raw.append((t, c, cx, cy, 'left'))

            merged = {}
            for text, conf, cx, cy, zone in all_raw:
                key = re.sub(r'[\s\-_/\.]', '', text.upper())
                if len(key) < 2:
                    continue
                if key not in merged or conf > merged[key][1]:
                    merged[key] = (text, conf, cx, cy)

            results = sorted(merged.values(), key=lambda x: x[3])
            print(f"\n  📋 {len(results)} textes uniques après fusion light :")
            for text, conf, _, _ in results:
                print(f"    {conf:.0%} → {text}")
            return results

        enhanced = _enhance(base)
        gray_np  = cv2.cvtColor(base, cv2.COLOR_RGB2GRAY)
        gray_rgb = cv2.cvtColor(
            cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8,8)).apply(gray_np),
            cv2.COLOR_GRAY2RGB
        )

        all_raw = []

        print("  🔍 Pass 1 : couleur originale")
        all_raw += [(t, c, cx, cy, 'full') for t, c, cx, cy
                    in self._ocr(base, 'color_raw')]

        print("  🔍 Pass 2 : CLAHE couleur")
        all_raw += [(t, c, cx, cy, 'full') for t, c, cx, cy
                    in self._ocr(enhanced, 'color_clahe')]

        print("  🔍 Pass 3 : gris CLAHE")
        all_raw += [(t, c, cx, cy, 'full') for t, c, cx, cy
                    in self._ocr(gray_rgb, 'gray_clahe')]

        # Moitié droite (texte paysage type B)
        right = enhanced[:, w//3:]
        print("  🔍 Pass 4 : zone droite")
        for t, c, cx, cy in self._ocr(right, 'right'):
            all_raw.append((t, c, cx + w//3, cy, 'right'))

        # Zone basse (matricule en bas sur type B)
        bottom = enhanced[h//2:]
        print("  🔍 Pass 5 : zone basse")
        for t, c, cx, cy in self._ocr(bottom, 'bottom'):
            all_raw.append((t, c, cx, cy + h//2, 'bottom'))

        # ── FIX : Bord gauche (15% largeur) pour matricule vertical ──────────
        # Sur la carte type A originale (avant rotation CW), le matricule
        # est sur le bord gauche de l'image portrait → après rotation CW
        # il se retrouve EN BAS. Après rotation CCW → EN HAUT.
        # On scanne donc : bord gauche + bord bas + bord haut après upscale.

        # Bord gauche — 15% de la largeur
        left_band_w = max(60, w // 7)
        left_band   = enhanced[:, :left_band_w]

        # Essayer avec la bande normale
        print("  🔍 Pass 6 : bord gauche (matricule vertical)")
        for t, c, cx, cy in self._ocr(left_band, 'left_band', min_conf=0.10):
            all_raw.append((t, c, cx, cy, 'left'))

        # Bande gauche binarisée (mieux pour petits chiffres noirs sur fond clair)
        left_bin = _binarize_for_matricule(left_band)
        # Upscale ×3 pour que EasyOCR voit les chiffres fins
        lbh, lbw = left_bin.shape[:2]
        left_bin_up = cv2.resize(left_bin, (lbw * 3, lbh * 3),
                                  interpolation=cv2.INTER_LANCZOS4)
        print("  🔍 Pass 7 : bord gauche binarisé ×3")
        for t, c, cx, cy in self._ocr(left_bin_up, 'left_bin', min_conf=0.10):
            all_raw.append((t, c, cx // 3, cy // 3, 'left_bin'))

        # Bord droit (si matricule côté droit selon orientation)
        right_band_w = max(60, w // 7)
        right_band   = enhanced[:, w - right_band_w:]
        print("  🔍 Pass 8 : bord droit")
        for t, c, cx, cy in self._ocr(right_band, 'right_band', min_conf=0.10):
            all_raw.append((t, c, cx + w - right_band_w, cy, 'right_band'))

        # Bord bas (après rotation CCW la matricule peut se trouver en haut)
        top_band_h = max(60, h // 6)
        top_band   = enhanced[:top_band_h, :]
        print("  🔍 Pass 9 : bord haut")
        for t, c, cx, cy in self._ocr(top_band, 'top_band', min_conf=0.10):
            all_raw.append((t, c, cx, cy, 'top'))

        # ── Fusion / déduplication ────────────────────────────────────────────
        merged: dict = {}
        for text, conf, cx, cy, zone in all_raw:
            key = re.sub(r'[\s\-_/\.]', '', text.upper())
            if len(key) < 2:
                continue
            if key not in merged or conf > merged[key][1]:
                merged[key] = (text, conf, cx, cy)

        results = sorted(merged.values(), key=lambda x: x[3])

        print(f"\n  📋 {len(results)} textes uniques après fusion :")
        for text, conf, _, _ in results:
            print(f"    {conf:.0%} → {text}")

        return results

    # ─────────────────────────────────────────────────────────────────────────
    # EXTRACTION DES CHAMPS
    # ─────────────────────────────────────────────────────────────────────────

    def _extract_matricule(self, results: list) -> str:
        """
        Extrait le matricule (12 chiffres).
        Cherche dans tous les textes OCR + gère les erreurs O/0, l/1, q/0 etc.
        Tolère 10-14 chiffres et tronque/complète intelligemment à 12.
        """
        candidates = []
        for text, conf, cx, cy in results:
            # Nettoyer puis chercher des séquences de chiffres (avec erreurs OCR)
            cleaned = text.replace(' ', '').replace('-', '').replace('.', '')
            chunks = re.findall(r'[\dOoIlBSZGgq]{8,15}', cleaned)
            for chunk in chunks:
                digits = _fix_digits(chunk)
                if 10 <= len(digits) <= 14:
                    candidates.append((digits, conf, abs(len(digits) - 12)))

        if not candidates:
            # Dernier recours : chercher n'importe quelle séquence de ≥8 chiffres
            for text, conf, cx, cy in results:
                digits = _fix_digits(text)
                if 8 <= len(digits) <= 14:
                    candidates.append((digits, conf, abs(len(digits) - 12)))

        if not candidates:
            return ''

        # Priorité : plus proche de 12 chiffres, puis meilleure confiance
        candidates.sort(key=lambda x: (x[2], -x[1]))
        best = candidates[0][0]
        # Tronquer à 12 si trop long (garder les 12 premiers = année + séquence)
        if len(best) > 12:
            best = best[:12]
        return best

    def _extract_date(self, results: list) -> str:
        """Extrait la date de naissance — 6 formats."""
        patterns = [
            r'\b(\d{4}[/\-\.]\d{2}[/\-\.]\d{2})\b',
            r'\b(\d{2}[/\-\.]\d{2}[/\-\.]\d{4})\b',
            r'\b(\d{2}[/\-\.]\d{2}[/\-\.]\d{2})\b',
        ]
        for text, conf, _, _ in results:
            cleaned = text.translate(_DIGIT_FIX)
            for pat in patterns:
                m = re.search(pat, cleaned)
                if m:
                    return m.group(1)
        return ''

    def _extract_names(self, results: list) -> tuple:
        """
        Extrait nom et prénom depuis les lignes latines.
        Accepte les espaces (AIT HAMLAT), tirets (BEN-ALI).
        """
        name_re = re.compile(r"^[A-ZÉÀÈÙÂÊÎÔÛÇ][A-ZÉÀÈÙÂÊÎÔÛÇ\s'\-]{1,30}$")
        candidates = []

        for text, conf, cx, cy in results:
            upper = re.sub(r'[^A-ZÉÀÈÙÂÊÎÔÛÇ\s\'\-]', '', text.upper()).strip()
            if len(upper) < 2:
                continue
            words = upper.split()
            if not words:
                continue
            real_words = [w for w in words if w not in _IGNORE_WORDS and len(w) >= 2]
            if not real_words:
                continue
            if not name_re.match(upper):
                continue
            clean = ' '.join(real_words)
            if len(clean) >= 2:
                candidates.append((clean, conf, cy))

        candidates.sort(key=lambda x: x[2])

        last_name  = candidates[0][0] if len(candidates) > 0 else ''
        first_name = candidates[1][0] if len(candidates) > 1 else ''
        return last_name, first_name

    def _extract_speciality(self, results: list) -> str:
        """Extrait la spécialité — mots-clés arabes et français."""
        arabic_kw = [
            'رياضيات', 'إعلام', 'اعلام', 'علوم', 'هندسة', 'فيزياء',
            'كيمياء', 'بيولوجيا', 'اقتصاد', 'حقوق', 'طب', 'صيدلة',
            'معلوماتية', 'الكهرباء', 'الميكانيك', 'الإلكترونيك',
            'ميدان', 'تكوين',
        ]
        french_kw = [
            'informatique', 'mathématiques', 'physique', 'chimie',
            'biologie', 'électronique', 'mécanique', 'génie', 'civil',
            'hydraulique', 'agronomie', 'architecture', 'droit', 'économie',
            'gestion', 'management', 'finance', 'master', 'licence',
        ]
        for text, conf, _, _ in results:
            t_lower = text.lower()
            if any(k in text for k in arabic_kw):
                return text.strip()
            if any(k in t_lower for k in french_kw):
                return text.strip()
        return ''

    # ─────────────────────────────────────────────────────────────────────────
    # POINT D'ENTRÉE
    # ─────────────────────────────────────────────────────────────────────────

    def extract_text_umbb(self, card_img: Image.Image) -> dict:
        """
        OCR complet multi-passes sur carte étudiant.
        Supporte cartes portrait (type A) et paysage (type B).

        Retourne :
            last_name, first_name, matricule, birth_date,
            speciality, university, raw_text, ocr_confidence
        """
        info = {
            'last_name':      '',
            'first_name':     '',
            'matricule':      '',
            'birth_date':     '',
            'speciality':     '',
            'university':     '',
            'raw_text':       '',
            'ocr_confidence': 0.0,
        }

        print("  📋 OCR multi-passes en cours...")
        results = self._run_ocr_multipass(card_img)

        if not results:
            print("  ❌ Aucun texte détecté")
            return info

        info['ocr_confidence'] = round(
            float(np.mean([c for _, c, _, _ in results])), 3
        )
        info['raw_text'] = ' | '.join(t for t, _, _, _ in results)

        # Détecter l'université depuis le texte brut
        raw_upper = info['raw_text'].upper()
        if 'UMBB' in raw_upper or 'BOUMERDES' in raw_upper:
            info['university'] = 'Université M\'hamed Bougara Boumerdes (UMBB)'
        elif 'USTHB' in raw_upper or 'BENBOUALI' in raw_upper or 'CHLEF' in raw_upper:
            info['university'] = 'USTHB'
        elif 'BLIDA' in raw_upper or 'LOUNICI' in raw_upper:
            info['university'] = 'Université Saad Dahlab Blida'
        else:
            info['university'] = 'Université Algérienne'

        info['matricule']           = self._extract_matricule(results)
        info['birth_date']          = self._extract_date(results)
        last_name, first_name       = self._extract_names(results)
        info['last_name']           = last_name
        info['first_name']          = first_name
        info['speciality']          = self._extract_speciality(results)

        found = sum(1 for k in ['last_name','first_name','matricule',
                                 'birth_date','speciality'] if info[k])
        print(f"\n  ✅ OCR terminé — {found}/5 champs | "
              f"confiance moy. {info['ocr_confidence']:.0%}")
        if info['matricule']:
            print(f"     matricule  : {info['matricule']}")
        if info['last_name']:
            print(f"     nom        : {info['last_name']}")
        if info['first_name']:
            print(f"     prénom     : {info['first_name']}")
        if info['birth_date']:
            print(f"     naissance  : {info['birth_date']}")
        if info['speciality']:
            print(f"     spécialité : {info['speciality']}")

        return info


# ─────────────────────────────────────────────────────────────────────────────
_ocr_engine = None


def get_ocr_engine() -> OCREngine:
    global _ocr_engine
    if _ocr_engine is None:
        print("Initialisation OCREngine...")
        _ocr_engine = OCREngine()
    return _ocr_engine