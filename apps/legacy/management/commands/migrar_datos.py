# apps/legacy/management/commands/migrar_datos.py
"""
Comando para migrar datos estáticos de ctos_info_backup.py a SQLite.
Uso: python manage.py migrar_datos
"""
from django.core.management.base import BaseCommand
from django.db import transaction
from apps.legacy.models import (
    Municipio, MunicipioAlias, Circuito, 
    HerenciaCircuito, BloqueAsignacion
)

# IMPORTANTE: Debes tener un backup de tu ctos_info.py
# Copia ctos_info.py a ctos_info_backup.py antes de ejecutar esto
try:
    from apps.ctos_info_backup import (
        DATA_CIRCUITOS_13, DATA_CIRCUITOS_33, MAPA_MUNICIPIO_COMPLETO,
        HERENCIA_INTERNA_13, HERENCIA_MANUAL_33, RAW_DATA_BLOQUES, 
        ORDEN_MUNICIPIOS
    )
    BACKUP_DISPONIBLE = True
except ImportError:
    BACKUP_DISPONIBLE = False


class Command(BaseCommand):
    help = 'Migra datos estáticos de ctos_info_backup.py a SQLite'

    def add_arguments(self, parser):
        parser.add_argument(
            '--limpiar',
            action='store_true',
            help='Borra todos los datos antes de migrar',
        )

    def handle(self, *args, **kwargs):
        if not BACKUP_DISPONIBLE:
            self.stdout.write(self.style.ERROR(
                "❌ No se encontró apps.ctos_info_backup\n"
                "   Por favor, copia tu ctos_info.py actual a ctos_info_backup.py"
            ))
            return

        limpiar = kwargs['limpiar']
        
        if limpiar:
            self.stdout.write(self.style.WARNING("🗑️ Limpiando datos existentes..."))
            Municipio.objects.all().delete()
            Circuito.objects.all().delete()
            HerenciaCircuito.objects.all().delete()
            BloqueAsignacion.objects.all().delete()
            self.stdout.write(self.style.SUCCESS("✅ Datos limpiados"))

        self.stdout.write("🚀 Iniciando migración a SQLite...\n")

        try:
            with transaction.atomic():
                # 1. Municipios
                self.stdout.write("📍 Migrando Municipios...")
                for index, nombre in enumerate(ORDEN_MUNICIPIOS):
                    datos = MAPA_MUNICIPIO_COMPLETO.get(nombre, {})
                    stats = datos.get('estadisticas', {})
                    
                    mun, created = Municipio.objects.update_or_create(
                        nombre_canonico=nombre,
                        defaults={
                            'orden': index,
                            'poblacion': stats.get('poblacion', 0),
                            'cp': stats.get('cp', 0),
                            'circ': stats.get('circ', 0),
                            'clientes': stats.get('clientes', 0),
                            'cant_circuitos': stats.get('cant_circuitos', 0)
                        }
                    )
                    
                    # Crear alias
                    for alias in datos.get('alias_bd', []):
                        MunicipioAlias.objects.get_or_create(
                            municipio=mun, 
                            tipo='normalizacion', 
                            valor=alias
                        )
                    
                    # Crear patrones
                    for patron in datos.get('patrones_texto', []):
                        MunicipioAlias.objects.get_or_create(
                            municipio=mun, 
                            tipo='patron', 
                            valor=patron
                        )
                
                self.stdout.write(self.style.SUCCESS(
                    f"✅ {Municipio.objects.count()} Municipios migrados"
                ))

                # 2. Circuitos 13kV
                self.stdout.write("⚡ Migrando Circuitos 13kV...")
                count_13 = 0
                for item in DATA_CIRCUITOS_13:
                    mun = Municipio.objects.filter(
                        nombre_canonico=item.get('municipio', '')
                    ).first()
                    
                    codigo = str(item.get('codigo', '')).strip()
                    if not codigo:
                        continue
                    
                    Circuito.objects.update_or_create(
                        codigo=codigo,
                        defaults={
                            'nombre': item.get('circuito', ''),
                            'municipio': mun,
                            'voltaje': '13kV',
                            'numero': item.get('no')
                        }
                    )
                    count_13 += 1
                
                self.stdout.write(self.style.SUCCESS(
                    f"✅ {count_13} Circuitos 13kV migrados"
                ))

                # 3. Circuitos 33kV
                self.stdout.write("⚡ Migrando Circuitos 33kV...")
                count_33 = 0
                for item in DATA_CIRCUITOS_33:
                    mun = Municipio.objects.filter(
                        nombre_canonico=item.get('municipio', '')
                    ).first()
                    
                    codigo = str(item.get('codigo', '')).strip()
                    if not codigo:
                        continue
                    
                    # Para 33kV, si el código ya existe, lo actualizamos
                    circuito, created = Circuito.objects.update_or_create(
                        codigo=codigo,
                        defaults={
                            'nombre': item.get('circuito', ''),
                            'municipio': mun,
                            'voltaje': '33kV',
                            'numero': item.get('no')
                        }
                    )
                    count_33 += 1
                
                self.stdout.write(self.style.SUCCESS(
                    f"✅ {count_33} Circuitos 33kV migrados"
                ))

                # 4. Herencias
                self.stdout.write("🔗 Migrando Herencias...")
                count_her = 0
                
                # Herencia Interna 13kV
                for padre, hijos in HERENCIA_INTERNA_13.items():
                    for hijo in hijos:
                        HerenciaCircuito.objects.get_or_create(
                            codigo_padre=str(padre).strip(),
                            codigo_hijo=str(hijo).strip(),
                            tipo='13a13'
                        )
                        count_her += 1
                
                # Herencia Manual 33kV
                for padre, hijos in HERENCIA_MANUAL_33.items():
                    for hijo in hijos:
                        HerenciaCircuito.objects.get_or_create(
                            codigo_padre=str(padre).strip(),
                            codigo_hijo=str(hijo).strip(),
                            tipo='33a13'
                        )
                        count_her += 1
                
                self.stdout.write(self.style.SUCCESS(
                    f"✅ {count_her} Herencias migradas"
                ))

                # 5. Bloques
                self.stdout.write("📦 Migrando Bloques...")
                count_bloq = 0
                for row in RAW_DATA_BLOQUES:
                    if len(row) >= 3:
                        BloqueAsignacion.objects.get_or_create(
                            nombre_original=str(row[0]).strip(),
                            codigo=str(row[1]).strip(),
                            bloque=str(row[2]).strip()
                        )
                        count_bloq += 1
                
                self.stdout.write(self.style.SUCCESS(
                    f"✅ {count_bloq} Bloques migrados"
                ))

        except Exception as e:
            self.stdout.write(self.style.ERROR(f"❌ Error: {e}"))
            return

        self.stdout.write(self.style.SUCCESS(
            "\n🎉 ¡MIGRACIÓN COMPLETADA!\n"
            "   Ahora puedes usar el Admin de Django en /admin"
        ))