import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
    ]

    operations = [
        migrations.CreateModel(
            name='Exhibition',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('status', models.CharField(choices=[('draft', 'Draft'), ('published', 'Published'), ('cancelled', 'Cancelled')], default='draft', max_length=12)),
                ('artists', models.JSONField(blank=True, default=list)),
                ('categories', models.JSONField(blank=True, default=list)),
                ('artwork_count', models.PositiveIntegerField(blank=True, null=True)),
                ('start_date', models.DateField(blank=True, null=True)),
                ('end_date', models.DateField(blank=True, null=True)),
                ('first_opening', models.TimeField(blank=True, null=True)),
                ('last_closing', models.TimeField(blank=True, null=True)),
                ('excluded_dates', models.JSONField(blank=True, default=list)),
                ('disabled_slots', models.JSONField(blank=True, default=list)),
                ('slot_minutes', models.PositiveSmallIntegerField(default=60)),
                ('slot_capacity', models.PositiveSmallIntegerField(default=30)),
                ('allow_extension', models.BooleanField(default=False)),
                ('price_cents', models.PositiveIntegerField(blank=True, null=True)),
                ('reduced_price_cents', models.PositiveIntegerField(blank=True, null=True)),
                ('cancellation_reason', models.CharField(blank=True, max_length=500)),
                ('revision', models.PositiveIntegerField(default=1)),
            ],
            options={
                'constraints': [models.CheckConstraint(condition=models.Q(('end_date__gte', models.F('start_date'))), name='ordered_dates'), models.CheckConstraint(condition=models.Q(('slot_minutes__in', [60, 120])), name='slot_duration'), models.CheckConstraint(condition=models.Q(('slot_capacity__in', [30, 35, 40])), name='slot_capacity'), models.CheckConstraint(condition=models.Q(('allow_extension', False), ('slot_capacity', 30), _connector='OR'), name='safe_extension'), models.CheckConstraint(condition=models.Q(('reduced_price_cents__lte', models.F('price_cents'))), name='valid_reduced_price')],
            },
        ),
        migrations.CreateModel(
            name='ExhibitionImage',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('position', models.PositiveSmallIntegerField()),
                ('image', models.ImageField(upload_to='exhibitions/')),
                ('alt_it', models.CharField(max_length=250)),
                ('alt_en', models.CharField(max_length=250)),
                ('exhibition', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='images', to='exhibitions.exhibition')),
            ],
            options={
                'ordering': ['position'],
                'constraints': [models.UniqueConstraint(fields=('exhibition', 'position'), name='one_image_per_position'), models.CheckConstraint(condition=models.Q(('position__lte', 5)), name='six_image_positions')],
            },
        ),
        migrations.CreateModel(
            name='ExhibitionTranslation',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('language', models.CharField(choices=[('it', 'Italiano'), ('en', 'English')], max_length=2)),
                ('title', models.CharField(blank=True, max_length=200)),
                ('theme', models.CharField(blank=True, max_length=200)),
                ('description', models.TextField(blank=True, max_length=15000)),
                ('exhibition', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='translations', to='exhibitions.exhibition')),
            ],
            options={
                'constraints': [models.UniqueConstraint(fields=('exhibition', 'language'), name='one_translation'), models.CheckConstraint(condition=models.Q(('language__in', ['it', 'en'])), name='supported_language')],
            },
        ),
        migrations.CreateModel(
            name='TimeSlot',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('starts_at', models.DateTimeField()),
                ('ends_at', models.DateTimeField()),
                ('exit_by', models.DateTimeField()),
                ('letter', models.CharField(max_length=1)),
                ('wristband_color', models.CharField(max_length=16)),
                ('capacity', models.PositiveSmallIntegerField()),
                ('active', models.BooleanField(default=True)),
                ('exhibition', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='slots', to='exhibitions.exhibition')),
            ],
            options={
                'ordering': ['starts_at', 'pk'],
                'constraints': [models.UniqueConstraint(condition=models.Q(('active', True)), fields=('starts_at',), name='unique_active_start'), models.CheckConstraint(condition=models.Q(('ends_at__gt', models.F('starts_at'))), name='ordered_slot'), models.CheckConstraint(condition=models.Q(('exit_by__gte', models.F('ends_at'))), name='ordered_exit'), models.CheckConstraint(condition=models.Q(('capacity__in', [30, 35, 40])), name='valid_slot_capacity'), models.CheckConstraint(condition=models.Q(('exit_by', models.F('ends_at')), ('capacity', 30), _connector='OR'), name='extension_requires_thirty')],
            },
        ),
    ]
