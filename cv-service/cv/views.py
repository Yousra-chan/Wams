import os
import time
import uuid
import tempfile
import json
import pika
import requests
from PIL import Image

from django.conf import settings
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser
from rest_framework import status

from .face_engine import get_face_engine
from .ocr_engine import get_ocr_engine


# ─────────────────────────────────────────────────────────────
# Utils
# ─────────────────────────────────────────────────────────────

def save_temp(file_obj, suffix='.jpg') -> str:
    """Save uploaded file to temporary disk file."""
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        for chunk in file_obj.chunks():
            tmp.write(chunk)
        return tmp.name


def send_identity_to_queue(payload: dict):
    """Publish identity verification result to RabbitMQ."""
    try:
        params = pika.ConnectionParameters(
            host=getattr(settings, 'RABBITMQ_HOST', 'localhost'),
            port=getattr(settings, 'RABBITMQ_PORT', 5672),
            credentials=pika.PlainCredentials(
                getattr(settings, 'RABBITMQ_USER', 'guest'),
                getattr(settings, 'RABBITMQ_PASS', 'guest'),
            ),
            heartbeat=600,
            blocked_connection_timeout=300,
        )
        connection = pika.BlockingConnection(params)
        channel = connection.channel()

        channel.queue_declare(
            queue='identity_verification_queue',
            durable=True
        )

        channel.basic_publish(
            exchange='',
            routing_key='identity_verification_queue',
            body=json.dumps(payload),
            properties=pika.BasicProperties(delivery_mode=2)
        )

        connection.close()
        print("📤 Sent to RabbitMQ")

    except Exception as e:
        print(f"❌ RabbitMQ error: {e}")


def notify_service(student_auth_id, student_email, student_name,
                   verified, similarity, threshold, scan_id):
    """Send async notification to notification service."""
    notif_url = getattr(
        settings,
        'NOTIFICATION_SERVICE_URL',
        'http://localhost:8005'
    )

    try:
        requests.post(
            f"{notif_url}/api/notifications/send/",
            json={
                "type": "identity_result",
                "student_auth_id": student_auth_id,
                "student_email": student_email,
                "student_name": student_name,
                "verified": verified,
                "similarity": round(float(similarity), 4),
                "threshold": round(float(threshold), 4),
                "scan_id": scan_id,
            },
            timeout=3,
        )
    except Exception as e:
        print(f"⚠ Notification error: {e}")


# ─────────────────────────────────────────────────────────────
# MAIN VIEW
# ─────────────────────────────────────────────────────────────

class ScanCardView(APIView):
    """
    POST /api/cv/scan/

    Pipeline:
    1. Save images
    2. OCR extraction
    3. Face detection
    4. Face verification
    5. Send result to RabbitMQ
    6. Notify service (optional)
    """
    parser_classes = [MultiPartParser]

    def post(self, request):
        card_file = request.FILES.get('card_image')
        live_file = request.FILES.get('live_photo')

        username = request.data.get('username', 'Anonyme')
        student_email = request.data.get('student_email', '')
        student_name = request.data.get('student_name', '')
        student_auth_id = request.data.get('student_auth_id')

        if not card_file:
            return Response(
                {"error": "card_image est obligatoire"},
                status=status.HTTP_400_BAD_REQUEST
            )

        card_path = None
        live_path = None
        start_time = time.time()

        try:
            # ── Save files ─────────────────────────
            card_path = save_temp(card_file)
            if live_file:
                live_path = save_temp(live_file)

            result = {
                "success": False,
                "student_data": {},
                "face_extracted": False,
                "face_embedding": None,
                "face_verification": None,
                "errors": []
            }

            # ── OCR ───────────────────────────────
            card_img = Image.open(card_path).convert("RGB")
            ocr_engine = get_ocr_engine()

            card_img = ocr_engine.detect_card(card_img)
            student_data = ocr_engine.extract_text_umbb(card_img)
            result["student_data"] = student_data

            # ── Face extraction ───────────────────
            face_engine = get_face_engine()

            face_card, detection_method = face_engine.extract_face_from_card(card_img)

            if face_card is not None:
                result["face_extracted"] = True
                embedding = face_engine.get_embedding(face_card)
                result["face_embedding"] = embedding.tolist()

            # ── Face verification ─────────────────
            if live_path:
                live_img = Image.open(live_path).convert("RGB")
                face_selfie = face_engine.extract_face_from_selfie(live_img)

                if face_card is not None:
                    w, h = card_img.size

                    verification = face_engine.verify_faces(
                        face_card=face_card,
                        face_selfie=face_selfie,
                        image_size=(w, h),
                        detection_method=detection_method,
                    )

                    result["face_verification"] = {
                        "verified": verification["verified"],
                        "similarity": verification["similarity"],
                        "cosine_similarity": verification.get("cosine_similarity"),
                        "threshold": verification["threshold"],
                        "face_card_detected": verification["face_card_detected"],
                        "face_selfie_detected": verification["face_selfie_detected"],
                        "detection_method": verification.get("detection_method"),
                        "face_card_embedding": verification.get("face_card_embedding"),
                    }

                    # ── RabbitMQ publish ───────────────
                    if student_auth_id:
                        scan_id = str(uuid.uuid4())[:8]

                        payload = {
                            "scan_id": scan_id,
                            "student_auth_id": student_auth_id,
                            "student_email": student_email,
                            "student_name": student_name or username,
                            "verified": verification["verified"],
                            "similarity": float(verification["similarity"]),
                            "threshold": float(verification["threshold"]),
                            "timestamp": time.time(),
                        }

                        send_identity_to_queue(payload)

                        notify_service(
                            student_auth_id,
                            student_email,
                            student_name or username,
                            verification["verified"],
                            verification["similarity"],
                            verification["threshold"],
                            scan_id,
                        )

                        result["scan_id"] = scan_id

                else:
                    result["face_verification"] = {
                        "verified": False,
                        "similarity": 0.0,
                        "cosine_similarity": 0.0,
                        "threshold": face_engine.THRESHOLD,
                        "face_card_detected": False,
                        "face_selfie_detected": face_selfie is not None,
                        "detection_method": detection_method,
                        "face_card_embedding": None,
                    }

            result["success"] = True
            print(f"⏱ Completed in {time.time() - start_time:.2f}s")

            return Response(result, status=status.HTTP_200_OK)

        except Exception as e:
            import traceback
            print(traceback.format_exc())

            return Response(
                {"success": False, "errors": [str(e)]},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

        finally:
            for path in [card_path, live_path]:
                if path and os.path.exists(path):
                    try:
                        os.unlink(path)
                    except Exception:
                        pass

# ─────────────────────────────────────────────────────────────
# ADDITIONAL ENDPOINTS
# ─────────────────────────────────────────────────────────────

class VerifyFacesView(APIView):
    """
    POST /api/cv/verify/

    Minimal face verification endpoint used for direct tests of the CV service.
    It accepts two multipart files:
    - card_image or face_card
    - live_photo or face_selfie
    """
    parser_classes = [MultiPartParser]

    def post(self, request):
        card_file = request.FILES.get('card_image') or request.FILES.get('face_card')
        live_file = request.FILES.get('live_photo') or request.FILES.get('face_selfie')

        if not card_file or not live_file:
            return Response(
                {
                    "success": False,
                    "error": "card_image/face_card et live_photo/face_selfie sont obligatoires",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        card_path = None
        live_path = None

        try:
            card_path = save_temp(card_file)
            live_path = save_temp(live_file)

            card_img = Image.open(card_path).convert("RGB")
            live_img = Image.open(live_path).convert("RGB")

            ocr_engine = get_ocr_engine()
            card_img = ocr_engine.detect_card(card_img)

            face_engine = get_face_engine()
            face_card, detection_method = face_engine.extract_face_from_card(card_img)
            face_selfie = face_engine.extract_face_from_selfie(live_img)

            if face_card is None or face_selfie is None:
                return Response(
                    {
                        "success": True,
                        "face_verification": {
                            "verified": False,
                            "similarity": 0.0,
                            "cosine_similarity": 0.0,
                            "threshold": face_engine.THRESHOLD,
                            "face_card_detected": face_card is not None,
                            "face_selfie_detected": face_selfie is not None,
                            "detection_method": detection_method,
                            "error": "Visage non détecté sur la carte ou sur le selfie",
                        },
                    },
                    status=status.HTTP_200_OK,
                )

            w, h = card_img.size
            verification = face_engine.verify_faces(
                face_card=face_card,
                face_selfie=face_selfie,
                image_size=(w, h),
                detection_method=detection_method,
            )

            return Response(
                {"success": True, "face_verification": verification},
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            import traceback
            print(traceback.format_exc())
            return Response(
                {"success": False, "errors": [str(e)]},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        finally:
            for path in [card_path, live_path]:
                if path and os.path.exists(path):
                    try:
                        os.unlink(path)
                    except Exception:
                        pass


class HealthView(APIView):
    """Lightweight health endpoint for /api/cv/health/."""

    def get(self, request):
        return Response(
            {"status": "healthy", "service": "cv-service"},
            status=status.HTTP_200_OK,
        )


class ModelStatusView(APIView):
    """Return the status of the Deep Learning model file without loading it."""

    def get(self, request):
        model_path = getattr(settings, 'FACENET_MODEL_PATH', '')
        exists = bool(model_path and os.path.exists(model_path))
        size_mb = None
        if exists:
            size_mb = round(os.path.getsize(model_path) / (1024 * 1024), 2)

        return Response(
            {
                "service": "cv-service",
                "model_expected_path": model_path,
                "model_filename": "facenet_finetuned.pth",
                "model_present": exists,
                "model_size_mb": size_mb,
                "preload_models": getattr(settings, 'CV_PRELOAD_MODELS', False),
                "allow_pretrained_fallback": getattr(settings, 'FACENET_ALLOW_PRETRAINED_FALLBACK', False),
                "message": (
                    "Model file is present." if exists else
                    "Missing facenet_finetuned.pth. Train/export it from Kaggle or Colab, then copy it to cv-service/cv/ml_models/."
                ),
            },
            status=status.HTTP_200_OK,
        )

