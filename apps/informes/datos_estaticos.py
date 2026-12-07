# apps/informes/datos_estaticos.py
"""
Datos estáticos de subestaciones - fuente ÚNICA.
Antes estaban duplicados en views.py de este módulo (2 veces).
Al importarse desde aquí, ambos usos quedan sincronizados.
"""

# =========================================================================
    # 1. DATOS ESTÁTICOS DE SUBESTACIONES (Mapeo 33kV → 13kV)
# =========================================================================
DATOS_SUBESTACIONES = [
        # Holguin 110
        {'subestacion': 'Holguin 110', 'nombre_33': '', 'circuito_33': '4230', 'circuito_13': '4230', 'circuito_p': 'Cto 1 Holguín'},
        {'subestacion': 'Holguin 110', 'nombre_33': '', 'circuito_33': '4235', 'circuito_13': '4235', 'circuito_p': 'Cto 2 Holguín'},
        {'subestacion': 'Holguin 110', 'nombre_33': '', 'circuito_33': '4240', 'circuito_13': '4240', 'circuito_p': 'Cto 3 Holguín'},
        {'subestacion': 'Holguin 110', 'nombre_33': '', 'circuito_33': 'H980', 'circuito_13': 'H980', 'circuito_p': 'Cto Alcides Pino'},
        
        # Mayabe
        {'subestacion': 'Mayabe', 'nombre_33': '', 'circuito_33': 'H2005', 'circuito_13': 'H2005', 'circuito_p': 'Cto 11'},
        {'subestacion': 'Mayabe', 'nombre_33': '', 'circuito_33': 'H2010', 'circuito_13': 'H2010', 'circuito_p': 'Cto 12'},
        {'subestacion': 'Mayabe', 'nombre_33': '', 'circuito_33': 'H2015', 'circuito_13': 'H2015', 'circuito_p': 'Cto 13'},
        {'subestacion': 'Mayabe', 'nombre_33': '', 'circuito_33': 'H2020', 'circuito_13': 'H2020', 'circuito_p': 'Cto 14'},
        {'subestacion': 'Mayabe', 'nombre_33': '', 'circuito_33': 'H2025', 'circuito_13': 'H2025', 'circuito_p': 'Cto 15'},
        {'subestacion': 'Mayabe', 'nombre_33': '', 'circuito_33': 'H2030', 'circuito_13': 'H2030', 'circuito_p': 'Cto 16'},
        
        # Guirabo
        {'subestacion': 'Guirabo', 'nombre_33': '', 'circuito_33': 'H2150', 'circuito_13': 'H3720', 'circuito_p': 'Cto 17'},
        {'subestacion': 'Guirabo', 'nombre_33': '', 'circuito_33': 'H2150', 'circuito_13': 'H3770', 'circuito_p': 'Cto 18'},
        {'subestacion': 'Guirabo', 'nombre_33': '', 'circuito_33': 'H2170', 'circuito_13': 'H3845', 'circuito_p': 'Cto 19'},
        {'subestacion': 'Guirabo', 'nombre_33': '', 'circuito_33': 'H2145', 'circuito_13': 'H3840', 'circuito_p': 'Cto 20'},
        {'subestacion': 'Guirabo', 'nombre_33': '', 'circuito_33': 'H2150', 'circuito_13': 'H3775', 'circuito_p': 'Cto 21'},
        {'subestacion': 'Guirabo', 'nombre_33': '', 'circuito_33': 'H2150', 'circuito_13': 'H3725', 'circuito_p': 'Cto 22'},
        
        # Holguin 220 (continuación con todos los datos)
        {'subestacion': 'Hg220- KTP 26Jul', 'nombre_33': 'Hg220- KTP 26Jul', 'circuito_33': '6030', 'circuito_13': '', 'circuito_p': 'Holguin-ZonaIndustrial'},
        {'subestacion': 'Hg220- KTP 26Jul', 'nombre_33': 'Hg220- KTP 26Jul', 'circuito_33': '6030', 'circuito_13': 'H1805', 'circuito_p': 'Cto Baldoza'},

        {'subestacion': 'Hg220 - U. Noris', 'nombre_33': 'Hg220 - U. Noris', 'circuito_33': '6035', 'circuito_13': '', 'circuito_p': ''},
        {'subestacion': 'Hg220 - U. Noris', 'nombre_33': 'Hg220 - U. Noris', 'circuito_33': '6035', 'circuito_13': 'H217', 'circuito_p': 'Cto Z - 2'},
        {'subestacion': 'Hg220 - U. Noris', 'nombre_33': 'Hg220 - U. Noris', 'circuito_33': '6035', 'circuito_13': 'H218', 'circuito_p': 'Cto Z - 1'},
        {'subestacion': 'Hg220 - U. Noris', 'nombre_33': 'Hg220 - U. Noris', 'circuito_33': '6035', 'circuito_13': 'H1540', 'circuito_p': 'Cto Urbano 1'},
        {'subestacion': 'Hg220 - U. Noris', 'nombre_33': 'Hg220 - U. Noris', 'circuito_33': '6035', 'circuito_13': 'H1550', 'circuito_p': 'Cto Urbano 2'},
        {'subestacion': 'Hg220 - U. Noris', 'nombre_33': 'Hg220 - U. Noris', 'circuito_33': '6035', 'circuito_13': 'H1194', 'circuito_p': 'Cto Lote Seco'},

        {'subestacion': 'Hg220-CristinoMaceo', 'nombre_33': 'Hg220-CristinoMaceo', 'circuito_33': '6040', 'circuito_13': '', 'circuito_p': ''},
        {'subestacion': 'Hg220-CristinoMaceo', 'nombre_33': 'Hg220-CristinoMaceo', 'circuito_33': '6040', 'circuito_13': 'H805', 'circuito_p': 'Cto Cacocum 1'},
        {'subestacion': 'Hg220-CristinoMaceo', 'nombre_33': 'Hg220-CristinoMaceo', 'circuito_33': '6040', 'circuito_13': 'H1248', 'circuito_p': 'Cto Cacocum 2'},
        {'subestacion': 'Hg220-CristinoMaceo', 'nombre_33': 'Hg220-CristinoMaceo', 'circuito_33': '6040', 'circuito_13': 'H1153', 'circuito_p': 'Cto CN - 2'},
        {'subestacion': 'Hg220-CristinoMaceo', 'nombre_33': 'Hg220-CristinoMaceo', 'circuito_33': '6040', 'circuito_13': 'H337', 'circuito_p': 'Cto CN - 1'},
        {'subestacion': 'Hg220-CristinoMaceo', 'nombre_33': 'Hg220-CristinoMaceo', 'circuito_33': '6040', 'circuito_13': 'H515', 'circuito_p': 'Cto MA-1'},
        {'subestacion': 'Hg220-CristinoMaceo', 'nombre_33': 'Hg220-CristinoMaceo', 'circuito_33': '6040', 'circuito_13': 'H1355', 'circuito_p': 'Cto MA-2'},

        {'subestacion': 'Hg220 - 20 Rosas', 'nombre_33': 'Hg220 - 20 Rosas', 'circuito_33': '6040', 'circuito_13': 'H1820', 'circuito_p': 'Cto La pata'},

        {'subestacion': 'Hg220 - C. Mir', 'nombre_33': 'Hg220 - C. Mir', 'circuito_33': '6045', 'circuito_13': '', 'circuito_p': ''},
        {'subestacion': 'Hg220 - C. Mir', 'nombre_33': 'Hg220 - C. Mir', 'circuito_33': '6045', 'circuito_13': 'H340', 'circuito_p': 'Cto CC - 1 (Coco 1)'},
        {'subestacion': 'Hg220 - C. Mir', 'nombre_33': 'Hg220 - C. Mir', 'circuito_33': '6045', 'circuito_13': 'H345', 'circuito_p': 'Cto CC - 2 (Coco 2)'},
        {'subestacion': 'Hg220 - C. Mir', 'nombre_33': 'Hg220 - C. Mir', 'circuito_33': '6045', 'circuito_13': 'H035', 'circuito_p': 'M-1'},
        {'subestacion': 'Hg220 - C. Mir', 'nombre_33': 'Hg220 - C. Mir', 'circuito_33': '6045', 'circuito_13': 'H038', 'circuito_p': 'M-2'},
        {'subestacion': 'Hg220 - C. Mir', 'nombre_33': 'Hg220 - C. Mir', 'circuito_33': '6045', 'circuito_13': 'H945', 'circuito_p': 'Mir 2'},
        {'subestacion': 'Hg220 - C. Mir', 'nombre_33': 'Hg220 - C. Mir', 'circuito_33': '6045', 'circuito_13': 'H350', 'circuito_p': 'Mir 1'},
        {'subestacion': 'Hg220 - C. Mir', 'nombre_33': 'Hg220 - C. Mir', 'circuito_33': '6045', 'circuito_13': 'H2200', 'circuito_p': 'Jiquima 1'},
        {'subestacion': 'Hg220 - C. Mir', 'nombre_33': 'Hg220 - C. Mir', 'circuito_33': '6045', 'circuito_13': 'H2205', 'circuito_p': 'Jiquima 2'},
        {'subestacion': 'Hg220 - C. Mir', 'nombre_33': 'Hg220 - C. Mir', 'circuito_33': '6045', 'circuito_13': 'H1320', 'circuito_p': 'Cto San Andres 1'},
        {'subestacion': 'Hg220 - C. Mir', 'nombre_33': 'Hg220 - C. Mir', 'circuito_33': '6045', 'circuito_13': 'H1315', 'circuito_p': 'Cto San Andres 2'},
        {'subestacion': 'Hg220 - C. Mir', 'nombre_33': 'Hg220 - C. Mir', 'circuito_33': '6045', 'circuito_13': 'H1305', 'circuito_p': 'Cto Purnio'},

        {'subestacion': 'Hg220 - 20 Rosas', 'nombre_33': 'Hg220 - 20 Rosas', 'circuito_33': '6050', 'circuito_13': '', 'circuito_p': ''},
        {'subestacion': 'Hg220 - 20 Rosas', 'nombre_33': 'Hg220 - 20 Rosas', 'circuito_33': '6050', 'circuito_13': 'H014', 'circuito_p': 'C1'},
        {'subestacion': 'Hg220 - 20 Rosas', 'nombre_33': 'Hg220 - 20 Rosas', 'circuito_33': '6050', 'circuito_13': 'H653', 'circuito_p': 'C-2'},

        {'subestacion': 'Hg220 - Las Biajacas', 'nombre_33': 'Hg220 - Las Biajacas', 'circuito_33': '4360', 'circuito_13': '', 'circuito_p': ''},
        {'subestacion': 'Hg220 - Las Biajacas', 'nombre_33': 'Hg220 - Las Biajacas', 'circuito_33': '4360', 'circuito_13': 'H1760', 'circuito_p': 'Cto Sao Arriba'},
        {'subestacion': 'Hg220 - Las Biajacas', 'nombre_33': 'Hg220 - Las Biajacas', 'circuito_33': '4360', 'circuito_13': 'H1755', 'circuito_p': 'Piedra Blanca'},

        {'subestacion': 'La Caridad - Freyre', 'nombre_33': 'La Caridad - Freyre', 'circuito_33': '6860', 'circuito_13': '', 'circuito_p': ''},
        {'subestacion': 'La Caridad - Freyre', 'nombre_33': 'La Caridad - Freyre', 'circuito_33': '6860', 'circuito_13': 'H495', 'circuito_p': 'Cto La Caridad'},
        {'subestacion': 'La Caridad - Freyre', 'nombre_33': 'La Caridad - Freyre', 'circuito_33': '6860', 'circuito_13': 'H1045', 'circuito_p': 'Cto Fray Benito'},
        {'subestacion': 'La Caridad - Freyre', 'nombre_33': 'La Caridad - Freyre', 'circuito_33': '6860', 'circuito_13': 'H1796', 'circuito_p': 'Cto Don Lino'},

        {'subestacion': 'La Caridad -P.Eolico', 'nombre_33': 'La Caridad -P.Eolico', 'circuito_33': '6870', 'circuito_13': '', 'circuito_p': ''},
        {'subestacion': 'La Caridad -P.Eolico', 'nombre_33': 'La Caridad -P.Eolico', 'circuito_33': '6870', 'circuito_13': 'M2240', 'circuito_p': 'Cto Pdo Gibara 1'},
        {'subestacion': 'La Caridad -P.Eolico', 'nombre_33': 'La Caridad -P.Eolico', 'circuito_33': '6870', 'circuito_13': 'H820', 'circuito_p': 'Cto Santa María'},
        {'subestacion': 'La Caridad -P.Eolico', 'nombre_33': 'La Caridad -P.Eolico', 'circuito_33': '6870', 'circuito_13': 'H910', 'circuito_p': 'Cto Pdo Gibara 2'},

        {'subestacion': 'La Caridad - Iberia', 'nombre_33': 'La Caridad - Iberia', 'circuito_33': '6880', 'circuito_13': '', 'circuito_p': ''},
        {'subestacion': 'La Caridad - Iberia', 'nombre_33': 'La Caridad - Iberia', 'circuito_33': '6880', 'circuito_13': 'H020', 'circuito_p': 'Iberia 1'},
        {'subestacion': 'La Caridad - Iberia', 'nombre_33': 'La Caridad - Iberia', 'circuito_33': '6880', 'circuito_13': 'H021', 'circuito_p': 'Iberia 2'},
        {'subestacion': 'La Caridad - Iberia', 'nombre_33': 'La Caridad - Iberia', 'circuito_33': '6880', 'circuito_13': 'H2550', 'circuito_p': 'La Naza'},
        {'subestacion': 'La Caridad - Iberia', 'nombre_33': 'La Caridad - Iberia', 'circuito_33': '6880', 'circuito_13': 'H019', 'circuito_p': 'La Sirena'},

        {'subestacion': 'Hg - Velasco', 'nombre_33': 'Hg - Velasco', 'circuito_33': '6880', 'circuito_13': 'H044', 'circuito_p': 'Cto Aguas Claras'},
        {'subestacion': 'Hg - Velasco', 'nombre_33': 'Hg - Velasco', 'circuito_33': '6880', 'circuito_13': 'H1184', 'circuito_p': 'Cto Uñas 1'},
        {'subestacion': 'Hg - Velasco', 'nombre_33': 'Hg - Velasco', 'circuito_33': '6880', 'circuito_13': 'H1345', 'circuito_p': 'Cto Uñas 2'},
        {'subestacion': 'Hg - Velasco', 'nombre_33': 'Hg - Velasco', 'circuito_33': '6880', 'circuito_13': 'H931', 'circuito_p': 'Cto Velasco 1'},
        {'subestacion': 'Hg - Velasco', 'nombre_33': 'Hg - Velasco', 'circuito_33': '6880', 'circuito_13': 'H2335', 'circuito_p': 'Cto Velasco 2 y 3'},

        {'subestacion': 'La Canela-Guardala 1', 'nombre_33': 'La Canela-Guardala 1', 'circuito_33': 'O065', 'circuito_13': '', 'circuito_p': ''},
        {'subestacion': 'La Canela-Guardala 1', 'nombre_33': 'La Canela-Guardala 1', 'circuito_33': 'O065', 'circuito_13': 'H1044', 'circuito_p': 'Cto-Yaguajay'},
        {'subestacion': 'La Canela-Guardala 1', 'nombre_33': 'La Canela-Guardala 1', 'circuito_33': 'O065', 'circuito_13': 'H1069', 'circuito_p': 'Cto-Cañadon'},
        {'subestacion': 'La Canela-Pesquero 1', 'nombre_33': 'La Canela-Pesquero 1', 'circuito_33': 'O070', 'circuito_13': '', 'circuito_p': ''},
        {'subestacion': 'La Canela-Pesquero 1', 'nombre_33': 'La Canela-Pesquero 1', 'circuito_33': 'O070', 'circuito_13': 'H173', 'circuito_p': 'Cto Freyre 3'},
        {'subestacion': 'La Canela-Pesquero 1', 'nombre_33': 'La Canela-Pesquero 1', 'circuito_33': 'O070', 'circuito_13': 'H1117', 'circuito_p': 'Cto Freyre 2'},
        {'subestacion': 'La Canela-Pesquero 1', 'nombre_33': 'La Canela-Pesquero 1', 'circuito_33': 'O070', 'circuito_13': 'H530', 'circuito_p': 'Cto Freyre 1'},
        {'subestacion': 'La Canela-Pesquero 1', 'nombre_33': 'La Canela-Pesquero 1', 'circuito_33': 'O070', 'circuito_13': 'H960', 'circuito_p': 'Cto Melilla'},
        {'subestacion': 'La Canela-Pesquero 1', 'nombre_33': 'La Canela-Pesquero 1', 'circuito_33': 'O070', 'circuito_13': 'H965', 'circuito_p': 'Cto Vita'},

        {'subestacion': 'La Canela-Guardala 2', 'nombre_33': 'La Canela-Guardala 2', 'circuito_33': 'O075', 'circuito_13': '', 'circuito_p': ''},
        {'subestacion': 'La Canela-Guardala 2', 'nombre_33': 'La Canela-Guardala 2', 'circuito_33': 'O075', 'circuito_13': 'H920', 'circuito_p': 'Gvaca 1 Destierro'},
        {'subestacion': 'La Canela-Guardala 2', 'nombre_33': 'La Canela-Guardala 2', 'circuito_33': 'O075', 'circuito_13': 'H590', 'circuito_p': 'Cto-Gvaca-2 (La Playa)'},
        {'subestacion': 'La Canela-Guardala 2', 'nombre_33': 'La Canela-Guardala 2', 'circuito_33': 'O075', 'circuito_13': 'H594', 'circuito_p': 'Cto-Gvaca-3 (Las Brisas)'},
        {'subestacion': 'La Canela-Guardala 2', 'nombre_33': 'La Canela-Guardala 2', 'circuito_33': 'O075', 'circuito_13': 'H914', 'circuito_p': 'Cto-Gvaca-4 (Estero Ciego)'},

        {'subestacion': 'La Canela-Pesquero 2', 'nombre_33': 'La Canela-Pesquero 2', 'circuito_33': 'O080', 'circuito_13': '', 'circuito_p': ''},
        {'subestacion': 'La Canela-Pesquero 2', 'nombre_33': 'La Canela-Pesquero 2', 'circuito_33': 'O080', 'circuito_13': 'O023', 'circuito_p': 'Cto-Pesquero-2'},
        {'subestacion': 'La Canela-Pesquero 2', 'nombre_33': 'La Canela-Pesquero 2', 'circuito_33': 'O080', 'circuito_13': 'O040', 'circuito_p': 'Cto-Yuraguanal-2'},
        {'subestacion': 'La Canela-Pesquero 2', 'nombre_33': 'La Canela-Pesquero 2', 'circuito_33': 'O080', 'circuito_13': 'O034', 'circuito_p': 'Cto-Pesquero-1'},
        {'subestacion': 'La Canela-Pesquero 2', 'nombre_33': 'La Canela-Pesquero 2', 'circuito_33': 'O080', 'circuito_13': 'O026', 'circuito_p': 'Cto-Yuraguanal-1'},

        {'subestacion': 'Nipe-Cueto', 'nombre_33': 'Nipe-Cueto', 'circuito_33': '4035', 'circuito_13': '', 'circuito_p': ''},
        {'subestacion': 'Nipe-Cueto', 'nombre_33': 'Nipe-Cueto', 'circuito_33': '4035', 'circuito_13': '4707', 'circuito_p': 'Cto Pdo Cueto'},
        {'subestacion': 'Nipe-Cueto', 'nombre_33': 'Nipe-Cueto', 'circuito_33': 'O395', 'circuito_13': 'H2620', 'circuito_p': 'Cto Caballeria'},
        {'subestacion': 'Nipe-Cueto', 'nombre_33': 'Nipe-Cueto', 'circuito_33': 'O395', 'circuito_13': 'H1218', 'circuito_p': 'Cto Marcané'},
        {'subestacion': 'Nipe-Cueto', 'nombre_33': 'Nipe-Cueto', 'circuito_33': 'O395', 'circuito_13': 'H3005', 'circuito_p': 'Cto Alto Cedro'},
        {'subestacion': 'Nipe-Cueto', 'nombre_33': 'Nipe-Cueto', 'circuito_33': 'O395', 'circuito_13': 'H1035', 'circuito_p': 'Cto Birán'},

        {'subestacion': 'Nipe - Báguano', 'nombre_33': 'Nipe - Báguano', 'circuito_33': '4040', 'circuito_13': '', 'circuito_p': ''},
        {'subestacion': 'Nipe - Báguano', 'nombre_33': 'Nipe - Báguano', 'circuito_33': '4040', 'circuito_13': 'H2460', 'circuito_p': 'Cto Baguanos 2'},
        {'subestacion': 'Nipe - Báguano', 'nombre_33': 'Nipe - Báguano', 'circuito_33': '4040', 'circuito_13': 'H2455', 'circuito_p': 'Cto Baguanos 3'},
        {'subestacion': 'Nipe - Báguano', 'nombre_33': 'Nipe - Báguano', 'circuito_33': '4040', 'circuito_13': 'H1870', 'circuito_p': 'Cto Palmarito'},
        {'subestacion': 'Nipe - Báguano', 'nombre_33': 'Nipe - Báguano', 'circuito_33': '4040', 'circuito_13': 'H2430', 'circuito_p': 'Cto Tacámara'},

        {'subestacion': 'Nipe - Mayarí', 'nombre_33': 'Nipe - Mayarí', 'circuito_33': '6170', 'circuito_13': '', 'circuito_p': ''},
        {'subestacion': 'Nipe - Mayarí', 'nombre_33': 'Nipe - Mayarí', 'circuito_33': '6170', 'circuito_13': 'H2040', 'circuito_p': 'Cto Pinares'},
        {'subestacion': 'Nipe - Mayarí', 'nombre_33': 'Nipe - Mayarí', 'circuito_33': '6170', 'circuito_13': 'H1872', 'circuito_p': 'Cto Arroyo Seco'},
        {'subestacion': 'Nipe - Mayarí', 'nombre_33': 'Nipe - Mayarí', 'circuito_33': '6170', 'circuito_13': 'MD5', 'circuito_p': 'Cto Guaro'},
        {'subestacion': 'Nipe - Mayarí', 'nombre_33': 'Nipe - Mayarí', 'circuito_33': '6170', 'circuito_13': 'H1825', 'circuito_p': 'Juan Vicente'},

        {'subestacion': 'Nipe - Juliana', 'nombre_33': 'Nipe - Juliana', 'circuito_33': '6175', 'circuito_13': 'H1830', 'circuito_p': 'Cto Nipe'},

        {'subestacion': 'Nipe - Tacajó', 'nombre_33': 'Nipe - Tacajó', 'circuito_33': '6580', 'circuito_13': '', 'circuito_p': ''},
        {'subestacion': 'Nipe - Tacajó', 'nombre_33': 'Nipe - Tacajó', 'circuito_33': '6580', 'circuito_13': 'H1100', 'circuito_p': 'Cto Tacajó 1'},
        {'subestacion': 'Nipe - Tacajó', 'nombre_33': 'Nipe - Tacajó', 'circuito_33': '6580', 'circuito_13': 'H1101', 'circuito_p': 'Cto Tacajó 2'},
        {'subestacion': 'Nipe - Tacajó', 'nombre_33': 'Nipe - Tacajó', 'circuito_33': '6580', 'circuito_13': 'H1852', 'circuito_p': 'Herrera'},
        {'subestacion': 'Nipe - Tacajó', 'nombre_33': 'Nipe - Tacajó', 'circuito_33': '6580', 'circuito_13': 'H1807', 'circuito_p': 'Cto Deleyte'},
        {'subestacion': 'Nipe - Tacajó', 'nombre_33': 'Nipe - Tacajó', 'circuito_33': '6580', 'circuito_13': 'H2701', 'circuito_p': 'Cto Alcalá'},

        {'subestacion': 'Banes - Nicaragua', 'nombre_33': 'Banes - Nicaragua', 'circuito_33': 'H2120', 'circuito_13': '', 'circuito_p': ''},
        {'subestacion': 'Banes - Nicaragua', 'nombre_33': 'Banes - Nicaragua', 'circuito_33': 'H2120', 'circuito_13': 'H1050', 'circuito_p': 'Cto Nicaragua'},
        {'subestacion': 'Banes - Nicaragua', 'nombre_33': 'Banes - Nicaragua', 'circuito_33': 'H2120', 'circuito_13': 'H1040', 'circuito_p': 'Cto Banes 4'},
        {'subestacion': 'Banes - Nicaragua', 'nombre_33': 'Banes - Nicaragua', 'circuito_33': 'H2120', 'circuito_13': 'H807', 'circuito_p': 'Cto Banes 5'},

        {'subestacion': 'Banes - Banes', 'nombre_33': 'Banes - Banes', 'circuito_33': 'H2125', 'circuito_13': '', 'circuito_p': ''},
        {'subestacion': 'Banes - Banes', 'nombre_33': 'Banes - Banes', 'circuito_33': 'H2125', 'circuito_13': '4510', 'circuito_p': 'Cto Banes 1'},
        {'subestacion': 'Banes - Banes', 'nombre_33': 'Banes - Banes', 'circuito_33': 'H2125', 'circuito_13': '4515', 'circuito_p': 'Cto Banes 2'},
        {'subestacion': 'Banes - Banes', 'nombre_33': 'Banes - Banes', 'circuito_33': 'H2125', 'circuito_13': 'H1375', 'circuito_p': 'Cto-Retrete'},

        {'subestacion': 'Banes - Antilla', 'nombre_33': 'Banes - Antilla', 'circuito_33': 'H2130', 'circuito_13': '', 'circuito_p': ''},
        {'subestacion': 'Banes - Antilla', 'nombre_33': 'Banes - Antilla', 'circuito_33': 'H2130', 'circuito_13': 'H1034', 'circuito_p': 'Los Negritos'},
        {'subestacion': 'Banes - Antilla', 'nombre_33': 'Banes - Antilla', 'circuito_33': 'H2130', 'circuito_13': 'H2939', 'circuito_p': 'Cto Cortadera'},
        {'subestacion': 'Banes - Antilla', 'nombre_33': 'Banes - Antilla', 'circuito_33': 'H2130', 'circuito_13': 'M2230', 'circuito_p': 'Pdo Antilla I'},
        {'subestacion': 'Banes - Antilla', 'nombre_33': 'Banes - Antilla', 'circuito_33': 'H2130', 'circuito_13': 'H1915', 'circuito_p': 'Pdo Antilla II'},
        {'subestacion': 'Banes - Antilla', 'nombre_33': 'Banes - Antilla', 'circuito_33': 'H2130', 'circuito_13': 'H2897', 'circuito_p': 'Cto Pdo Ramon Antilla'},

        {'subestacion': 'Nicaro - Pinares', 'nombre_33': 'Nicaro - Pinares', 'circuito_33': '4460', 'circuito_13': '', 'circuito_p': ''},
        {'subestacion': 'Nicaro - Pinares', 'nombre_33': 'Nicaro - Pinares', 'circuito_33': '4460', 'circuito_13': 'H1875', 'circuito_p': 'Cto Ocujal'},
        {'subestacion': 'Nicaro - Pinares', 'nombre_33': 'Nicaro - Pinares', 'circuito_33': '4460', 'circuito_13': 'H202', 'circuito_p': 'Cto Melones'},
        {'subestacion': 'Nicaro - Pinares', 'nombre_33': 'Nicaro - Pinares', 'circuito_33': '4460', 'circuito_13': 'H949', 'circuito_p': 'Cto Guerrita'},
        {'subestacion': 'Nicaro - Pinares', 'nombre_33': 'Nicaro - Pinares', 'circuito_33': '4460', 'circuito_13': 'H1735', 'circuito_p': 'Cto Arroyo del Medio'},
        {'subestacion': 'Nicaro - Pinares', 'nombre_33': 'Nicaro - Pinares', 'circuito_33': '4460', 'circuito_13': 'H001', 'circuito_p': 'Cto Mayari 2'},
        {'subestacion': 'Nicaro - Pinares', 'nombre_33': 'Nicaro - Pinares', 'circuito_33': '4460', 'circuito_13': 'H1090', 'circuito_p': 'Cto Guatemala'},
        {'subestacion': 'Nicaro - Pinares', 'nombre_33': 'Nicaro - Pinares', 'circuito_33': '4460', 'circuito_13': 'H2195', 'circuito_p': 'Cto Revolución'},
        {'subestacion': 'Nicaro - Pinares', 'nombre_33': 'Nicaro - Pinares', 'circuito_33': '4460', 'circuito_13': '4455', 'circuito_p': 'Cto Mayari 1'},

        {'subestacion': 'Nicaro - Fabrica 1', 'nombre_33': 'Nicaro - Fabrica 1', 'circuito_33': '4465', 'circuito_13': 'H1030', 'circuito_p': 'Cto Pdo Felton'},
        {'subestacion': 'Nicaro - Fabrica 1', 'nombre_33': 'Nicaro - Fabrica', 'circuito_33': '6390', 'circuito_13': '', 'circuito_p': 'LSTE Nicaro - Fábrica 2'},
        {'subestacion': 'Nicaro - Fabrica 1', 'nombre_33': 'Nicaro - Fabrica', 'circuito_33': '6390', 'circuito_13': 'H1810', 'circuito_p': 'Cto La Pasa'},
        {'subestacion': 'Nicaro - Fabrica 1', 'nombre_33': 'Nicaro - Fabrica', 'circuito_33': '6390', 'circuito_13': 'H644', 'circuito_p': 'Cto Pdo Nicaro'},

        {'subestacion': 'Nicaro - Cabonico', 'nombre_33': 'Nicaro - Cabonico', 'circuito_33': '4470', 'circuito_13': '', 'circuito_p': ''},
        {'subestacion': 'Nicaro - Cabonico', 'nombre_33': 'Nicaro - Cabonico', 'circuito_33': '4470', 'circuito_13': 'H271', 'circuito_p': 'Cto Dos Bahias'},
        {'subestacion': 'Nicaro - Cabonico', 'nombre_33': 'Nicaro - Cabonico', 'circuito_33': '4470', 'circuito_13': 'H1262', 'circuito_p': 'Cto Cabonico'},
        {'subestacion': 'Nicaro - Cabonico', 'nombre_33': 'Nicaro - Cabonico', 'circuito_33': '4470', 'circuito_13': 'H1226', 'circuito_p': 'Cto Barredera'},
        {'subestacion': 'Nicaro - Cabonico', 'nombre_33': 'Nicaro - Cabonico', 'circuito_33': '4470', 'circuito_13': 'H335', 'circuito_p': 'Cto Pdo F Pais'},
        {'subestacion': 'Nicaro - Cabonico', 'nombre_33': 'Nicaro - Cabonico', 'circuito_33': '4470', 'circuito_13': 'H1110', 'circuito_p': 'Cto Camaronera'},
        {'subestacion': 'Nicaro - Cabonico', 'nombre_33': 'Nicaro - Cabonico', 'circuito_33': '4470', 'circuito_13': 'H477', 'circuito_p': 'Cto El Purio'},
        {'subestacion': 'Nicaro - Cabonico', 'nombre_33': 'Nicaro - Cabonico', 'circuito_33': '4470', 'circuito_13': 'H475', 'circuito_p': 'Cto Pdo Levisa'},

        {'subestacion': 'Moa220 - V.Checas', 'nombre_33': 'Moa220 - V.Checas', 'circuito_33': 'O560', 'circuito_13': '', 'circuito_p': ''},
        {'subestacion': 'Moa220 - V.Checas', 'nombre_33': 'Moa220 - V.Checas', 'circuito_33': 'O560', 'circuito_13': 'H2070', 'circuito_p': 'Cto Moa 2 Caribe'},
        {'subestacion': 'Moa220 - V.Checas', 'nombre_33': 'Moa220 - V.Checas', 'circuito_33': 'O560', 'circuito_13': 'H546', 'circuito_p': 'Cto Moa 9 Viviendas Checas'},
        {'subestacion': 'Moa220 - V.Checas', 'nombre_33': 'Moa220 - V.Checas', 'circuito_33': 'O560', 'circuito_13': 'H955', 'circuito_p': 'Cto Moa 5 Miraflores'},

        {'subestacion': 'Moa220-Puerto-PGorda', 'nombre_33': 'Moa220-Puerto-PGorda', 'circuito_33': 'O565', 'circuito_13': '', 'circuito_p': ''},
        {'subestacion': 'Moa220-Puerto-PGorda', 'nombre_33': 'Moa220-Puerto-PGorda', 'circuito_33': 'O565', 'circuito_13': 'H2546', 'circuito_p': 'Cto Moa 3 Rolo Arriba'},
        {'subestacion': 'Moa220-Puerto-PGorda', 'nombre_33': 'Moa220-Puerto-PGorda', 'circuito_33': 'OH2', 'circuito_13': 'OH204', 'circuito_p': 'Cto Moa 12 Puerto'},
        {'subestacion': 'Moa220-Puerto-PGorda', 'nombre_33': 'Moa220-Puerto-PGorda', 'circuito_33': 'O565', 'circuito_13': 'H136', 'circuito_p': 'Cto Moa 6 Rolo'},
        {'subestacion': 'Moa220-Puerto-PGorda', 'nombre_33': 'Moa220-Puerto-PGorda', 'circuito_33': 'O565', 'circuito_13': 'H2075', 'circuito_p': 'Cto Moa 1 Playa'},
        {'subestacion': 'Moa220-Puerto-PGorda', 'nombre_33': 'Moa220-Puerto-PGorda', 'circuito_33': 'O565', 'circuito_13': 'H1910', 'circuito_p': 'Cto Moa 8 Quemado del Negro'},

        {'subestacion': 'Moa220 - Sagua', 'nombre_33': 'Moa220 - Sagua', 'circuito_33': 'O570', 'circuito_13': '', 'circuito_p': ''},
        {'subestacion': 'Moa220 - Sagua', 'nombre_33': 'Moa220 - Sagua', 'circuito_33': 'O570', 'circuito_13': 'H1777', 'circuito_p': 'Cto Moa 7 Yaguaneque'},
        {'subestacion': 'Moa220 - Sagua', 'nombre_33': 'Moa220 - Sagua', 'circuito_33': 'O570', 'circuito_13': 'H1850', 'circuito_p': 'Cto Moa 10 Farallones'},
        {'subestacion': 'Moa220 - Sagua', 'nombre_33': 'Moa220 - Sagua', 'circuito_33': 'O332', 'circuito_13': 'H969', 'circuito_p': 'Cto Sagua 4 (Juan Paz)'},
        {'subestacion': 'Moa220 - Sagua', 'nombre_33': 'Moa220 - Sagua', 'circuito_33': 'O570', 'circuito_13': 'H1799', 'circuito_p': 'Los Indios'},
        {'subestacion': 'Moa220 - Sagua', 'nombre_33': 'Moa220 - Sagua', 'circuito_33': 'O570', 'circuito_13': 'H540', 'circuito_p': 'Cto Sagua 2 (Los Jobos)'},
        {'subestacion': 'Moa220 - Sagua', 'nombre_33': 'Moa220 - Sagua', 'circuito_33': 'O570', 'circuito_13': 'H540', 'circuito_p': 'Cto Sagua 3 (El Sitio)'},
        {'subestacion': 'Moa220 - Sagua', 'nombre_33': 'Moa220 - Sagua', 'circuito_33': 'O332', 'circuito_13': 'H1180', 'circuito_p': 'Cto El Carmen'},
        {'subestacion': 'Moa220 - Sagua', 'nombre_33': 'Moa220 - Sagua', 'circuito_33': 'O570', 'circuito_13': 'H420', 'circuito_p': 'Sagua 1'},

        {'subestacion': 'Moa220 - Moa Nueva', 'nombre_33': 'Moa220 - Moa Nueva', 'circuito_33': 'O585', 'circuito_13': '', 'circuito_p': ''},
        {'subestacion': 'Moa220 - Moa Nueva', 'nombre_33': 'Moa220 - Moa Nueva', 'circuito_33': 'O585', 'circuito_13': 'H2035', 'circuito_p': 'Cto Moa 4 Los Mangos'},
        {'subestacion': 'Moa220 - Moa Nueva', 'nombre_33': 'Moa220 - Moa Nueva', 'circuito_33': 'O585', 'circuito_13': 'H2080', 'circuito_p': 'Cto Moa 11 A Mestre'},

        {'subestacion': 'Moa220 - Potab.Bombe', 'nombre_33': 'Moa220 - Potab.Bombe', 'circuito_33': 'O590', 'circuito_13': '', 'circuito_p': 'LSTE Moa Bombeo Potabilizadora'},
]