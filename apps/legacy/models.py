# apps/legacy/models.py
"""
Modelos del módulo Legacy (integración con sistemas heredados ASP).

Estos modelos representan vistas y tablas existentes en las bases de datos
SQL Server legacy. NO son gestionados por Django (managed = False).

Bases de datos mapeadas:
- sigere (titan): VCausas110, VTIUCMG
- websigere (titan): WebGenEstado
- despacho (pegaso): DespachoDatos
- sigerh (eeh-oc-seq004): SigerhEmpleado

Conexiones desde archivos ASP originales:
- Despacho.asp → MM_Despacho_STRING → pegaso/despacho
- Sigere.asp → MM_Sigere_STRING → titan/sigere
- Sigere_Report.asp → MM_Sigere_Report_STRING → titan/sigere_report
- Generacion.asp/WebSigere.asp → MM_WebSigere_STRING → titan/WebSigere
- Sigerh.asp → MM_Sigerh_STRING → eeh-oc-seq004/sigerh_gx
"""

from django.db import models


# =============================================================================
# MODELOS DE LA BASE DE DATOS 'SIGERE' (Servidor: titan)
# =============================================================================

class VCausas110(models.Model):
    """
    Vista: dbo.V_Causas_110
    
    Origen ASP: Datos.asp
    Base de datos: sigere (servidor: titan)
    Usuario: usuarioweb / Web2User
    
    Contiene información de causas de interrupciones eléctricas.
    Se consulta usando: VCausas110.objects.using('sigere').all()
    O automáticamente via LegacyDatabaseRouter.
    """
    Causa = models.CharField(
        max_length=255, 
        blank=True, 
        null=True,
        verbose_name="Causa principal",
        help_text="Categoría de la interrupción"
    )
    SubCausa = models.CharField(
        max_length=255, 
        blank=True, 
        null=True,
        verbose_name="Sub-causa",
        help_text="Detalle específico de la causa"
    )
    tiu = models.DecimalField(
        max_digits=10, 
        decimal_places=2, 
        blank=True, 
        null=True,
        verbose_name="TIU",
        help_text="Tiempo de Interrupción Unitario"
    )
    Nombre = models.CharField(
        max_length=255, 
        blank=True, 
        null=True,
        verbose_name="Nombre/Descripción"
    )
    Mes = models.IntegerField(
        blank=True, 
        null=True,
        verbose_name="Mes",
        help_text="Número del mes (1-12)"
    )
    
    class Meta:
        managed = False  # 🔑 IMPORTANTE: Django NO gestiona esta tabla/vista
        db_table = 'dbo.V_Causas_110'
        verbose_name = "Causa 110"
        verbose_name_plural = "Causas 110"
        ordering = ['Mes', 'Causa']
    
    def __str__(self):
        if self.Causa and self.SubCausa:
            return f"{self.Causa} - {self.SubCausa}"
        return f"Causa ID: {self.pk or 'N/A'}"


class VTIUCMG(models.Model):
    """
    Vista: dbo.V_TIU_CMG
    
    Origen ASP: Datosindex.asp
    Base de datos: sigere (servidor: titan)
    Usuario: usuarioweb / Web2User
    
    Contiene datos de TIU (Tiempo de Interrupción Unitario) 
    por CMG (Centro de Medición y Gestión).
    """
    Nombre = models.CharField(
        max_length=255, 
        blank=True, 
        null=True,
        verbose_name="Nombre del CMG/Unidad"
    )
    CantClientes = models.IntegerField(
        blank=True, 
        null=True,
        verbose_name="Cantidad de Clientes"
    )
    Distribucion = models.DecimalField(
        max_digits=10, 
        decimal_places=2, 
        blank=True, 
        null=True,
        verbose_name="Distribución (%)"
    )
    Transmision = models.DecimalField(
        max_digits=10, 
        decimal_places=2, 
        blank=True, 
        null=True,
        verbose_name="Transmisión"
    )
    Generacion = models.DecimalField(
        max_digits=10, 
        decimal_places=2, 
        blank=True, 
        null=True,
        verbose_name="Generación"
    )
    Hasta = models.DateTimeField(
        blank=True, 
        null=True,
        verbose_name="Fecha/Hasta",
        help_text="Fecha de vigencia de los datos"
    )
    Mes = models.IntegerField(
        blank=True, 
        null=True,
        verbose_name="Mes"
    )
    
    class Meta:
        managed = False
        db_table = 'dbo.V_TIU_CMG'
        verbose_name = "TIU CMG"
        verbose_name_plural = "TIU CMG"
        ordering = ['-Hasta', 'Nombre']
    
    def __str__(self):
        return f"{self.Nombre or 'N/A'} - Mes {self.Mes or 'N/A'}"


# =============================================================================
# MODELOS DE LA BASE DE DATOS 'WEBSIGERE' (Servidor: titan)
# =============================================================================

class WebGenEstado(models.Model):
    """
    Resultado de Stored Procedure: dbo.Web_Gen_Estado
    
    Origen ASP: Páginas de generación
    Base de datos: WebSigere (servidor: titan)
    Usuario: usuarioweb / Web2User
    
    NOTA IMPORTANTE:
    ----------------
    Los Stored Procedures en SQL Server NO pueden ser consultados directamente
    con el ORM de Django. Se debe usar raw SQL o django-db-connection.
    
    Ver: apps.legacy.queries.py para ejemplos de ejecución de SPs.
    
    Campos de ejemplo - AJUSTAR según los campos reales que retorna tu SP.
    """
    B_sinc = models.DecimalField(
        max_digits=10, 
        decimal_places=2, 
        null=True,
        blank=True,
        verbose_name="B Sincrónico",
        help_text="Valor B del estado sincrónico"
    )
    A_sinc = models.DecimalField(
        max_digits=10, 
        decimal_places=2, 
        null=True,
        blank=True,
        verbose_name="A Sincrónico"
    )
    F_sinc = models.DecimalField(
        max_digits=10, 
        decimal_places=2, 
        null=True,
        blank=True,
        verbose_name="Frecuencia Sincrónica"
    )
    
    # Agrega más campos según retorne tu SP real:
    # Potencia_Activa = models.DecimalField(...)
    # Potencia_Reactiva = models.DecimalField(...)
    # Tension = models.DecimalField(...)
    # Fecha_Hora = models.DateTimeField(...)
    
    class Meta:
        managed = False
        db_table = 'Web_Gen_Estado_Result'  # Tabla temporal o vista de resultados
        verbose_name = "Estado de Generación"
        verbose_name_plural = "Estados de Generación"
    
    def __str__(self):
        return f"Estado Gen - B:{self.B_sinc} A:{self.A_sinc}"


# =============================================================================
# MODELOS DE LA BASE DE DATOS 'DESPACHO' (Servidor: pegaso)
# =============================================================================

class DespachoDatos(models.Model):
    """
    Modelo genérico para datos de operaciones de despacho.
    
    Origen ASP: Despacho.asp
    Base de datos: despacho (servidor: pegaso)
    Usuario: operaciones / operaciones
    
    ⚠️ IMPORTANTE: Ajusta los nombres de campos y db_table
                   según la estructura REAL de tu base de datos.
    """
    id = models.AutoField(primary_key=True)
    descripcion = models.TextField(
        blank=True, 
        null=True,
        verbose_name="Descripción"
    )
    fecha = models.DateTimeField(
        blank=True, 
        null=True,
        verbose_name="Fecha/Hora del registro"
    )
    valor = models.DecimalField(
        max_digits=15, 
        decimal_places=2, 
        blank=True, 
        null=True,
        verbose_name="Valor numérico"
    )
    unidad = models.CharField(
        max_length=50,
        blank=True,
        null=True,
        verbose_name="Unidad de medida"
    )
    estacion = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        verbose_name="Estación/Subestación"
    )
    
    class Meta:
        managed = False
        # ⚠️ CAMBIAR por el nombre REAL de tu tabla en la BD despacho
        db_table = 'dbo.DatosDespacho'  
        verbose_name = "Dato de Despacho"
        verbose_name_plural = "Datos de Despacho"
        ordering = ['-fecha']
    
    def __str__(self):
        return f"{self.estacion or 'N/A'} - {self.fecha.strftime('%d/%m/%Y %H:%M') if self.fecha else 'N/A'}"


# =============================================================================
# MODELOS DE LA BASE DE DATOS 'SIGERH' (Servidor: eeh-oc-seq004)
# =============================================================================

class SigerhEmpleado(models.Model):
    """
    Modelo para datos de empleados/recursos humanos.
    
    Origen ASP: Sigerh.asp
    Base de datos: sigerh_gx (servidor: eeh-oc-seq004)
    Usuario: usuario / user
    
    ⚠️ IMPORTANTE: Ajusta los campos según tu tabla real.
    """
    # Campo primary key - ajustar según tu tabla
    codigo_empleado = models.CharField(
        max_length=20,
        primary_key=True,
        verbose_name="Código del Empleado"
    )
    nombre_completo = models.CharField(
        max_length=255,
        verbose_name="Nombre Completo"
    )
    cargo = models.CharField(
        max_length=255, 
        blank=True, 
        null=True,
        verbose_name="Cargo/Puesto"
    )
    departamento = models.CharField(
        max_length=255, 
        blank=True, 
        null=True,
        verbose_name="Departamento/Área"
    )
    fecha_ingreso = models.DateField(
        blank=True,
        null=True,
        verbose_name="Fecha de Ingreso"
    )
    estado = models.CharField(
        max_length=50,
        default='Activo',
        verbose_name="Estado (Activo/Baja)"
    )
    telefono = models.CharField(
        max_length=20,
        blank=True,
        null=True,
        verbose_name="Teléfono"
    )
    email = models.EmailField(
        blank=True,
        null=True,
        verbose_name="Correo Electrónico"
    )
    
    class Meta:
        managed = False
        # ⚠️ CAMBIAR por el nombre REAL de tu tabla en la BD sigerh_gx
        db_table = 'dbo.Empleados'  
        verbose_name = "Empleado SIGERH"
        verbose_name_plural = "Empleados SIGERH"
        ordering = ['nombre_completo']
    
    def __str__(self):
        return f"{self.nombre_completo} ({self.codigo_empleado})"


# =============================================================================
# MODELOS ADICIONALES (AGREGAR SEGÚN NECESITES)
# =============================================================================

class SigereReporteGenerico(models.Model):
    """
    Modelo genérico para reportes de sigere_report.
    
    Base de datos: sigere_report (servidor: titan)
    """
    id = models.AutoField(primary_key=True)
    titulo = models.CharField(max_length=500, blank=True, null=True)
    descripcion = models.TextField(blank=True, null=True)
    fecha_generacion = models.DateTimeField(blank=True, null=True)
    datos_json = models.TextField(blank=True, null=True)  # Para datos complejos
    
    class Meta:
        managed = False
        db_table = 'dbo.Reportes'  # Ajustar nombre real
        verbose_name = "Reporte SIGEDE"
        verbose_name_plural = "Reportes SIGEDE"


# =============================================================================
# MANAGERS PERSONALIZADOS (OPCION - Para consultas complejas)
# =============================================================================

class LegacyQuerySet(models.query.QuerySet):
    """QuerySet personalizado con métodos útiles para legacy."""
    
    def using_sigere(self):
        """Forzar uso de BD sigere."""
        return self.using('sigere')
    
    def using_websigere(self):
        """Forzar uso de BD websigere."""
        return self.using('websigere')


class LegacyManager(models.Manager):
    """Manager personalizado para modelos legacy."""
    
    def get_queryset(self):
        return LegacyQuerySet(self.model, using=self._db)
    
    def from_sigere(self):
        """Consultar desde BD sigere."""
        return self.get_queryset().using('sigere')
    
    def from_websigere(self):
        """Consultar desde BD websigere."""
        return self.get_queryset().using('websigere')


class Municipio(models.Model):
    """Municipio con sus estadísticas y orden de visualización"""
    nombre_canonico = models.CharField(
        max_length=100, 
        unique=True, 
        verbose_name="Nombre Oficial",
        help_text="Ej: 'Holguín', 'Frank País'"
    )
    orden = models.IntegerField(
        default=0, 
        verbose_name="Orden",
        help_text="Orden de visualización en listados"
    )
    
    # Estadísticas
    poblacion = models.IntegerField(default=0, verbose_name="Población")
    cp = models.IntegerField(default=0, verbose_name="Circuitos Primarios")
    circ = models.IntegerField(default=0, verbose_name="Circuitos Totales")
    clientes = models.IntegerField(default=0, verbose_name="Total Clientes")
    cant_circuitos = models.IntegerField(default=0, verbose_name="Cantidad Circuitos")

    class Meta:
        verbose_name = "Municipio"
        verbose_name_plural = "Municipios"
        ordering = ['orden', 'nombre_canonico']

    def __str__(self):
        return self.nombre_canonico
    
    def get_absolute_url(self):
        return reverse('admin:legacy_municipio_change', args=[self.pk])


class MunicipioAlias(models.Model):
    """Alias para normalización y patrones de búsqueda"""
    TIPO_CHOICES = [
        ('normalizacion', 'Normalización (Alias BD)'),
        ('patron', 'Patrón de Texto (Búsqueda)'),
    ]
    municipio = models.ForeignKey(
        Municipio, 
        on_delete=models.CASCADE, 
        related_name='alias',
        verbose_name="Municipio"
    )
    tipo = models.CharField(max_length=20, choices=TIPO_CHOICES, verbose_name="Tipo")
    valor = models.CharField(
        max_length=100, 
        verbose_name="Valor",
        help_text="Ej: 'Fpais' (normalización) o 'SAO ARRIBA' (patrón)"
    )

    class Meta:
        unique_together = ('municipio', 'tipo', 'valor')
        verbose_name = "Alias / Patrón"
        verbose_name_plural = "Alias / Patrones"
        ordering = ['municipio', 'tipo', 'valor']

    def __str__(self):
        return f"{self.municipio.nombre_canonico} → {self.valor} ({self.tipo})"


class Circuito(models.Model):
    """Circuito eléctrico (13kV o 33kV)"""
    VOLTAGE_CHOICES = [
        ('13kV', '13kV'),
        ('33kV', '33kV'),
    ]
    UBICACION_CHOICES = [
        ('FC', 'Fuera Ciudad'),
        ('C', 'Ciudad'),
    ]

    numero = models.IntegerField(
        null=True, 
        blank=True, 
        verbose_name="Número"
    )
    codigo = models.CharField(
        max_length=50, 
        unique=True, 
        db_index=True,
        verbose_name="Código",
        help_text="Ej: 'H1035', '4035', '6045'"
    )
    nombre = models.CharField(
        max_length=255, 
        verbose_name="Nombre del Circuito",
        help_text="Ej: 'Cto 1 Holguín', 'Nipe-Cueto'"
    )
    municipio = models.ForeignKey(
        Municipio, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True, 
        related_name='circuitos',
        verbose_name="Municipio"
    )
    voltaje = models.CharField(
        max_length=10, 
        choices=VOLTAGE_CHOICES, 
        default='13kV',
        verbose_name="Voltaje"
    )
    bloque = models.PositiveSmallIntegerField(null=True, blank=True)
    ubicacion = models.CharField(
        max_length=2, 
        choices=UBICACION_CHOICES, 
        null=True, 
        blank=True,
    )

    class Meta:
        verbose_name = "Circuito"
        verbose_name_plural = "Circuitos"
        ordering = ['codigo']

    def __str__(self):
        return f"{self.codigo} - {self.nombre}"
    
    def get_municipio_nombre(self):
        return self.municipio.nombre_canonico if self.municipio else "Sin municipio"


class HerenciaCircuito(models.Model):
    """Relación Padre → Hijo para herencia de eventos"""
    TIPO_CHOICES = [
        ('13a13', 'Interna 13kV → 13kV'),
        ('33a13', 'Manual 33kV → 13kV'),
    ]
    codigo_padre = models.CharField(
        max_length=50, 
        db_index=True, 
        verbose_name="Código Padre (Fuente)",
        help_text="Circuito que origina los datos"
    )
    codigo_hijo = models.CharField(
        max_length=50, 
        db_index=True, 
        verbose_name="Código Hijo (Destino)",
        help_text="Circuito que recibe los datos"
    )
    tipo = models.CharField(
        max_length=10, 
        choices=TIPO_CHOICES,
        verbose_name="Tipo de Herencia"
    )

    class Meta:
        unique_together = ('codigo_padre', 'codigo_hijo', 'tipo')
        verbose_name = "Herencia de Circuito"
        verbose_name_plural = "Herencias de Circuitos"
        ordering = ['tipo', 'codigo_padre']

    def __str__(self):
        return f"{self.codigo_padre} → {self.codigo_hijo} ({self.get_tipo_display()})"


class BloqueAsignacion(models.Model):
    """Asignación de circuitos a bloques de switching"""
    nombre_original = models.CharField(
        max_length=255, 
        verbose_name="Nombre Original"
    )
    codigo = models.CharField(
        max_length=50, 
        db_index=True,
        verbose_name="Código"
    )
    bloque = models.CharField(
        max_length=50,
        verbose_name="Bloque",
        help_text="Ej: 'Bloque 1', 'Bloque 2'"
    )

    class Meta:
        verbose_name = "Asignación de Bloque"
        verbose_name_plural = "Asignaciones de Bloques"
        ordering = ['bloque', 'nombre_original']

    def __str__(self):
        return f"{self.nombre_original} ({self.bloque})"