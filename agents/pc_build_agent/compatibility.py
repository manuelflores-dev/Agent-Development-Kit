"""
Hardware compatibility validation module.
Handles socket, RAM, form factor and power compatibility checks.
"""
import json
from typing import Dict, Any, List, Tuple

# Socket compatibility mapping (CPU socket -> compatible motherboard sockets)
SOCKET_MAP = {
    # AMD
    'AM4': ['AM4'],
    'AM5': ['AM5'],
    # Intel
    'LGA1700': ['LGA1700'],
    'LGA1851': ['LGA1851'],
    'LGA1200': ['LGA1200'],
    'LGA1151': ['LGA1151'],
}

# RAM type compatibility by socket
RAM_COMPATIBILITY = {
    'AM4': ['DDR4'],
    'AM5': ['DDR5'],
    'LGA1700': ['DDR4', 'DDR5'],  # Depends on motherboard
    'LGA1851': ['DDR5'],
    'LGA1200': ['DDR4'],
    'LGA1151': ['DDR4'],
}

# Form factor compatibility (case -> compatible motherboards)
FORM_FACTOR_COMPATIBILITY = {
    'ATX': ['ATX', 'MICRO-ATX', 'MINI-ITX'],
    'MICRO-ATX': ['MICRO-ATX', 'MINI-ITX'],
    'MINI-ITX': ['MINI-ITX'],
    'FULL-TOWER': ['ATX', 'E-ATX', 'MICRO-ATX', 'MINI-ITX'],
    'MID-TOWER': ['ATX', 'MICRO-ATX', 'MINI-ITX'],
    'MINI-TOWER': ['MICRO-ATX', 'MINI-ITX'],
}

# Estimated power consumption (TDP) by component type
POWER_ESTIMATES = {
    'PROCESADOR': {'min': 65, 'max': 170},
    'TARJETA DE VIDEO': {'min': 75, 'max': 350},
    'MEMORIA': {'min': 5, 'max': 10},
    'DISCO': {'min': 5, 'max': 15},
    'SSD': {'min': 3, 'max': 7},
    'MOTHERBOARD': {'min': 30, 'max': 80},
}


def extraer_atributo(producto: Dict[str, Any], clave: str) -> Any:
    """Extract an attribute from product's Atributos_json field."""
    try:
        if not producto.get('Atributos_json'):
            return None
        attrs = json.loads(producto['Atributos_json'])
        return attrs.get(clave)
    except (json.JSONDecodeError, TypeError):
        return None


def detectar_socket_cpu(producto: Dict[str, Any]) -> str:
    """Detect CPU socket from product description or attributes."""
    # Try from attributes first
    socket = extraer_atributo(producto, 'socket')
    if socket:
        return socket.upper()
    
    # Fallback: detect from description
    desc = (producto.get('Descripcion', '') + ' ' + producto.get('Subfamilia', '')).upper()
    
    for socket_name in ['AM5', 'AM4', 'LGA1851', 'LGA1700', 'LGA1200', 'LGA1151']:
        if socket_name in desc:
            return socket_name
    
    # Infer from CPU type
    if 'AMD' in desc:
        if 'RYZEN 7000' in desc or 'RYZEN 9000' in desc or '7XXX' in desc:
            return 'AM5'
        return 'AM4'
    elif 'INTEL' in desc:
        # Core Ultra = LGA1851
        if 'CORE ULTRA' in desc:
            return 'LGA1851'
        # 12th, 13th, 14th Gen = LGA1700
        if '14TH' in desc or '14 GEN' in desc or '14 GENERACION' in desc:
            return 'LGA1700'
        if '13TH' in desc or '13 GEN' in desc or '13 GENERACION' in desc:
            return 'LGA1700'
        if '12TH' in desc or '12 GEN' in desc or '12 GENERACION' in desc:
            return 'LGA1700'
        # 10th, 11th Gen = LGA1200
        if '11TH' in desc or '11 GEN' in desc or '11 GENERACION' in desc:
            return 'LGA1200'
        if '10TH' in desc or '10 GEN' in desc or '10 GENERACION' in desc:
            return 'LGA1200'
        # Default for older Intel
        return 'LGA1200'
    
    return None


def detectar_socket_motherboard(producto: Dict[str, Any]) -> str:
    """Detect motherboard socket from product description or attributes."""
    socket = extraer_atributo(producto, 'socket')
    if socket:
        return socket.upper()
    
    desc = (producto.get('Descripcion', '') + ' ' + producto.get('Subfamilia', '')).upper()
    subfamilia = producto.get('Subfamilia', '').upper()
    
    # Check subfamilia first
    if 'AM5' in subfamilia:
        return 'AM5'
    elif 'AM4' in subfamilia:
        return 'AM4'
    elif '1700' in subfamilia:
        return 'LGA1700'
    elif '1851' in subfamilia:
        return 'LGA1851'
    elif '1200' in subfamilia:
        return 'LGA1200'
    
    # Check description
    for socket_name in ['AM5', 'AM4', 'LGA1851', 'LGA1700', 'LGA1200', 'LGA1151']:
        if socket_name in desc:
            return socket_name
    
    return None


def detectar_tipo_ram(producto: Dict[str, Any]) -> str:
    """Detect RAM type (DDR4/DDR5) from product."""
    tipo = extraer_atributo(producto, 'tipo_memoria')
    if tipo:
        return tipo.upper()
    
    desc = producto.get('Descripcion', '').upper()
    if 'DDR5' in desc:
        return 'DDR5'
    elif 'DDR4' in desc:
        return 'DDR4'
    return None


def detectar_form_factor(producto: Dict[str, Any]) -> str:
    """Detect form factor from product (case or motherboard) - reads from Atributos_json."""
    # Try 'factor de forma' field from Atributos_json (actual DB field name)
    ff = (extraer_atributo(producto, 'factor de forma') or 
          extraer_atributo(producto, 'form_factor') or 
          extraer_atributo(producto, 'factor_forma'))
    if ff:
        return ff.upper().replace(' ', '-')  # Normalize: "mini tower" -> "MINI-TOWER"
    
    desc = producto.get('Descripcion', '').upper()
    
    # Motherboard form factors
    if 'MINI-ITX' in desc or 'MINI ITX' in desc:
        return 'MINI-ITX'
    elif 'MICRO-ATX' in desc or 'MICRO ATX' in desc or 'MATX' in desc:
        return 'MICRO-ATX'
    elif 'E-ATX' in desc or 'EATX' in desc:
        return 'E-ATX'
    elif 'ATX' in desc:
        return 'ATX'
    
    # Case form factors
    if 'FULL' in desc and 'TOWER' in desc:
        return 'FULL-TOWER'
    elif 'MID' in desc and 'TOWER' in desc:
        return 'MID-TOWER'
    elif 'MINI' in desc and 'TOWER' in desc:
        return 'MINI-TOWER'
    elif 'MICRO' in desc and 'TOWER' in desc:
        return 'MICRO-TOWER'
    
    return None


def detectar_mb_form_factors_soportados(gabinete: Dict[str, Any]) -> list:
    """Get list of motherboard form factors supported by a case from Atributos_json."""
    ff_str = extraer_atributo(gabinete, 'formas de factor de tarjeta madre soportadas')
    if ff_str:
        form_factors = []
        for ff in ff_str.split(','):
            ff_clean = ff.strip().upper().replace(' ', '-')
            form_factors.append(ff_clean)
        return form_factors
    return []


def tiene_fuente_incluida(gabinete: Dict[str, Any]) -> tuple:
    """Check if a case includes a power supply and return its wattage."""
    import re
    incluida = extraer_atributo(gabinete, 'fuente de alimentación incluida')
    if incluida and incluida.lower() == 'si':
        watts_str = extraer_atributo(gabinete, 'fuente de alimentación')
        if watts_str:
            match = re.search(r'(\d+)', watts_str)
            if match:
                return True, int(match.group(1))
        return True, 0
    return False, 0


def estimar_tdp(producto: Dict[str, Any]) -> int:
    """Estimate TDP/power consumption for a component - uses realistic values."""
    # Try from attributes first
    tdp = extraer_atributo(producto, 'tdp') or extraer_atributo(producto, 'consumo')
    if tdp:
        return int(tdp)
    
    subfamilia = producto.get('Subfamilia', '').upper()
    desc = producto.get('Descripcion', '').upper()
    
    # CPU-specific estimation based on model
    if 'PROCESADOR' in subfamilia or 'CPU' in desc:
        # i3/Ryzen 3 = ~65W, i5/Ryzen 5 = ~65-85W, i7/i9/Ryzen 7/9 = ~105-170W
        if 'I3' in desc or 'RYZEN 3' in desc or 'RYZEN3' in desc:
            return 65
        elif 'I5' in desc or 'RYZEN 5' in desc or 'RYZEN5' in desc:
            return 75
        elif 'I7' in desc or 'I9' in desc or 'RYZEN 7' in desc or 'RYZEN 9' in desc:
            return 125
        return 75  # Default for unknown CPU
    
    # GPU-specific - only if present
    if 'TARJETA DE VIDEO' in subfamilia or 'VIDEO' in subfamilia:
        if 'RTX 40' in desc or 'RX 70' in desc or 'RX 9' in desc:
            return 250  # High-end
        elif 'RTX 30' in desc or 'RX 60' in desc:
            return 180  # Mid-range
        return 150  # Default GPU
    
    # Other components - use minimal realistic values
    if 'MEMORIA' in subfamilia or 'RAM' in desc:
        return 5
    if 'SSD' in subfamilia or 'NVME' in desc:
        return 5
    if 'MADRE' in subfamilia or 'MOTHERBOARD' in desc:
        return 40
    
    return 10  # Default for unknown components


def validar_compatibilidad_cpu_motherboard(cpu: Dict, motherboard: Dict) -> Tuple[bool, str]:
    """Validate CPU and motherboard socket compatibility."""
    socket_cpu = detectar_socket_cpu(cpu)
    socket_mb = detectar_socket_motherboard(motherboard)
    
    if not socket_cpu:
        return False, "No se pudo detectar el socket del procesador"
    if not socket_mb:
        return False, "No se pudo detectar el socket de la tarjeta madre"
    
    if socket_cpu == socket_mb:
        return True, f"✓ Socket {socket_cpu} compatible"
    
    return False, f"✗ Socket incompatible: CPU {socket_cpu} vs Motherboard {socket_mb}"


def validar_compatibilidad_ram_motherboard(ram: Dict, motherboard: Dict) -> Tuple[bool, str]:
    """Validate RAM and motherboard compatibility."""
    tipo_ram = detectar_tipo_ram(ram)
    socket_mb = detectar_socket_motherboard(motherboard)
    
    if not tipo_ram:
        return True, "⚠ No se pudo detectar tipo de RAM, verificar manualmente"
    if not socket_mb:
        return True, "⚠ No se pudo detectar socket de motherboard"
    
    tipos_compatibles = RAM_COMPATIBILITY.get(socket_mb, [])
    
    if tipo_ram in tipos_compatibles:
        return True, f"✓ RAM {tipo_ram} compatible con socket {socket_mb}"
    
    return False, f"✗ RAM {tipo_ram} no compatible con socket {socket_mb} (requiere {', '.join(tipos_compatibles)})"


def validar_compatibilidad_gabinete_motherboard(gabinete: Dict, motherboard: Dict) -> Tuple[bool, str]:
    """Validate case and motherboard form factor compatibility."""
    ff_gabinete = detectar_form_factor(gabinete)
    ff_mb = detectar_form_factor(motherboard)
    
    if not ff_gabinete:
        return True, "⚠ No se pudo detectar factor forma del gabinete"
    if not ff_mb:
        return True, "⚠ No se pudo detectar factor forma de la motherboard"
    
    compatibles = FORM_FACTOR_COMPATIBILITY.get(ff_gabinete, [])
    
    if ff_mb in compatibles or ff_gabinete in ['ATX', 'FULL-TOWER', 'MID-TOWER']:
        return True, f"✓ Gabinete {ff_gabinete} compatible con motherboard {ff_mb}"
    
    return False, f"✗ Gabinete {ff_gabinete} no soporta motherboard {ff_mb}"


def calcular_potencia_requerida(componentes: Dict[str, Dict]) -> int:
    """Calculate total power requirement for all components."""
    total = 0
    for nombre, producto in componentes.items():
        if producto:
            total += estimar_tdp(producto)
    
    # Add 20% safety margin
    return int(total * 1.2)


def validar_fuente_poder(fuente: Dict, componentes: Dict[str, Dict]) -> Tuple[bool, str]:
    """Validate PSU has enough wattage for components."""
    potencia_requerida = calcular_potencia_requerida(componentes)
    
    # Try to get PSU wattage
    potencia_fuente = extraer_atributo(fuente, 'watts') or extraer_atributo(fuente, 'potencia')
    
    if not potencia_fuente:
        # Try to extract from description
        desc = fuente.get('Descripcion', '')
        import re
        match = re.search(r'(\d{3,4})\s*[Ww]', desc)
        if match:
            potencia_fuente = int(match.group(1))
    
    if not potencia_fuente:
        return True, f"⚠ No se pudo detectar potencia de la fuente. Se requieren ~{potencia_requerida}W"
    
    potencia_fuente = int(potencia_fuente)
    
    if potencia_fuente >= potencia_requerida:
        return True, f"✓ Fuente de {potencia_fuente}W suficiente para {potencia_requerida}W requeridos"
    
    return False, f"✗ Fuente de {potencia_fuente}W insuficiente. Se requieren mínimo {potencia_requerida}W"


def validar_configuracion_completa(config: Dict[str, Dict]) -> Dict[str, Any]:
    """
    Validate entire PC configuration for compatibility.
    Returns dict with overall status and individual check results.
    """
    resultados = []
    compatible = True
    
    cpu = config.get('procesador')
    motherboard = config.get('motherboard')
    ram = config.get('ram')
    gabinete = config.get('gabinete')
    fuente = config.get('fuente')
    
    # CPU ↔ Motherboard
    if cpu and motherboard:
        ok, msg = validar_compatibilidad_cpu_motherboard(cpu, motherboard)
        resultados.append(msg)
        compatible = compatible and ok
    
    # RAM ↔ Motherboard
    if ram and motherboard:
        ok, msg = validar_compatibilidad_ram_motherboard(ram, motherboard)
        resultados.append(msg)
        compatible = compatible and ok
    
    # Gabinete ↔ Motherboard
    if gabinete and motherboard:
        ok, msg = validar_compatibilidad_gabinete_motherboard(gabinete, motherboard)
        resultados.append(msg)
        compatible = compatible and ok
    
    # Fuente ↔ Todos los componentes
    if fuente:
        ok, msg = validar_fuente_poder(fuente, config)
        resultados.append(msg)
        compatible = compatible and ok
    
    return {
        'compatible': compatible,
        'validaciones': resultados,
        'resumen': 'Configuración compatible ✓' if compatible else 'Hay problemas de compatibilidad ✗'
    }
