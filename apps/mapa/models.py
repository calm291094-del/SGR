from django.db import models

class CoordenadasCircuito(models.Model):
    codigo = models.CharField(max_length=50, unique=True, primary_key=True)
    nombre = models.CharField(max_length=200, blank=True, null=True)
    municipio = models.CharField(max_length=100, blank=True, null=True)
    latitud = models.FloatField()
    longitud = models.FloatField()
    actualizado_por = models.CharField(max_length=100, blank=True, null=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = 'Coordenada Circuito'
        verbose_name_plural = 'Coordenadas Circuitos'
        
    def __str__(self):
        return f"{self.codigo} - {self.nombre}"