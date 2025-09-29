
# Dashboard PQR(S) — Streamlit (v2)

Este proyecto despliega un **dashboard interactivo** para gestionar PQR(S) con KPIs que un **ingeniero de calidad** necesita: volumen, estado, SLA, aging, Pareto de causas, desempeño por EPS/Área/Servicio y calidad de datos.

## 1) Datos

Tres formas de conexión (en este orden de prioridad):

- **Google Sheets publicado como CSV (sin credenciales)**  
  Publica la hoja (Archivo → Publicar en la web → Hoja → CSV) y pega en `Secrets`:
  ```
  GSHEETS_CSV_URL="https://docs.google.com/spreadsheets/d/ID/export?format=csv&gid=0"
  ```

- **Google Sheets API (cuenta de servicio)**  
  En `Secrets`:
  ```toml
  [gcp_service_account]
  type="service_account"
  private_key_id="..."
  private_key="-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----\n"
  client_email="svc@project.iam.gserviceaccount.com"
  token_uri="https://oauth2.googleapis.com/token"

  GSHEETS_SHEET_ID="ID_DE_TU_SHEET"
  GSHEETS_WORKSHEET="Hoja1"  # opcional
  ```
  Comparte la hoja con el `client_email` en **lector**.

- **Archivo local** (`PQRS.xlsx`/`PQRS.csv`) para pruebas locales.

## 2) Despliegue

- **Streamlit Community Cloud** (recomendado): sube este repo a GitHub y despliega.  
  En **Settings → Secrets**, agrega la opción de conexión que usarás.

- **Local**:
  ```bash
  pip install -r requirements.txt
  streamlit run streamlit_app.py
  ```

## 3) Columnas esperadas (mapeo flexible)

La app detecta alias comunes y normaliza a estos campos lógicos:
- `radicado`, `eps`, `tipo`, `canal`, `estado`, `area`, `servicio`,
  `clase_servicio`, `derecho_vulnerado`, `motivo_queja`, `reincidencia`,
  `fecha_queja`, `fecha_respuesta`, `fecha_vencimiento`, `dias_demora`.

## 4) Cálculos y definiciones

- **SLA**: configurable (por defecto 15 **días hábiles**).  
- **Fecha de vencimiento**: `fecha_queja` + SLA (hábiles).  
- **Días de demora**: cerradas → `fecha_respuesta - fecha_queja`; abiertas → `hoy - fecha_queja`.  
- **Estado unificado**: `Cerrada` (tiene respuesta), `Vencida` (pasa vencimiento), `Abierta` (resto).  
- **Cumplimiento SLA**: % de cerradas con `dias_demora <= SLA`.  
- **Aging** de backlog abierto: buckets `0-7`, `8-15`, `16-30`, `31+` días.  
- **Pareto**: Top de *motivos de queja* con curva acumulada.

> Puedes alternar **hábiles vs calendario** y cargar **festivos** (uno por línea) desde el panel lateral.

## 5) Pestañas y KPIs

- **Visión general**: Tipo, Canal, Estado, Tendencia mensual.  
- **Operación**: Quejas por EPS, Ambulatorio vs Hospitalario, Tiempo promedio por Área.  
- **Calidad**: Cumplimiento SLA por EPS y Área, Derechos vulnerados por clase.  
- **Causas (Pareto)**: Motivos de queja (Top 25 + curva acumulada).  
- **EPS/Servicio**: Burbuja (Volumen vs Cumplimiento SLA vs Tiempo promedio) y Top por Servicio.  
- **Alertas & Data Quality**: Vencidas, Aging, anomalías de datos y export CSV.

## 6) Soporte de festivos

En el panel lateral, pega festivos (uno por línea) en formato `YYYY-MM-DD` para un cálculo preciso de días **hábiles**.

## 7) Mantenimiento

- Caché de datos: 5 min. Botón **“Actualizar ahora”** para recargar al instante.
- Si agregas nuevas columnas, la app seguirá funcionando gracias al mapeo flexible.
