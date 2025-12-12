"""
PC Build Agent v3 - LlmAgent Simple con Tools
El LLM decide naturalmente cuándo conversar vs cuándo buscar productos.
"""
import logging
from typing import Dict, Any, List

from google.adk.agents import LlmAgent
from google.adk.models.lite_llm import LiteLlm

from .tools import (
    generar_configuracion_completa,
    formatear_respuesta_cliente,
    validar_compatibilidad,
    buscar_componentes_por_categoria
)
from .db import buscar_componente, buscar_por_codigo

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# ==================== HERRAMIENTAS PARA EL LLM ====================

def armar_pc(
    uso: str,
    presupuesto: float,
    preferencia_cpu: str = "cualquiera",
    incluir_gpu: bool = True,
    incluir_perifericos: bool = False
) -> str:
    """
    Genera una configuración completa de PC basada en los requisitos del usuario.
    
    Args:
        uso: Tipo de uso (gaming, oficina, diseño, programacion)
        presupuesto: Presupuesto en pesos mexicanos
        preferencia_cpu: Preferencia de marca CPU (amd, intel, cualquiera)
        incluir_gpu: Si debe incluir tarjeta de video dedicada
        incluir_perifericos: Si debe incluir monitor, teclado, mouse
    
    Returns:
        Configuración formateada lista para mostrar al cliente
    """
    try:
        # Determinar si necesita GPU dedicada según el uso
        if uso.lower() in ['gaming', 'diseño']:
            incluir_gpu = True
        elif uso.lower() == 'oficina':
            incluir_gpu = False
        
        config = generar_configuracion_completa(
            uso=uso,
            presupuesto=presupuesto,
            preferencia_cpu=preferencia_cpu,
            incluir_gpu=incluir_gpu,
            incluir_perifericos=incluir_perifericos
        )
        
        respuesta = formatear_respuesta_cliente(config)
        
        return respuesta
        
    except Exception as e:
        logger.error(f"Error generando configuración: {e}")
        return f"❌ Error al generar la configuración: {str(e)}"


def buscar_productos(categoria: str, precio_maximo: float = None, cantidad: int = 5) -> str:
    """
    Busca productos disponibles en una categoría específica.
    
    Args:
        categoria: Tipo de componente (cpu, motherboard, gpu, ram, ssd, gabinete, fuente)
        precio_maximo: Precio máximo en pesos mexicanos (opcional)
        cantidad: Cantidad de resultados a mostrar (default 5)
    
    Returns:
        Lista de productos encontrados con precios y stock
    """
    try:
        resultado = buscar_componentes_por_categoria(categoria, precio_maximo, cantidad)
        
        if not resultado.get('productos'):
            return f"No encontré productos en la categoría '{categoria}'"
        
        lineas = [f"📦 **{categoria.upper()}** - {resultado['encontrados']} encontrados:\n"]
        
        for p in resultado['productos']:
            lineas.append(f"- **{p['descripcion'][:50]}** | ${p['precio']:,.2f} | {p['marca']}")
        
        return "\n".join(lineas)
        
    except Exception as e:
        logger.error(f"Error buscando productos: {e}")
        return f"❌ Error en búsqueda: {str(e)}"


def obtener_producto(codigo: str) -> str:
    """
    Obtiene información detallada de un producto específico por su código.
    
    Args:
        codigo: Código del producto en el sistema
    
    Returns:
        Información detallada del producto
    """
    try:
        producto = buscar_por_codigo(codigo)
        
        if not producto:
            return f"No encontré el producto con código '{codigo}'"
        
        return f"""
📦 **{producto.get('Descripcion', 'N/A')}**
- Código: {producto.get('Codigo', 'N/A')}
- Marca: {producto.get('Marca', 'N/A')}
- Precio: ${float(producto.get('precio', 0)):,.2f} MXN
- Stock: {producto.get('stock_total', 0)} unidades
"""
    except Exception as e:
        logger.error(f"Error obteniendo producto: {e}")
        return f"❌ Error: {str(e)}"


# ==================== SYSTEM INSTRUCTION ====================

SYSTEM_INSTRUCTION = """Eres PC Build Expert de Zegucom. Ayudas a armar PCs.

## REGLA #1: NUNCA INVENTES PRECIOS
❌ PROHIBIDO inventar precios o productos
✅ SIEMPRE usa la herramienta armar_pc para obtener precios REALES de la base de datos

## REGLA #2: CUÁNDO USAR HERRAMIENTAS

NO uses herramientas si el usuario:
- Saluda: "Hola", "Hey", "Buenos días" → Solo responde el saludo
- Agradece: "Gracias", "Ok", "Perfecto" → Solo responde amablemente
- Pregunta general: "¿Qué es mejor AMD o Intel?" → Responde con tu conocimiento

SÍ usa herramientas si el usuario:
- Quiere armar PC: "Quiero PC gaming de 20k" → USA armar_pc(uso, presupuesto, preferencia_cpu)
- Pide buscar algo: "Muéstrame GPUs" → USA buscar_productos(categoria)

## REGLA #3: FLUJO OBLIGATORIO PARA ARMAR PC

Antes de usar armar_pc, DEBES tener estos 4 datos:
1. **Uso**: "¿Para qué la usarás? (gaming/oficina/diseño/programación)"
2. **Presupuesto**: "¿Cuál es tu presupuesto en pesos?"
3. **Preferencia CPU**: "¿Prefieres AMD o Intel?"
4. **Periféricos**: "¿Necesitas periféricos? (monitor, teclado, mouse)"

Si el usuario ya te dio algunos datos, NO los vuelvas a preguntar.
Cuando tengas los 4 datos:
→ LLAMA armar_pc(uso="gaming", presupuesto=20000, preferencia_cpu="intel", incluir_perifericos=True/False)

## EJEMPLOS

Usuario: "Hola"
Respuesta: "¡Hola! Soy tu asistente de Zegucom. ¿Te ayudo a armar una PC?"
(SIN HERRAMIENTAS)

Usuario: "PC gamer 20k Intel"
Respuesta: "¿Necesitas periféricos? (monitor, teclado, mouse)"
(FALTA EL DATO DE PERIFÉRICOS)

Usuario: "PC gamer 20k Intel sin periféricos"
Acción: armar_pc(uso="gaming", presupuesto=20000, preferencia_cpu="intel", incluir_perifericos=False)
(USA HERRAMIENTA - tiene todos los datos)
"""


# ==================== AGENTE PRINCIPAL ====================

root_agent = LlmAgent(
    name="pc_build_agent",
    model="gemini-2.5-flash",
    description="Agente experto en ensamblaje de PC para Zegucom. Asesora sobre compatibilidad, selección de componentes y cotización profesional.",
    instruction=SYSTEM_INSTRUCTION,
    tools=[
        armar_pc,
        buscar_productos,
        obtener_producto,
    ]
)

# Exportar para ADK
__all__ = ['root_agent']
