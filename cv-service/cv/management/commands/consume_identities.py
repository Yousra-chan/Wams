import json
import os
import logging
import base64
from io import BytesIO

import requests
import pika
from django.core.management.base import BaseCommand
from django.conf import settings

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'Consumes identity_verification_queue, runs CV scan asynchronously, then asks user-service to activate/reject and queue email result'

    def handle(self, *args, **kwargs):
        params = pika.ConnectionParameters(
            host=getattr(settings, 'RABBITMQ_HOST', 'localhost'),
            port=getattr(settings, 'RABBITMQ_PORT', 5672),
            credentials=pika.PlainCredentials(
                getattr(settings, 'RABBITMQ_USER', 'guest'),
                getattr(settings, 'RABBITMQ_PASS', 'guest'),
            ),
            heartbeat=600,
            blocked_connection_timeout=600,
        )

        connection = pika.BlockingConnection(params)
        channel    = connection.channel()

        channel.queue_declare(queue='identity_verification_queue', durable=True)
        channel.basic_qos(prefetch_count=1)
        channel.basic_consume(
            queue='identity_verification_queue',
            on_message_callback=self._process,
        )

        self.stdout.write('✅ Listening on identity_verification_queue ...')
        channel.start_consuming()

    def _process(self, ch, method, properties, body):
        try:
            payload      = json.loads(body)
            pending_registration_id = payload.get('pending_registration_id')
            auth_user_id = payload.get('auth_user_id') or payload.get('student_auth_id')
            username     = payload.get('username') or payload.get('student_name') or ''
            email        = payload.get('email') or payload.get('student_email') or ''

            if not pending_registration_id and not auth_user_id:
                raise ValueError('pending_registration_id is required in identity event')

            target_id = pending_registration_id or auth_user_id
            self.stdout.write(f'📥 Processing identity asynchronously for registration={target_id}')

            scan_result = payload.get('scan_result')
            if not scan_result:
                scan_result = self._run_cv_scan(payload)

            self._verify_and_register_student(pending_registration_id, auth_user_id, username, email, scan_result)

            ch.basic_ack(delivery_tag=method.delivery_tag)
            self.stdout.write(f'✅ Done for registration={target_id}')

        except Exception as e:
            logger.exception('Failed to process identity event: %s', e)
            ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)

    def _run_cv_scan(self, payload):
        images = payload.get('images') or {}
        card_payload = images.get('card_image') or payload.get('card_image')
        live_payload = images.get('live_photo') or payload.get('live_photo')

        if not card_payload:
            raise ValueError('card_image is required for asynchronous CV scan')

        files = {
            'card_image': self._file_tuple(card_payload, 'card_image.jpg'),
        }
        if live_payload:
            files['live_photo'] = self._file_tuple(live_payload, 'live_photo.jpg')

        cv_service_url = getattr(settings, 'CV_SERVICE_URL', 'http://cv-service:8000')

        # Important: do not pass student_auth_id here. The /api/cv/scan/ endpoint
        # has legacy code that republishes to RabbitMQ when student_auth_id is
        # present. The worker is already processing the async message.
        resp = requests.post(
            f'{cv_service_url}/api/cv/scan/',
            files=files,
            data={
                'username': payload.get('username', ''),
                'student_email': payload.get('email', ''),
                'student_name': payload.get('username', ''),
            },
            timeout=2000,
        )

        if resp.status_code != 200:
            raise RuntimeError(f'cv-service returned {resp.status_code}: {resp.text}')

        return self._normalize_scan_result(resp.json())

    def _file_tuple(self, file_payload, default_filename):
        try:
            raw = base64.b64decode(file_payload['data_base64'])
        except Exception as exc:
            raise ValueError(f'invalid base64 payload for {default_filename}: {exc}')

        filename = file_payload.get('filename') or default_filename
        content_type = file_payload.get('content_type') or 'application/octet-stream'
        stream = BytesIO(raw)
        stream.name = filename
        return (filename, stream, content_type)

    def _normalize_scan_result(self, scan_data):
        face_verif = scan_data.get('face_verification') or {}
        student_data = scan_data.get('student_data') or {}
        embedding = (
            face_verif.get('face_card_embedding')
            or scan_data.get('face_card_embedding')
            or scan_data.get('face_embedding')
        )

        return {
            'matricule': student_data.get('matricule') or '',
            'face_similarity': face_verif.get('similarity', 0.0),
            'face_match': bool(face_verif.get('verified', False)),
            'selfie_embedding': embedding,
        }

    def _verify_and_register_student(self, pending_registration_id, auth_user_id, username, email, scan_result):
        user_service_url = getattr(settings, 'USER_SERVICE_URL', 'http://localhost:8002')

        resp = requests.post(
            f'{user_service_url}/api/users/verify-register/',
            json={
                'pending_registration_id': pending_registration_id,
                'auth_user_id': auth_user_id,
                'username': username,
                'email': email,
                'scan_result': scan_result,
            },
            headers={
                'X-Internal-Key': os.getenv('INTERNAL_SECRET', getattr(settings, 'INTERNAL_SECRET', 'wadjabati-internal-2024')),
            },
            timeout=10,
        )

        if resp.status_code not in [200, 201]:
            raise RuntimeError(
                f'user-service returned {resp.status_code}: {resp.text}'
            )