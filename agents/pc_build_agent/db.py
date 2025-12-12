"""
Database connection module for PC Build Agent.
Handles MariaDB connections with context manager pattern.
"""
import os
import json
import mysql.connector
from contextlib import contextmanager
from typing import List, Dict, Any, Optional
from dotenv import load_dotenv

load_dotenv()

DB_CONFIG = {
    'host': os.getenv('DB_HOST'),
    'port': int(os.getenv('DB_PORT')),
    'user': os.getenv('DB_USER'),
    'password': os.getenv('DB_PASSWORD'),
    'database': os.getenv('DB_NAME'),
    'charset': 'utf8mb4',
    'collation': 'utf8mb4_general_ci'
}

# Mapeo de categorías a subfamilias reales en la DB
CATEGORIA_SUBFAMILIA = {
    'cpu_amd': 'PROCESADORES AMD',
    'cpu_intel': 'PROCESADORES INTEL',  
    'motherboard_am4': 'T. MADRE SOCKET AM4',
    'motherboard_am5': 'T. MADRE SOCKET AM5',
    'motherboard_1700': 'T. MADRE SOCKET 1700',
    'motherboard_1851': 'T. MADRE SOCKET 1851',
    'motherboard_1200': 'T.MADRE SOCKET 1200',
    'gpu': 'TARJETAS DE VIDEO',
    'ssd': 'SSD UNIDADES',
    'gabinete': 'GABINETES COMPUTADORA',
    'fuente': 'FUENTES DE PODER',
    'ram': 'MEMORIAS',
    'disipador': 'DISIPADORES',
    # Periféricos
    'monitor': 'MONITORES LED/LCD',
    'mouse': 'MOUSE OPTICOS/LASER',
    'teclado': 'TECLADOS ALAMBRICOS',
    'kit_teclado_mouse': 'TECLADO+RATON ALAMBRICO',
}


@contextmanager
def get_connection():
    """Context manager for database connections."""
    conn = None
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        yield conn
    finally:
        if conn and conn.is_connected():
            conn.close()


def calcular_stock_total(stock_json: str) -> int:
    """Calcula el stock total sumando todas las sucursales del JSON."""
    try:
        if not stock_json:
            return 0
        stock_data = json.loads(stock_json) if isinstance(stock_json, str) else stock_json
        if isinstance(stock_data, dict):
            return sum(int(v) for v in stock_data.values() if isinstance(v, (int, float, str)) and str(v).isdigit())
        return 0
    except (json.JSONDecodeError, TypeError, ValueError):
        return 0


def buscar_productos(
    subfamilia: str,
    precio_max: float = None,
    solo_stock: bool = False,  # Cambiado a False por defecto para no filtrar por stock JSON
    limit: int = 5
) -> List[Dict[str, Any]]:
    """
    Search products by category (subfamilia) with optional filters.
    Returns top products ordered by price descending (best value first).
    """
    query = """
        SELECT 
            Codigo,
            Noparte,
            Descripcion,
            Marca,
            Subfamilia,
            Precio1 as precio,
            Stock,
            Atributos_json
        FROM producto_ensamble
        WHERE Subfamilia LIKE %s
          AND Precio1 > 0
    """
    params = [f'%{subfamilia}%']
    
    if precio_max:
        query += " AND Precio1 <= %s"
        params.append(precio_max)
    
    query += " ORDER BY Precio1 DESC LIMIT %s"
    params.append(limit * 2)  # Get extra to filter by stock in Python
    
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(query, tuple(params))
        results = cursor.fetchall()
        cursor.close()
    
    # Filter by stock in Python (since Stock is JSON)
    if solo_stock:
        results = [r for r in results if calcular_stock_total(r.get('Stock', '')) > 0]
    
    # Add computed stock to results
    for r in results:
        r['stock_total'] = calcular_stock_total(r.get('Stock', ''))
    
    return results[:limit]


def buscar_por_codigo(codigo: str) -> Optional[Dict[str, Any]]:
    """Get a specific product by its code."""
    query = """
        SELECT 
            Codigo,
            Noparte,
            Descripcion,
            Marca,
            Subfamilia,
            Precio1 as precio,
            Stock,
            Atributos_json
        FROM producto_ensamble
        WHERE Codigo = %s
        LIMIT 1
    """
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(query, (codigo,))
        result = cursor.fetchone()
        cursor.close()
    
    if result:
        result['stock_total'] = calcular_stock_total(result.get('Stock', ''))
    
    return result


def _filtrar_cpu_con_igpu(cpus: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Filtra CPUs que tienen gráficos integrados.
    - AMD: modelos con 'G' (Ryzen G) o 'Radeon Graphics' en descripción
    - Intel: modelos SIN 'F' al final (i5-12400 sí tiene, i5-12400F no tiene)
    - Excluye cualquier CPU con 'sin gráficos' o 'sin graficos' en descripción
    """
    resultado = []
    for cpu in cpus:
        desc = cpu.get('Descripcion', '').upper()
        
        # Excluir explícitamente CPUs sin gráficos
        if 'SIN GRAFICO' in desc or 'SIN GRÁFICO' in desc:
            continue
        
        # AMD: buscar modelos G o con Radeon Graphics
        if 'AMD' in desc:
            # Modelos con G (ej: 5600G, 8700G) o Radeon Graphics
            if 'RADEON' in desc or 'GRAPHICS' in desc:
                resultado.append(cpu)
            # Buscar patrón de modelo G (ej: "5600G", "8700G")
            elif any(f'{num}G' in desc for num in ['5600', '5700', '8600', '8700', '7600', '7700']):
                resultado.append(cpu)
        # Intel: excluir modelos F (sin gráficos)
        elif 'INTEL' in desc:
            # Los modelos F no tienen gráficos integrados
            # Buscar si tiene F después del número (ej: 12400F, 13600KF)
            import re
            if not re.search(r'\d{4,5}K?F\b', desc):
                resultado.append(cpu)
    
    return resultado

def buscar_componente(tipo: str, precio_max: float = None, preferencia: str = None, limit: int = 3, requiere_igpu: bool = False, uso: str = None) -> List[Dict[str, Any]]:
    """
    Busca componentes por tipo con preferencias opcionales.
    Tipo: cpu, motherboard, gpu, ssd, ram, gabinete, fuente
    requiere_igpu: Si True, solo busca CPUs con gráficos integrados
    uso: Tipo de uso (oficina, gaming, etc.) para filtrar componentes apropiados
    """
    tipo = tipo.lower()
    
    if tipo == 'cpu':
        if preferencia and 'amd' in preferencia.lower():
            subfamilia = 'PROCESADORES AMD'
        elif preferencia and 'intel' in preferencia.lower():
            subfamilia = 'PROCESADORES INTEL'
        else:
            # Buscar ambos
            resultados_amd = buscar_productos('PROCESADORES AMD', precio_max, limit=limit * 2)
            resultados_intel = buscar_productos('PROCESADORES INTEL', precio_max, limit=limit * 2)
            combinados = resultados_amd + resultados_intel
            
            # Filtrar por gráficos integrados si se requiere
            if requiere_igpu:
                combinados = _filtrar_cpu_con_igpu(combinados)
            
            combinados.sort(key=lambda x: float(x.get('precio', 0)), reverse=True)
            return combinados[:limit]
        
        # Buscar en la subfamilia específica
        resultados = buscar_productos(subfamilia, precio_max, limit=limit * 3)
        
        # Filtrar por gráficos integrados si se requiere
        if requiere_igpu:
            resultados = _filtrar_cpu_con_igpu(resultados)
        
        return resultados[:limit]
    elif tipo == 'motherboard':
        if preferencia:
            if 'am4' in preferencia.lower():
                subfamilia = 'T. MADRE SOCKET AM4'
            elif 'am5' in preferencia.lower():
                subfamilia = 'T. MADRE SOCKET AM5'
            elif '1700' in preferencia.lower():
                subfamilia = 'T. MADRE SOCKET 1700'
            elif '1851' in preferencia.lower():
                subfamilia = 'T. MADRE SOCKET 1851'
            elif '1200' in preferencia.lower():
                subfamilia = 'T.MADRE SOCKET 1200'  # Nota: sin espacio después del punto
            else:
                subfamilia = 'T. MADRE'
        else:
            subfamilia = 'T. MADRE'
    elif tipo == 'gpu':
        subfamilia = 'TARJETAS DE VIDEO'
    elif tipo == 'ssd':
        subfamilia = 'SSD UNIDADES'  # Use the correct category for internal SSDs
    elif tipo == 'ram':
        # Seleccionar DDR4 o DDR5 según el socket
        if preferencia:
            pref = preferencia.upper()
            if pref in ['AM4', 'LGA1200', 'LGA1151']:
                # Sockets que solo soportan DDR4
                return buscar_productos('MEMORIAS RAM DIMM DDR4', precio_max, limit=limit)
            elif pref in ['AM5', 'LGA1851']:
                # Sockets que solo soportan DDR5
                return buscar_productos('MEMORIAS RAM DIMM DDR5', precio_max, limit=limit)
            elif pref == 'LGA1700':
                # LGA1700 soporta ambos, preferir DDR5
                resultados = buscar_productos('MEMORIAS RAM DIMM DDR5', precio_max, limit=limit)
                if resultados:
                    return resultados
                return buscar_productos('MEMORIAS RAM DIMM DDR4', precio_max, limit=limit)
        # Default: DDR4 (más común)
        return buscar_productos('MEMORIAS RAM DIMM DDR4', precio_max, limit=limit)
    elif tipo == 'gabinete':
        subfamilia = 'GABINETES COMPUTADORA'  # Más específico que solo 'GABINETES'
    elif tipo == 'fuente':
        subfamilia = 'FUENTES DE PODER'
    # Periféricos
    elif tipo == 'monitor':
        subfamilia = 'MONITORES LED/LCD'
    elif tipo == 'mouse':
        subfamilia = 'MOUSE OPTICOS/LASER'
    elif tipo == 'teclado':
        subfamilia = 'TECLADOS ALAMBRICOS'
    else:
        subfamilia = tipo
    
    # Get results and filter out external SSDs for SSD searches
    resultados = buscar_productos(subfamilia, precio_max, limit=limit * 3)
    
    if tipo == 'ssd':
        # Filter out external SSDs
        resultados = [r for r in resultados if 'extern' not in r.get('Descripcion', '').lower()]
    
    if tipo == 'gabinete':
        # Filtrar accesorios - solo gabinetes reales
        resultados = [r for r in resultados 
                      if 'soporte' not in r.get('Descripcion', '').lower()
                      and 'bracket' not in r.get('Descripcion', '').lower()
                      and 'accesorio' not in r.get('Descripcion', '').lower()]
    
    # Filtrar productos gamer/premium para uso de oficina
    if uso and uso.lower() == 'oficina':
        if tipo in ['gabinete', 'fuente', 'mouse', 'teclado']:
            resultados = [r for r in resultados 
                          if 'gamer' not in r.get('Descripcion', '').lower()
                          and 'gaming' not in r.get('Descripcion', '').lower()
                          and 'rgb' not in r.get('Descripcion', '').lower()
                          and 'argb' not in r.get('Descripcion', '').lower()
                          and 'tuf' not in r.get('Descripcion', '').lower()
                          and 'rog' not in r.get('Descripcion', '').lower()]
        
        # Filtrar SSDs de alta gama para oficina (no necesitan rendimiento extremo)
        if tipo == 'ssd':
            resultados = [r for r in resultados 
                          if 'black' not in r.get('Descripcion', '').lower()
                          and 'pro' not in r.get('Descripcion', '').lower()
                          and 'extreme' not in r.get('Descripcion', '').lower()
                          and 'firecuda' not in r.get('Descripcion', '').lower()]
    
    return resultados[:limit]
