from django.core.management.base import BaseCommand
import requests
import time
import math
from pathlib import Path
from django.conf import settings

class Command(BaseCommand):
    help = 'Pre-descarga todos los tiles de Holguín para uso offline'

    def handle(self, *args, **options):
        # Bounding box de Holguín
        LAT_MIN, LAT_MAX = 20.3, 21.6
        LNG_MIN, LNG_MAX = -77.0, -74.6
        ZOOM_LEVELS = range(8, 12)
        
        def lat_lng_to_tile(lat, lng, zoom):
            n = 2.0 ** zoom
            xtile = int((lng + 180.0) / 360.0 * n)
            lat_rad = math.radians(lat)
            ytile = int((1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n)
            return xtile, ytile
        
        tiles_dir = Path(settings.BASE_DIR) / 'apps' / 'mapa' / 'static' / 'mapa' / 'tiles'
        tiles_dir.mkdir(parents=True, exist_ok=True)
        
        total_tiles = 0
        downloaded = 0
        skipped = 0
        errors = 0
        
        self.stdout.write(self.style.HTTP_INFO('🗺️  Pre-cargando tiles de Holguín...'))
        self.stdout.write(f'Directorio: {tiles_dir}')
        self.stdout.write('')
        
        for zoom in ZOOM_LEVELS:
            x_min, y_min = lat_lng_to_tile(LAT_MAX, LNG_MIN, zoom)
            x_max, y_max = lat_lng_to_tile(LAT_MIN, LNG_MAX, zoom)
            
            num_tiles = (x_max - x_min + 1) * (y_max - y_min + 1)
            self.stdout.write(f'📍 Zoom {zoom}: {num_tiles} tiles')
            
            for x in range(x_min, x_max + 1):
                for y in range(y_min, y_max + 1):
                    total_tiles += 1
                    
                    tile_path = tiles_dir / str(zoom) / str(x) / f"{y}.png"
                    
                    # Si ya existe, saltar
                    if tile_path.exists() and tile_path.stat().st_size > 0:
                        skipped += 1
                        continue
                    
                    try:
                        url = f"https://tile.openstreetmap.org/{zoom}/{x}/{y}.png"
                        headers = {'User-Agent': 'SigeDe-Mapa/1.0'}
                        
                        response = requests.get(url, headers=headers, timeout=10)
                        response.raise_for_status()
                        
                        tile_path.parent.mkdir(parents=True, exist_ok=True)
                        with open(tile_path, 'wb') as f:
                            f.write(response.content)
                        
                        downloaded += 1
                        
                        if downloaded % 10 == 0:
                            self.stdout.write(f'  ✅ {downloaded} tiles descargados...', ending='\r')
                        
                        time.sleep(0.1)  # Respetar política de OSM
                        
                    except Exception as e:
                        errors += 1
                        self.stdout.write(f'  ❌ Error en {zoom}/{x}/{y}: {e}')
            
            self.stdout.write(f'  ✓ Zoom {zoom} completado ({downloaded} tiles)')
        
        self.stdout.write('')
        self.stdout.write(self.style.SUCCESS('=' * 60))
        self.stdout.write(self.style.SUCCESS('📊 RESUMEN'))
        self.stdout.write(self.style.SUCCESS('=' * 60))
        self.stdout.write(f'Total de tiles:      {total_tiles}')
        self.stdout.write(f'Descargados nuevos:  {downloaded}')
        self.stdout.write(f'Ya existentes:       {skipped}')
        self.stdout.write(f'Errores:             {errors}')
        self.stdout.write(self.style.SUCCESS('=' * 60))
        self.stdout.write(self.style.SUCCESS('✅ ¡Mapa de Holguín listo para uso offline!'))