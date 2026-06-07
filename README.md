# Libre Patrón YouTube Pipeline

Pipeline genérico para convertir un podcast largo en clips individuales y subirlos a YouTube con títulos, descripciones y subtítulos automáticamente.

---

# Características

## Procesado de vídeo

- Lee capítulos desde un archivo chapters.txt
- Corta automáticamente un vídeo largo en clips individuales
- Nombra cada clip usando el título del capítulo
- Corte preciso mediante recodificación (ffmpeg)
- Padding configurable al final de cada clip
- Fade out opcional al final del clip
- Intro opcional
- Outro opcional
- Compatible con intros/outros con o sin audio

## Subtítulos

- Lee un .srt completo
- Genera un .srt independiente por clip
- Reajusta automáticamente los timestamps para que empiecen en 00:00

## Descripciones

Permite tres modos:

### none

No genera resumen.

### simple

Genera un resumen simple usando las primeras frases de los subtítulos.

### ai

Genera una descripción resumida mediante IA usando OpenAI.

## YouTube

- Genera metadata.csv
- Subida masiva automática mediante la API de YouTube
- Subida automática de subtítulos
- Programación automática de publicaciones
- Configuración de privacidad
- Configuración de categorías y etiquetas

---

# Instalación

## 1. Clonar repositorio

bash git clone https://github.com/TU_USUARIO/libre-patron-youtube-pipeline.git  cd libre-patron-youtube-pipeline 

## 2. Crear entorno virtual

bash python3 -m venv .venv  source .venv/bin/activate 

## 3. Instalar dependencias

bash pip install -r requirements.txt 

## 4. Instalar FFmpeg

Mac:

bash brew install ffmpeg 

Comprobar:

bash ffmpeg -version ffprobe -version 

---

# Estructura

text project/  ├── librepipe/ │   ├── pipeline.py │   └── upload_youtube.py │ ├── templates/ │   ├── header.txt │   └── footer.txt │ ├── examples/ │   └── chapters.txt │ ├── config.example.json ├── requirements.txt └── README.md 

---

# Configuración

Copia:

bash cp config.example.json config.json 

y modifica las rutas.

Ejemplo:

json {   "video_path": "/ruta/podcast.mp4",   "chapters_path": "/ruta/chapters.txt",   "srt_path": "/ruta/podcast.srt",   "output_dir": "/ruta/pipeline_out" } 

---

# Formato de chapters.txt

Ejemplo:

text 00:00 Intro 00:16 ¿Qué es el overland? 05:02 ¿Hace falta un 4x4? 07:07 4x4 vs turismo 

Cada capítulo termina automáticamente donde empieza el siguiente.

---

# Intro y Outro

json {   "intro_video": "/ruta/intro.mp4",   "outro_video": "/ruta/outro.mp4" } 

Características:

- Pueden tener audio o no
- Se normalizan automáticamente
- Se concatenan automáticamente al clip

Si no quieres usarlos:

json {   "intro_video": "",   "outro_video": "" } 

---

# Cortes precisos

json {   "clip_export": {     "precise_cut": true   } } 

### true

- Más lento
- Corte exacto
- Recomendado

### false

- Muy rápido
- Puede cortar ligeramente mal
- Usa -c copy

---

# Padding final

Añade tiempo extra al final del clip.

json {   "clip_export": {     "end_padding_seconds": 1.5   } } 

Muy útil para evitar que el final de una frase quede cortado.

---

# Fade Out

json {   "clip_export": {     "fade_out": {       "enabled": true,       "duration_seconds": 1.0     }   } } 

Aplica fundido de audio y vídeo al final.

---

# Títulos

Puedes añadir prefijos o sufijos automáticamente.

json {   "title": {     "prefix": "",     "suffix": " | Charlando con @campusoverland"   } } 

Resultado:

text ¿Qué es el overland? | Charlando con @campusoverland 

---

# Descripciones

## Modo none

json {   "description": {     "mode": "none"   } } 

No genera resumen.

---

## Modo simple

json {   "description": {     "mode": "simple"   } } 

Usa las primeras frases del SRT.

No requiere IA.

---

## Modo AI

json {   "description": {     "mode": "ai",     "ai_provider": "openai",     "ai_model": "gpt-4o-mini"   } } 

Genera una descripción resumida mediante IA.

Requiere:

bash pip install openai 

y:

bash export OPENAI_API_KEY="tu_api_key" 

Si falla la IA puede volver automáticamente al modo simple.

---

# Plantillas

## header.txt

Ejemplo:

text 🎙️ Extracto del podcast de Libre Patrón.  📺 Vídeo completo: {original_video_url}  🧭 Resumen: {summary} 

Variables disponibles:

text {title} {summary} {original_video_url} 

---

## footer.txt

Ejemplo:

text ━━━━━━━━━━━━━━  🌍 Proyecto Libre Patrón  Instagram: https://instagram.com/librepatron  YouTube: https://youtube.com/@librepatron  ━━━━━━━━━━━━━━ 

---

# Ejecutar pipeline

bash python librepipe/pipeline.py \   --config config.json 

Forzar regeneración:

bash python librepipe/pipeline.py \   --config config.json \   --force 

---

# Salida

text pipeline_out/  ├── clips/ │   ├── 01_clip.mp4 │   ├── 02_clip.mp4 │ ├── subtitles/ │   ├── 01_clip.srt │   ├── 02_clip.srt │ ├── descriptions/ │   ├── 01_clip.txt │   ├── 02_clip.txt │ └── metadata.csv 

---

# Configurar YouTube API

Crear credenciales OAuth Desktop App en Google Cloud Console.

Descargar:

text client_secret.json 

---

# Prueba sin subir

bash python librepipe/upload_youtube.py \   --metadata pipeline_out/metadata.csv \   --dry-run 

---

# Subida a YouTube

bash python librepipe/upload_youtube.py \   --metadata pipeline_out/metadata.csv \   --client-secret client_secret.json 

La primera vez se abrirá el navegador para autorizar tu cuenta.

Se creará:

text token.json 

---

# Programar publicaciones

json {   "schedule": {     "enabled": true,     "start_datetime": "2026-06-10T18:00:00+02:00",     "every_days": 2   } } 

Los vídeos se programarán automáticamente.

---

# Flujo recomendado

bash python librepipe/pipeline.py --config config.json --force  python librepipe/upload_youtube.py \   --metadata pipeline_out/metadata.csv \   --dry-run  python librepipe/upload_youtube.py \   --metadata pipeline_out/metadata.csv \   --client-secret client_secret.json 

---

# Licencia

MIT License.



# Roadmap

Las siguientes funcionalidades están previstas para futuras versiones:

## IA y contenido

### Generación de descripciones con IA local

Permitir generar descripciones usando modelos locales mediante Ollama.

Ventajas:

- Gratuito
- Sin costes por API
- Funciona offline
- Compatible con Llama, Gemma, Mistral, Qwen, etc.

---

### Generación automática de hashtags

Generar hashtags relevantes a partir de:

- título
- descripción
- transcripción

Ejemplo:

text #Overland #4x4 #RutaDeLaSeda #Aventura #Camper 

---

### Generación automática de títulos alternativos

Crear varias versiones del título:

- estilo documental
- estilo podcast
- estilo YouTube
- estilo viral

Para poder elegir antes de subir.

---

### Detección automática de clips destacados

Analizar la transcripción completa para identificar:

- momentos interesantes
- preguntas relevantes
- historias personales
- consejos prácticos

y generar clips automáticamente sin necesidad de crear un chapters.txt.

---

## Vídeo

### Generación automática de miniaturas

Crear miniaturas automáticamente utilizando:

- frame del vídeo
- logo del canal
- título del clip

---

### Plantillas de miniatura personalizadas

Soporte para:

- branding del canal
- logos
- colores personalizados
- plantillas reutilizables

---

### Detección automática de caras

Seleccionar automáticamente el frame más atractivo del clip para usar como miniatura.

---

### Exportación automática de Shorts

Crear versiones verticales:

text 16:9 → 9:16 

para:

- YouTube Shorts
- Instagram Reels
- TikTok

---

## Publicación

### Publicación automática en YouTube

Subir:

- vídeo
- descripción
- subtítulos
- miniatura

sin intervención manual.

---

### Publicación automática en Instagram

Generar:

- vídeo vertical
- descripción
- hashtags

y publicarlo automáticamente.

---

### Publicación automática en TikTok

Generar versiones optimizadas para TikTok.

---

### Publicación multiplataforma

Publicar desde un único comando en:

- YouTube
- Instagram
- TikTok
- Facebook
- LinkedIn

---

## Podcast

### Detección automática de capítulos

Generar chapters.txt directamente desde:

- transcripción
- subtítulos
- IA

sin necesidad de introducir timestamps manualmente.

---

### Resumen completo del episodio

Generar automáticamente:

- descripción del vídeo largo
- timestamps
- puntos clave
- preguntas tratadas

---

### Show Notes automáticas

Generar:

- resumen largo
- enlaces
- recursos mencionados
- invitados

---

## Analítica

### Dashboard de rendimiento

Analizar automáticamente:

- visualizaciones
- CTR
- tiempo de visualización
- retención

de todos los clips publicados.

---

### Aprendizaje automático de títulos

Identificar qué tipo de títulos funcionan mejor y sugerir nuevos títulos basados en el histórico del canal.

---

## Libre Patrón

### Modo Expedición

Pensado específicamente para creadores de contenido de viajes:

- creación automática de diarios de viaje
- resúmenes por país
- geolocalización de clips
- integración con mapas de ruta

---

### Generación de contenido patrocinado

Crear automáticamente:

- menciones de sponsors
- enlaces de afiliados
- códigos descuento
- llamadas a la acción

siguiendo plantillas configurables.

---

### Documental automático

Generar una primera versión de montaje documental usando:

- clips seleccionados
- capítulos
- narración generada por IA
- música de referencia

para acelerar la edición de vídeos largos.
