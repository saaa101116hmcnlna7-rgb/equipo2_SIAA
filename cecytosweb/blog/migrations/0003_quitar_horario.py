from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('blog', '0002_funciones_asistencia'),
    ]

    operations = [
        migrations.DeleteModel(
            name='Horario',
        ),
    ]
