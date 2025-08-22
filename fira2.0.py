import streamlit as st
import groq
import mysql.connector
from datetime import datetime
import requests
import pandas as pd
from geopy.distance import geodesic
from geopy.geocoders import Nominatim

def obtener_coordenadas(zona):
    geolocator = Nominatim(user_agent="fira_app")
    try:
        location = geolocator.geocode(zona)
        if location:
            return location.latitude, location.longitude
        else:
            st.warning("No se pudieron obtener las coordenadas de la zona.")
            return None, None
    except Exception as e:
        st.error(f"Error al obtener coordenadas: {e}")
        return None, None

# ================= CONFIGURACIÓN =================
modo_demo = False  # Cambiá a False si vas a usar la base de datos real

# Coordenadas por defecto: Parque de la Estación (CABA)
LAT_USUARIO = -34.6081
LON_USUARIO = -58.4133

MODELOS = ['llama3-8b-8192', 'llama3-70b-8192']

# ================= CONEXIÓN BASE DE DATOS =================
def conectar_base_datos():
    try:
        conexion = mysql.connector.connect(
            host="viajando.fatimarem.edu.ar",
            user="firenova",
            password="decilodecilo",
            database="firenova"
        )
        return conexion
    except mysql.connector.Error as err:
        st.error(f"Error de conexión: {err}")
        return None

def obtener_dato_reciente():
    if modo_demo:
        fecha = datetime.now()
        temp_gen = 35.0
        temp_peligrosa = 47.0
        hum_tierra = 52.2
        gases = 50.82
        hum_aire = 25.0
        viento = 32.0
        aviso = "Sin novedades"
        alerta_incendio = 0
        return (fecha, temp_gen, temp_peligrosa, hum_tierra, gases, hum_aire, viento, aviso, alerta_incendio)
    else:
        conexion = conectar_base_datos()
        if conexion:
            cursor = conexion.cursor()
            query = """
                SELECT fecha, temperatura_general, temperatura_peligrosa,
                       humedad_tierra, gases, humedad_aire, viento, aviso, alerta_incendio
                FROM datos
                ORDER BY fecha DESC
                LIMIT 1
            """
            cursor.execute(query)
            resultado = cursor.fetchone()
            cursor.close()
            conexion.close()
            return resultado
        return None

# ================= FUNCIONES CLIMÁTICAS =================
def interpretar_clima(temp, humedad):
    if humedad > 80 and temp < 22:
        return "Parece que está lloviendo o muy nublado 🌧️."
    elif temp > 30 and humedad < 50:
        return "Está soleado y caluroso ☀️."
    elif humedad > 60 and temp > 25:
        return "Está algo húmedo y cálido 🌤️."
    elif temp < 10:
        return "Hace bastante frío hoy 🥶."
    else:
        return "El clima está templado y estable 😊."

# ================= DESCARGA INCENDIOS FIRMS =================
def descargar_incendios_firms():
    fecha_hoy = datetime.now().strftime("%Y-%m-%d")
    url = f"https://firms.modaps.eosdis.nasa.gov/api/area/csv/5f9940c393ff733a79e29d39b910d1dc/VIIRS_SNPP_NRT/world/1/{fecha_hoy}"
    try:
        response = requests.get(url)
        if response.status_code == 200:
            archivo = "incendios.csv"
            with open(archivo, "wb") as f:
                f.write(response.content)
            return archivo
        else:
            st.error(f"No se pudieron descargar los incendios. Código: {response.status_code}")
            return None
    except Exception as e:
        st.error(f"Error al descargar los incendios: {e}")
        return None

# ================= FUNCIONES INCENDIOS =================
def incendios_cercanos(archivo_csv, lat_usuario=LAT_USUARIO, lon_usuario=LON_USUARIO, max_km=50):
    try:
        df = pd.read_csv(archivo_csv)
        if "latitude" not in df.columns or "longitude" not in df.columns:
            return "El CSV no tiene coordenadas válidas.", []

        incendios_proximos = []
        for _, fila in df.iterrows():
            lat_inc = fila["latitude"]
            lon_inc = fila["longitude"]
            distancia = geodesic((lat_usuario, lon_usuario), (lat_inc, lon_inc)).kilometers
            if distancia <= max_km:
                incendios_proximos.append((lat_inc, lon_inc, distancia, fila.get("brightness", "N/A")))

        if not incendios_proximos:
            return f"✅ No se detectaron incendios en un radio de {max_km} km de tu ubicación.", []
        else:
            texto = f"⚠️ Se detectaron {len(incendios_proximos)} incendios cercanos:\n"
            for lat, lon, dist, brillo in incendios_proximos:
                texto += f"- A {dist:.1f} km: lat {lat}, lon {lon}, brillo {brillo}\n"
            return texto, incendios_proximos

    except Exception as e:
        return f"Error al procesar el CSV: {e}", []

def mostrar_mapa_incendios(incendios):
    if incendios:
        df_map = pd.DataFrame([{"lat": lat, "lon": lon} for lat, lon, dist, brillo in incendios])
        st.map(df_map)
    else:
        st.write("✅ No hay incendios cercanos para mostrar en el mapa.")

# ================= FUNCIONES UI =================
def configurar_pagina():
    st.title('BIENVENIDOS A FIRA ◝(ᵔᗜᵔ)◜')
    if modo_demo:
        st.warning("Modo DEMO activado.")

def mostrar_sidebar():
    st.sidebar.header("Configuración de la IA")

    # Selector de modelo
    modelo = st.sidebar.selectbox(
        "¿Cuál elegís?",
        ['llama3-8b-8192', 'llama3-70b-8192']
    )

    # Campo de texto para ingresar la zona
    zona_usuario = st.sidebar.text_input(
        "Ingresá tu zona (ej: Parque de la Estación, Villa Soldati, CABA)"
    )

    return modelo, zona_usuario

def crear_cliente_groq():
    groq_api_key = st.secrets["GROQ_API_KEY"]
    return groq.Groq(api_key=groq_api_key)

def detectar_intencion_base_datos(mensaje):
    mensaje = mensaje.lower()
    if any(palabra in mensaje for palabra in ["temperatura", "calor", "clima", "frío", "cómo está el día"]):
        return "temperatura"
    elif any(palabra in mensaje for palabra in ["humedad", "seco", "aire", "mojado"]):
        return "humedad"
    elif any(palabra in mensaje for palabra in ["gases", "contaminación", "toxinas", "humo"]):
        return "gases"
    elif any(palabra in mensaje for palabra in ["incendio", "fuego", "alerta", "riesgo", "se detecta", "cercano", "cercanos"]):
        return "incendio"
    else:
        return None

def inicializar_estado():
    if "mensajes" not in st.session_state:
        st.session_state.mensajes = []

def mostra_historial_chat():
    for mensaje in st.session_state.mensajes:
        mostrar_mesajes(mensaje["role"], mensaje["content"])

def obtener_mensaje_usuario():
    return st.chat_input("Envía un mensaje")

def agregar_mensaje_al_historial(role, content):
    st.session_state.mensajes.append({"role": role, "content": content})

def mostrar_mesajes(quien, mensaje):
    espacio = '<div style="margin-top: 15px;"></div>'
    if quien == "assistant":
        col1, col2 = st.columns([1, 9])
        with col1:
            st.image("icon/iconn.png", width=40)
        with col2:
            st.markdown(
                f'''
                <div style="background-color:#FFD29D; padding:12px; border-radius:10px; color:#3A1C4A; font-weight:bold; white-space:pre-line;">
                    Fira: {mensaje}
                </div>
                ''', unsafe_allow_html=True
            )
        st.markdown(espacio, unsafe_allow_html=True)

    else:
        col1, col2 = st.columns([1, 9])
        with col1:
            st.markdown('<div style="font-size:32px;">👤</div>', unsafe_allow_html=True)
        with col2:
            st.markdown(
                f'''
                <div style="background-color:#E0E0E0; padding:12px; border-radius:10px; color:#000; white-space:pre-line;">
                    Tú: {mensaje}
                </div>
                ''', unsafe_allow_html=True
            )
        st.markdown(espacio, unsafe_allow_html=True)


def obtener_respuesta_modelo(cliente, modelo, mensajes):
    respuesta = cliente.chat.completions.create(
        model=modelo,
        messages=mensajes,
        stream=False
    )
    return respuesta.choices[0].message.content

# ================= APP =================
def ejecutar_app():
    configurar_pagina()
    st.title('Soy Fira, ¿en qué puedo ayudarte?')
 # Sidebar: modelo y zona
    modelo, zona_usuario = mostrar_sidebar()

    # Obtener coordenadas de la zona ingresada
    lat_usuario, lon_usuario = None, None
    if zona_usuario:
        lat_usuario, lon_usuario = obtener_coordenadas(zona_usuario)
    inicializar_estado()
    mostra_historial_chat()

    mensaje_usuario = obtener_mensaje_usuario()
    if mensaje_usuario and mensaje_usuario.strip() != "":
        agregar_mensaje_al_historial("user", mensaje_usuario)
        mostrar_mesajes("user", mensaje_usuario)

        intencion = detectar_intencion_base_datos(mensaje_usuario)
        if intencion:
            datos = obtener_dato_reciente()
            if datos:
                fecha, temp_gen, temp_peligrosa, hum_tierra, gases, hum_aire, viento, aviso, alerta_incendio = datos
                fecha = fecha.strftime('%d/%m/%Y %H:%M')

                if intencion == "temperatura":
                    clima = interpretar_clima(temp_gen, hum_aire)
                    respuesta = (
                        f"📅 Fecha: {fecha}\n\n"
                        f"🌡️ Temperatura general: {temp_gen} °C\n"
                        f"💧 Humedad del aire: {hum_aire}%\n"
                        f"🌬️ Viento: {viento} km/h\n\n"
                        f"{clima}"
                    )

                elif intencion == "humedad":
                    respuesta = (
                        f"📅 Fecha: {fecha}\n\n"
                        f"💧 Humedad del aire: {hum_aire}%\n"
                        f"🌱 Humedad del suelo: {hum_tierra}%"
                    )

                elif intencion == "gases":
                    respuesta = (
                        f"📅 Fecha: {fecha}\n\n"
                        f"🫁 Nivel actual de gases: {gases}"
                    )

                elif intencion == "incendio":
                    archivo_incendios = descargar_incendios_firms()
                    if archivo_incendios:
                        texto_alerta, incendios_proximos = incendios_cercanos(archivo_incendios)
                        st.write(texto_alerta)
                        mostrar_mapa_incendios(incendios_proximos)
                        respuesta = texto_alerta
                    else:
                        respuesta = "⚠️ No se pudieron obtener los incendios recientes."
            else:
                respuesta = "No se pudieron obtener los datos climáticos más recientes."
        else:
            cliente = crear_cliente_groq()
            respuesta = obtener_respuesta_modelo(cliente, modelo, st.session_state.mensajes)

        agregar_mensaje_al_historial("assistant", respuesta)
        mostrar_mesajes("assistant", respuesta)

# ================= MAIN =================
if __name__ == "__main__":
    ejecutar_app()
