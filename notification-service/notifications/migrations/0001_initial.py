# Generated for Wadjabati Version18 - stable Docker demo
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name='Notification',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('recipient_id', models.IntegerField()),
                ('notification_type', models.CharField(choices=[('new_assignment', 'Nouveau devoir'), ('submission_graded', 'Devoir noté'), ('reminder', 'Rappel deadline'), ('welcome', 'Bienvenue'), ('identity_verified', 'Identité confirmée'), ('identity_failed', "Vérification d'identité échouée"), ('general', 'Général')], default='general', max_length=30)),
                ('title', models.CharField(max_length=200)),
                ('message', models.TextField()),
                ('extra_data', models.JSONField(blank=True, default=dict)),
                ('is_read', models.BooleanField(default=False)),
                ('read_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
            options={'db_table': 'notifications', 'ordering': ['-created_at']},
        ),
        migrations.CreateModel(
            name='EmailLog',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('recipient_email', models.EmailField(max_length=254)),
                ('subject', models.CharField(max_length=200)),
                ('status', models.CharField(choices=[('sent', 'Envoyé'), ('failed', 'Échoué')], default='sent', max_length=20)),
                ('error_message', models.TextField(blank=True, default='')),
                ('sent_at', models.DateTimeField(auto_now_add=True)),
            ],
            options={'db_table': 'email_logs', 'ordering': ['-sent_at']},
        ),
    ]
