"""
ADK Tools for PC Build Agent - Simplified version.
"""
from typing import Dict, List, Any
from .db import buscar_componente, buscar_por_codigo, buscar_productos
from .compatibility import (
    validar_configuracion_completa,
    detectar_socket_cpu,
    RAM_COMPATIBILITY
)

# Budget allocation percentages by use case
BUDGET_ALLOCATION = {
    'gaming': {
        'cpu': 0.25, 'motherboard': 0.12, 'ram': 0.12,
        'ssd': 0.10, 'gpu': 0.30, 'gabinete': 0.05, 'fuente': 0.06
    },
    'oficina': {
        'cpu': 0.30, 'motherboard': 0.15, 'ram': 0.15,
        'ssd': 0.22, 'gpu': 0.0, 'gabinete': 0.08, 'fuente': 0.08  # Menos en gabinete/fuente para oficina
    },
    'diseño': {
        'cpu': 0.28, 'motherboard': 0.12, 'ram': 0.18,
        'ssd': 0.15, 'gpu': 0.18, 'gabinete': 0.04, 'fuente': 0.05
    },
    'general': {
        'cpu': 0.28, 'motherboard': 0.14, 'ram': 0.14,
        'ssd': 0.14, 'gpu': 0.15, 'gabinete': 0.07, 'fuente': 0.08
    }
}


def generar_configuracion_completa(
    uso: str,
    presupuesto: float,
    preferencia_cpu: str = 'cualquiera',
    incluir_gpu: bool = True,
    incluir_perifericos: bool = False
) -> Dict[str, Any]:
    """Genera PC completa basada en uso y presupuesto con auto-corrección de compatibilidad."""
    from .compatibility import (
        detectar_socket_motherboard,
        detectar_form_factor,
        validar_compatibilidad_cpu_motherboard,
        validar_compatibilidad_gabinete_motherboard
    )
    
    uso = uso.lower() if uso else 'general'
    if uso not in BUDGET_ALLOCATION:
        uso = 'general'
    
    allocation = BUDGET_ALLOCATION[uso].copy()
    
    # Adjust if no GPU
    if not incluir_gpu:
        gpu_budget = allocation.get('gpu', 0)
        allocation['gpu'] = 0
        allocation['cpu'] += gpu_budget * 0.5
        allocation['ram'] += gpu_budget * 0.3
        allocation['ssd'] += gpu_budget * 0.2
    
    # Si incluye periféricos, reservar 15% del presupuesto
    presupuesto_pc = presupuesto * (0.85 if incluir_perifericos else 1.0)
    presupuesto_perifericos = presupuesto * 0.15 if incluir_perifericos else 0
    
    config = {}
    
    # Determinar si necesita CPU con gráficos integrados
    requiere_igpu = not incluir_gpu
    
    # ========== PASO 1: Selección inicial de componentes ==========
    
    # 1. CPU
    cpu_budget = presupuesto_pc * allocation['cpu']
    cpus = buscar_componente('cpu', precio_max=cpu_budget, preferencia=preferencia_cpu, requiere_igpu=requiere_igpu)
    if cpus:
        config['procesador'] = cpus[0]
        socket = detectar_socket_cpu(cpus[0])
    else:
        socket = 'AM4'
    
    # 2. Motherboard (match socket)
    mb_budget = presupuesto_pc * allocation['motherboard']
    motherboards = buscar_componente('motherboard', precio_max=mb_budget, preferencia=socket)
    if motherboards:
        config['motherboard'] = motherboards[0]
    
    # 3. RAM (según socket)
    ram_budget = presupuesto_pc * allocation['ram']
    rams = buscar_componente('ram', precio_max=ram_budget, preferencia=socket)
    if rams:
        config['ram'] = rams[0]
    
    # 4. SSD (filtrar alta gama para oficina)
    ssd_budget = presupuesto_pc * allocation['ssd']
    ssds = buscar_componente('ssd', precio_max=ssd_budget, uso=uso)
    if ssds:
        config['almacenamiento'] = ssds[0]
    
    # 5. GPU
    if incluir_gpu and allocation['gpu'] > 0:
        gpu_budget = presupuesto_pc * allocation['gpu']
        gpus = buscar_componente('gpu', precio_max=gpu_budget)
        if gpus:
            config['gpu'] = gpus[0]
    
    # 6. Gabinete (filtrar por uso - evitar gamer para oficina)
    from .compatibility import tiene_fuente_incluida, estimar_tdp
    
    case_budget = presupuesto_pc * allocation['gabinete']
    cases = buscar_componente('gabinete', precio_max=case_budget, uso=uso)
    if cases:
        config['gabinete'] = cases[0]
    
    # 7. Fuente - verificar si el gabinete ya tiene fuente incluida
    fuente_incluida = False
    fuente_watts = 0
    
    if 'gabinete' in config:
        tiene, watts = tiene_fuente_incluida(config['gabinete'])
        if tiene:
            fuente_incluida = True
            fuente_watts = watts
    
    # Estimar consumo total del sistema
    consumo_total = 0
    for comp in config.values():
        if isinstance(comp, dict):
            consumo_total += estimar_tdp(comp)
    consumo_con_margen = int(consumo_total * 1.25)  # 25% margen
    
    # Si gabinete tiene fuente suficiente, no comprar fuente aparte
    if fuente_incluida and fuente_watts >= consumo_con_margen:
        config['fuente_incluida_en_gabinete'] = fuente_watts
    else:
        # Buscar fuente por separado
        psu_budget = presupuesto_pc * allocation['fuente']
        psus = buscar_componente('fuente', precio_max=psu_budget, uso=uso)
        if psus:
            config['fuente'] = psus[0]
    
    # ========== PASO 2: Auto-corrección de compatibilidad ==========
    
    max_intentos = 3
    for intento in range(max_intentos):
        problemas_resueltos = True
        
        # Verificar CPU ↔ Motherboard
        if 'procesador' in config and 'motherboard' in config:
            ok, msg = validar_compatibilidad_cpu_motherboard(config['procesador'], config['motherboard'])
            if not ok:
                # Buscar motherboard compatible con el socket del CPU
                socket_cpu = detectar_socket_cpu(config['procesador'])
                nuevas_mb = buscar_componente('motherboard', precio_max=mb_budget * 1.2, preferencia=socket_cpu, limit=5)
                for mb in nuevas_mb:
                    ok_nuevo, _ = validar_compatibilidad_cpu_motherboard(config['procesador'], mb)
                    if ok_nuevo:
                        config['motherboard'] = mb
                        problemas_resueltos = False  # Reintentar validación
                        break
        
        # Verificar Gabinete ↔ Motherboard (form factor)
        if 'gabinete' in config and 'motherboard' in config:
            ok, msg = validar_compatibilidad_gabinete_motherboard(config['gabinete'], config['motherboard'])
            if not ok:
                # Buscar gabinete compatible con el form factor de la motherboard
                ff_mb = detectar_form_factor(config['motherboard'])
                # Buscar un gabinete más grande
                nuevos_gab = buscar_componente('gabinete', precio_max=case_budget * 1.5, limit=10)
                for gab in nuevos_gab:
                    ok_nuevo, _ = validar_compatibilidad_gabinete_motherboard(gab, config['motherboard'])
                    if ok_nuevo:
                        config['gabinete'] = gab
                        problemas_resueltos = False
                        break
        
        if problemas_resueltos:
            break
    
    # ========== PASO 3: Periféricos ==========
    
    if incluir_perifericos and presupuesto_perifericos > 0:
        monitor_budget = presupuesto_perifericos * 0.60
        teclado_budget = presupuesto_perifericos * 0.20
        mouse_budget = presupuesto_perifericos * 0.20
        
        monitores = buscar_componente('monitor', precio_max=monitor_budget)
        if monitores:
            config['monitor'] = monitores[0]
        
        teclados = buscar_componente('teclado', precio_max=teclado_budget, uso=uso)
        if teclados:
            config['teclado'] = teclados[0]
        
        mouses = buscar_componente('mouse', precio_max=mouse_budget, uso=uso)
        if mouses:
            config['mouse'] = mouses[0]
    
    # ========== PASO 4: Formatear salida ==========
    
    configuracion = {}
    total = 0.0
    fuente_en_gabinete = config.pop('fuente_incluida_en_gabinete', None)
    
    for tipo, producto in config.items():
        if not isinstance(producto, dict):
            continue
        precio = float(producto.get('precio', 0))
        total += precio
        
        descripcion = producto.get('Descripcion', '')[:80]
        if tipo == 'gabinete' and fuente_en_gabinete:
            descripcion += f' (INCLUYE FUENTE {fuente_en_gabinete}W)'
        
        configuracion[tipo] = {
            'codigo': producto.get('Codigo', ''),
            'noparte': producto.get('Noparte', ''),
            'descripcion': descripcion,
            'marca': producto.get('Marca', ''),
            'precio': precio,
            'stock_total': producto.get('stock_total', 0)
        }
    
    # Validación final
    compatibilidad = validar_configuracion_completa(config)
    
    notas = f"Configuración optimizada para {uso}."
    if incluir_perifericos:
        notas += " Incluye periféricos."
    if fuente_en_gabinete:
        notas += f" El gabinete incluye fuente de {fuente_en_gabinete}W."
    
    return {
        'configuracion': configuracion,
        'total': round(total, 2),
        'presupuesto': presupuesto,
        'presupuesto_usado': f"{(total/presupuesto*100):.1f}%" if presupuesto > 0 else "0%",
        'compatibilidad': compatibilidad,
        'uso_optimizado': uso,
        'notas': notas
    }



def formatear_respuesta_cliente(configuracion: Dict[str, Any]) -> str:
    """Formatea configuración a tabla markdown con todos los detalles."""
    if 'error' in configuracion:
        return f"❌ Error: {configuracion['error']}"
    
    config = configuracion.get('configuracion', {})
    
    if not config:
        return "❌ No se encontraron componentes disponibles para tu presupuesto."
    
    lineas = [
        "# 🖥️ Tu PC Personalizada\n",
        "## Componentes Seleccionados\n"
    ]
    
    nombres = {
        'procesador': '🔲 **Procesador**',
        'motherboard': '🔌 **Tarjeta Madre**',
        'ram': '💾 **Memoria RAM**',
        'almacenamiento': '💿 **SSD**',
        'gpu': '🎮 **Tarjeta de Video**',
        'gabinete': '📦 **Gabinete**',
        'fuente': '⚡ **Fuente de Poder**',
        # Periféricos
        'monitor': '🖥️ **Monitor**',
        'teclado': '⌨️ **Teclado**',
        'mouse': '🖱️ **Mouse**'
    }
    
    for comp in ['procesador', 'motherboard', 'ram', 'almacenamiento', 'gpu', 'gabinete', 'fuente', 'monitor', 'teclado', 'mouse']:
        if comp in config:
            item = config[comp]
            nombre = nombres.get(comp, comp)
            lineas.append(f"{nombre}")
            lineas.append(f"- {item.get('descripcion', '')[:60]}")
            lineas.append(f"- **Código:** {item.get('codigo', 'N/A')} | **No. Parte:** {item.get('noparte', 'N/A')}")
            lineas.append(f"- **Precio:** ${item.get('precio', 0):,.2f} | **Stock:** {item.get('stock_total', 0)} unidades")
            lineas.append("")
    
    total = configuracion.get('total', 0)
    presupuesto = configuracion.get('presupuesto', 0)
    usado = configuracion.get('presupuesto_usado', 'N/A')
    
    lineas.extend([
        "---",
        f"## 💰 Resumen",
        f"- **Total:** ${total:,.2f} MXN",
        f"- **Presupuesto:** ${presupuesto:,.2f} MXN",
        f"- **Utilizado:** {usado}",
        ""
    ])
    
    # Agregar sección de validación de compatibilidad
    compatibilidad = configuracion.get('compatibilidad', {})
    validaciones = compatibilidad.get('validaciones', [])
    
    if validaciones:
        es_compatible = compatibilidad.get('compatible', True)
        icono = "✅" if es_compatible else "⚠️"
        titulo = "Compatibilidad Verificada" if es_compatible else "Advertencias de Compatibilidad"
        
        lineas.append(f"## {icono} {titulo}")
        for v in validaciones:
            lineas.append(f"- {v}")
        lineas.append("")
    
    lineas.append(f"*{configuracion.get('notas', '')}*")
    
    return "\n".join(lineas)


def validar_compatibilidad(componentes: Dict[str, str]) -> Dict[str, Any]:
    """Valida compatibilidad entre componentes."""
    config_completa = {}
    for tipo, codigo in componentes.items():
        if codigo:
            producto = buscar_por_codigo(codigo)
            if producto:
                config_completa[tipo] = producto
    
    if not config_completa:
        return {'compatible': False, 'validaciones': ['No hay componentes']}
    
    return validar_configuracion_completa(config_completa)


def buscar_componentes_por_categoria(categoria: str, precio_max: float = None, limite: int = 5) -> Dict[str, Any]:
    """Busca productos por categoría."""
    productos = buscar_componente(categoria, precio_max, limit=limite)
    
    resultados = []
    for p in productos:
        resultados.append({
            'codigo': p.get('Codigo', ''),
            'descripcion': p.get('Descripcion', '')[:80],
            'marca': p.get('Marca', ''),
            'precio': float(p.get('precio', 0))
        })
    
    return {'categoria': categoria, 'encontrados': len(resultados), 'productos': resultados}
