from django.core.management.base import BaseCommand
from users.models import Department, Speciality, Groupe, UniversityStudent


class Command(BaseCommand):
    help = 'Create demo academic data without creating any StudentProfile.'

    def add_arguments(self, parser):
        parser.add_argument('--matricule', default='212131041310')
        parser.add_argument('--first-name', default='Dif')
        parser.add_argument('--last-name', default='Yousra')
        parser.add_argument('--email', default='dif.yousra@gmail.com')
        parser.add_argument('--department-code', default='I2A')
        parser.add_argument('--department-name', default='Informatique')
        parser.add_argument('--speciality-name', default='I2A')
        parser.add_argument('--groupe-name', default='2')
        parser.add_argument('--year-enrolled', type=int, default=4)

    def handle(self, *args, **options):
        department, _ = Department.objects.update_or_create(
            code=options['department_code'],
            defaults={'name': options['department_name']},
        )
        speciality, _ = Speciality.objects.get_or_create(
            name=options['speciality_name'],
            department=department,
        )
        groupe, _ = Groupe.objects.get_or_create(
            name=options['groupe_name'],
            department=department,
            speciality=speciality,
        )
        student, _ = UniversityStudent.objects.update_or_create(
            matricule=options['matricule'],
            defaults={
                'first_name': options['first_name'],
                'last_name': options['last_name'],
                'email': options['email'],
                'department': department,
                'speciality': speciality,
                'groupe': groupe,
                'year_enrolled': options['year_enrolled'],
                'is_active': True,
            },
        )
        self.stdout.write(self.style.SUCCESS('Demo UniversityStudent ready.'))
        self.stdout.write(f'Matricule: {student.matricule}')
        self.stdout.write('No StudentProfile was created. The profile must be created by register + CV verification.')
