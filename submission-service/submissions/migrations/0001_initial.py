# Generated for Wadjabati Version18 - stable Docker demo
from django.db import migrations, models
import django.core.validators


class Migration(migrations.Migration):

    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name='Submission',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('student_id', models.IntegerField(help_text='ID from Auth-Service')),
                ('assignment_id', models.IntegerField(help_text='ID from Assignment-Service')),
                ('file', models.FileField(upload_to='submissions/files/%Y/%m/')),
                ('original_filename', models.CharField(blank=True, max_length=255)),
                ('status', models.CharField(choices=[('submitted', 'Soumis'), ('late', 'En retard'), ('graded', 'Noté')], default='submitted', max_length=20)),
                ('grade', models.FloatField(blank=True, null=True, validators=[django.core.validators.MinValueValidator(0), django.core.validators.MaxValueValidator(20)])),
                ('comment', models.TextField(blank=True, default='')),
                ('graded_by', models.IntegerField(blank=True, help_text='Teacher ID', null=True)),
                ('submitted_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('graded_at', models.DateTimeField(blank=True, null=True)),
            ],
            options={'db_table': 'submissions', 'ordering': ['-submitted_at'], 'unique_together': {('student_id', 'assignment_id')}},
        ),
    ]
