from django.db import models

class AfectacionLinea(models.Model):
    """
    Modelo para la tabla dbo.AfectacionesLinea.
    """
    
    # Mapeo directo a las columnas reales de SQL Server
    instalacion = models.CharField(
        max_length=50, 
        db_column='Instalacion', 
        blank=True, null=True,
        verbose_name="Instalación"
    )
    
    fecha_inicio = models.DateTimeField(
        db_column='FechaInicio', 
        verbose_name="Fecha Inicio"
    )
    
    fecha_fin = models.DateTimeField(
        db_column='FechaFin', 
        blank=True, null=True,
        verbose_name="Fecha Fin"
    )
    
    falla_en = models.IntegerField(
        db_column='FallaEn', 
        blank=True, null=True,
        verbose_name="Falla En (Código Ubicación)",
        help_text="4 = Déficit"
    )
    
    fallada = models.IntegerField(
        db_column='Fallada', 
        blank=True, null=True,
        verbose_name="Fallada"
    )
    
    codigo_circuito = models.CharField(
        max_length=50, 
        db_column='CodigoCircuito', 
        blank=True, null=True
    )
    
    causa = models.IntegerField(
        db_column='Causa', 
        blank=True, null=True
    )
    
    consumidores = models.IntegerField(
        db_column='Consumidores', 
        blank=True, null=True,
        verbose_name="Clientes Afectados"
    )
    
    observaciones = models.TextField(
        db_column='Observaciones', 
        blank=True, null=True
    )

    # Otras columnas vistas en el sample (opcional, pero útiles)
    id_eadministrativa = models.IntegerField(db_column='Id_EAdministrativa', blank=True, null=True)
    num_accion = models.IntegerField(db_column='NumAccion', blank=True, null=True)
    
    class Meta:
        managed = False
        db_table = 'dbo.AfectacionesLinea'  # <--- NOMBRE REAL ENCONTRADO
        verbose_name = "Afectación de Línea"
        verbose_name_plural = "Afectaciones de Líneas"
        ordering = ['-fecha_inicio']

    def __str__(self):
        return f"{self.instalacion} - {self.fecha_inicio.strftime('%d/%m/%Y') if self.fecha_inicio else 'Sin Fecha'}"

    @property
    def tiene_deficit(self):
        """Retorna True si FallaEn es igual a 4."""
        return self.falla_en == 4

    @property
    def duracion_minutos(self):
        if self.fecha_inicio and self.fecha_fin:
            delta = self.fecha_fin - self.fecha_inicio
            return int(delta.total_seconds() / 60)
        return 0


class BloquesManip(models.Model):
    """
    Modelo dinámico para la tabla dbo.BloquesManip.
    """
    class Meta:
        managed = False
        db_table = 'dbo.BloquesManip'
        verbose_name = "Bloque de Manipulación"
        verbose_name_plural = "Bloques de Manipulación"

    def __str__(self):
        return f"Bloque {self.pk}"

class Manipulaciones(models.Model):
    """
    Modelo dinámico para la tabla dbo.manipulaciones.
    """
    class Meta:
        managed = False
        db_table = 'dbo.manipulaciones'
        verbose_name = "Manipulación"
        verbose_name_plural = "Manipulaciones"

    def __str__(self):
        return f"Manipulación {self.pk}"