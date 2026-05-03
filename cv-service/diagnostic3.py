# diagnostic4.py — confirmation finale
# Lance avec : python diagnostic4.py
# Utilise les MÊMES images que tu envoies à Django via l'API

import torch, numpy as np
from PIL import Image
from facenet_pytorch import MTCNN, InceptionResnetV1
from torchvision import transforms
import cv2

MODEL_PATH = "cv\\ml_models\\facenet_finetuned.pt"
CARTE      = "carte.jpg"   # ← vraie carte UMBB
SELFIE     = "selfie.jpg"  # ← vrai selfie

device = torch.device('cpu')

# Charger modèle
model = InceptionResnetV1(pretrained=None, classify=False)
model.load_state_dict(torch.load(MODEL_PATH, map_location=device), strict=False)
model.eval()

transform = transforms.Compose([
    transforms.Resize((160, 160)),
    transforms.ToTensor(),
    transforms.Normalize([0.5, 0.5, 0.5], [0.5, 0.5, 0.5]),
])

def get_emb(face_img):
    t = transform(face_img.convert('RGB')).unsqueeze(0)
    with torch.no_grad():
        e = model(t)
    return e.cpu().numpy()[0]

def cosine(a, b):
    a = a / (np.linalg.norm(a) + 1e-10)
    b = b / (np.linalg.norm(b) + 1e-10)
    return float((np.dot(a, b) + 1) / 2)

def tensor_to_pil(t):
    n = t.permute(1,2,0).numpy()
    return Image.fromarray(((n+1)/2*255).clip(0,255).astype(np.uint8))

def enhance_card(img):
    img = img.copy().convert('RGB')
    w, h = img.size
    if min(w,h) < 300:
        s = 400/min(w,h)
        img = img.resize((int(w*s), int(h*s)), Image.LANCZOS)
    a   = np.array(img)
    bgr = cv2.cvtColor(a, cv2.COLOR_RGB2BGR)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    l, a2, b = cv2.split(lab)
    l   = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(4,4)).apply(l)
    bgr = cv2.cvtColor(cv2.merge([l,a2,b]), cv2.COLOR_LAB2BGR)
    k   = np.array([[0,-.3,0],[-.3,2.2,-.3],[0,-.3,0]])
    bgr = cv2.filter2D(bgr,-1,k)
    return Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))

card_img   = Image.open(CARTE).convert('RGB')
selfie_img = Image.open(SELFIE).convert('RGB')

mtcnn_card_raw = MTCNN(image_size=160, margin=30, keep_all=False, device=device,
                        thresholds=[0.5,0.6,0.6], min_face_size=15)
mtcnn_card_enh = MTCNN(image_size=160, margin=30, keep_all=False, device=device,
                        thresholds=[0.5,0.6,0.6], min_face_size=15)
mtcnn_selfie   = MTCNN(image_size=160, margin=20, keep_all=False, device=device,
                        thresholds=[0.6,0.7,0.7], min_face_size=40)

print("=" * 55)
print("TEST A : ANCIEN comportement (enhanced avant MTCNN)")
print("=" * 55)
t_card = mtcnn_card_enh(enhance_card(card_img))
t_self = mtcnn_selfie(selfie_img)
if t_card is not None and t_self is not None:
    face_c = tensor_to_pil(t_card)
    face_s = tensor_to_pil(t_self)
    sim = cosine(get_emb(face_c), get_emb(face_s))
    print(f"  Carte  : MTCNN ✅ (enhanced)")
    print(f"  Selfie : MTCNN ✅")
    print(f"  Similarité : {sim:.4f}")
else:
    print(f"  Carte MTCNN  : {'✅' if t_card is not None else '❌'}")
    print(f"  Selfie MTCNN : {'✅' if t_self is not None else '❌'}")
    print(f"  Similarité : N/A (détection échouée)")

print()
print("=" * 55)
print("TEST B : NOUVEAU comportement (RAW avant MTCNN)")
print("=" * 55)
t_card_raw = mtcnn_card_raw(card_img)
t_self     = mtcnn_selfie(selfie_img)

if t_card_raw is not None and t_self is not None:
    face_c = tensor_to_pil(t_card_raw)
    face_s = tensor_to_pil(t_self)
    sim = cosine(get_emb(face_c), get_emb(face_s))
    print(f"  Carte  : MTCNN ✅ (raw)")
    print(f"  Selfie : MTCNN ✅")
    print(f"  Similarité : {sim:.4f}")
elif t_card_raw is None:
    print(f"  Carte RAW : ❌ MTCNN échoué → fallback enhanced nécessaire")
    # essai avec enhanced
    t_card_enh = mtcnn_card_enh(enhance_card(card_img))
    if t_card_enh is not None and t_self is not None:
        face_c = tensor_to_pil(t_card_enh)
        face_s = tensor_to_pil(t_self)
        sim = cosine(get_emb(face_c), get_emb(face_s))
        print(f"  Carte  : MTCNN ✅ (enhanced fallback)")
        print(f"  Similarité : {sim:.4f}")

print()
print("=" * 55)
print("CONCLUSION")
print("=" * 55)
print("Si TEST B > TEST A → le fix RAW-first améliore la similarité")
print("Si TEST B = TEST A → les deux crops sont équivalents sur ta carte")
print("Si TEST B < TEST A → ta carte nécessite enhancement pour être détectée")
print("Dans tous les cas, le nouveau face_engine_final.py gère les 3 situations.")