# Asistente RAG de Adaix Canals con MongoDB

José Luis Juan Esteve  
Sistemas de Big Data (SBD)

## 1. Descripción del proyecto

Para esta actividad he creado un asistente que puede responder preguntas sobre **Adaix Canals**, una inmobiliaria de Canals (Valencia). He elegido este tema porque en la empresa familiar desde principios del año pasado y podía preparar documentación propia en lugar de utilizar los ejemplos de DataNova.

La idea es que el asistente consulte primero la información que he guardado en MongoDB. Si encuentra documentos relacionados con la pregunta, los utiliza para responder con Qwen y muestra las fuentes. Si no encuentra información suficientemente relevante, responde utilizando el conocimiento general del modelo.

He preparado tres documentos Markdown con información sobre la agencia, las compraventas y los alquileres. No se han incluido datos personales de clientes, el catalogo de las propiedades o información sensible del funcionamiento de la empresa.

## 2. Estructura del proyecto

```text
juan_esteve_joseluis_mongodb/
├── README.md
├── docker-compose.yml
├── .env.example
├── requirements.txt
├── documentos/
│   ├── 01_agencia.md
│   ├── 02_compraventas.md
│   └── 03_alquileres.md
├── scripts/
│   ├── ingesta.py
│   ├── consulta_vectorial.py
│   └── asistente.py
└── evidencias/
    ├── informe.pdf
    ├── consultas.json
    └── capturas/
        ├── 00_estructura_proyecto.png
        ├── 01_ingesta.png
        ├── 02_indice_vectorial.png
        └── 03_consulta_vectorial.png
```

Así queda la estructura de carpetas que he utilizado:

![Estructura de carpetas del proyecto](evidencias/capturas/00_estructura_proyecto.png)

- **`ingesta.py`**: lee los Markdown, los divide en fragmentos, crea los embeddings y los guarda en MongoDB.
- **`consulta_vectorial.py`**: comprueba que se pueden recuperar fragmentos mediante búsquedas semánticas, sin utilizar todavía Qwen.
- **`asistente.py`**: realiza las preguntas a Qwen con o sin contexto y guarda el historial de consultas.
- **`evidencias/informe.pdf`**: contiene ejemplos de preguntas y respuestas obtenidas durante las pruebas.
- **`evidencias/consultas.json`**: contiene un json con las consultas exportadas.

## 3. Arquitectura y funcionamiento

El funcionamiento es el siguiente:

```text
Documentos Markdown
       ↓
    ingesta.py
       ↓
Fragmentos + embeddings
       ↓
MongoDB (colección conocimiento)
       ↓
Pregunta del usuario → embedding de la pregunta
       ↓
MongoDB Vector Search
       ↓
¿La puntuación supera el umbral?
       ├── Sí → Qwen con información recuperada (RAG)
       └── No → Qwen sin contexto interno (MODELO)
       ↓
Respuesta + guardado en MongoDB (colección consultas)
```

Para los embeddings he utilizado **`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`**, que genera vectores de **384 dimensiones**. El modelo de lenguaje utilizado es **Qwen**, al que se accede mediante una API compatible con OpenAI.

## 4. Cómo ejecutar el proyecto

He trabajado en Linux, dentro de la carpeta:

```bash
cd /opt/mongodb-unidad/juan_esteve_joseluis_mongodb
```

Para poner en marcha MongoDB, si no está arrancado:

```bash
docker compose up -d
```

Activar el entorno virtual utilizado durante la práctica:

```bash
source /opt/mongodb-unidad/.venv/bin/activate
```

Las dependencias se indican en `requirements.txt` y se pueden instalar con:

```bash
pip install -r requirements.txt
```

En mi proyecto he utilizado **`.env.example`** para configurar la conexión con MongoDB, el modelo de embeddings, el acceso al LLM y el umbral. Los scripts deben cargar este mismo archivo de configuración. Antes de compartir el proyecto fuera del entorno del aula, hay que quitar las contraseñas o claves reales.

Después se ejecuta la ingesta:

```bash
python scripts/ingesta.py
```

Para probar la búsqueda semántica sin el LLM:

```bash
python scripts/consulta_vectorial.py
```

Y para iniciar el asistente:

```bash
python scripts/asistente.py
```

El programa permite introducir preguntas por terminal. Para terminar se escribe `salir`.

## 5. Ingesta e índice vectorial

He dividido los documentos en fragmentos con un máximo de **110 tokens** y un solapamiento de **15 tokens**. El resultado de la ingesta fue:

| Documento | Fragmentos |
|---|---:|
| `01_agencia.md` | 36 |
| `02_compraventas.md` | 44 |
| `03_alquileres.md` | 42 |
| **Total** | **122** |

![Resultado de la ingesta de los documentos](evidencias/capturas/01_ingesta.png)

Los fragmentos y sus embeddings se almacenan en la colección **`conocimiento`** de la base de datos **`adaix_canals_assistant`**.

Después he creado el índice Vector Search llamado **`indice_conocimiento`**, utilizando el campo `embedding`, 384 dimensiones y similitud de coseno. Comprobé que estaba en estado **`READY`** y que tenía **122 documentos**.

![Índice vectorial disponible y en estado READY](evidencias/capturas/02_indice_vectorial.png)

## 6. Prueba de consulta semántica

Antes de utilizar Qwen ejecuté `consulta_vectorial.py` con esta pregunta:

> ¿En qué localidades trabaja Adaix Canals?

Se recuperó la sección **«Zona en la que trabajamos»** de `01_agencia.md`, con una puntuación de **0,9245**, y apareció el texto correspondiente a las localidades de trabajo de la agencia.

![Resultado de la consulta vectorial](evidencias/capturas/03_consulta_vectorial.png)

## 7. Pruebas con el asistente RAG

Estas son algunas de las consultas que he realizado. En `evidencias/informe.pdf` he incluido ejemplos con las respuestas y fuentes.

| Pregunta | Modo | Score | Resultado |
|---|---|---:|---|
| ¿En qué localidades trabaja Adaix Canals? | RAG | 0,9245 | Recupera la información de las zonas donde trabaja la agencia. |
| ¿Qué es Adaix Canals? | RAG | 0,8885 | Responde con la descripción de la agencia y cita sus documentos. |
| ¿Qué servicios ofrece Adaix Canals a una persona que quiere vender su vivienda? | RAG | 0,8838 | Explica los pasos de comercialización y gestión de la venta. |
| ¿Qué es una dirección IP? | MODELO | 0,6355 | Responde con conocimiento general, sin fuentes internas. |
| ¿Cómo funciona una red neuronal artificial? | MODELO | 0,6422 | Utiliza el modelo porque la pregunta no está relacionada con los documentos. |

También probé una pregunta formulada de forma diferente al texto de la documentación: **«Tengo una casa que quiero poner en el mercado, ¿cómo podéis ayudarme?»**. Activó el modo RAG con una puntuación de **0,7253**, lo que sirve como ejemplo de recuperación semántica.

## 8. Umbral de relevancia

He utilizado un umbral de **`RAG_SCORE_MIN=0.70`**. Si la puntuación máxima es igual o superior a ese valor, el asistente intenta responder utilizando la información recuperada de MongoDB. Si es inferior, utiliza el modo MODELO.

Lo he comprobado con preguntas de diferentes temas. Por ejemplo, las preguntas sobre direcciones IP y redes neuronales obtuvieron puntuaciones inferiores a 0,70, mientras que las preguntas sobre Adaix Canals consiguieron puntuaciones superiores.

También he observado una limitación: una pregunta sobre las diferencias entre hipoteca fija y variable obtuvo **0,7668** y entró en RAG, aunque la información recuperada no respondía realmente a la pregunta. Si subiera el umbral a 0,80, evitaría ese caso, pero también dejaría fuera la pregunta semántica sobre poner una casa en el mercado, que obtuvo 0,7253. Por eso he mantenido **0,70** para esta versión, aunque la selección de secciones todavía se podría mejorar.

## 9. Guardado y análisis de las consultas

Todas las consultas se guardan en la colección **`consultas`** de MongoDB. Se almacena la pregunta, la respuesta, la fecha, el modo utilizado, la puntuación y las fuentes cuando se utiliza RAG.

En la exportación realizada durante las pruebas había **20 consultas**, de las cuales **16 fueron RAG** y **4 MODELO**.

Para comprobar el historial desde `mongosh`:

```javascript
use adaix_canals_assistant

db.consultas.find(
  {},
  { pregunta: 1, modo: 1, score_maximo: 1, _id: 0 }
).limit(5)
```

Y para agrupar las consultas por el modo utilizado se puede ejecutar esta agregación:

```javascript
db.consultas.aggregate([
  {
    $group: {
      _id: "$modo",
      total: { $sum: 1 }
    }
  },
  { $sort: { total: -1 } }
])
```

El resultado dependerá de cuántas preguntas haya guardadas en ese momento.

## 10. Conclusión

Con esta actividad he podido utilizar MongoDB no solo para almacenar documentos, sino también para buscar información mediante embeddings y crear un asistente RAG con Qwen. He comprobado que puede utilizar información propia de la agencia, citar las fuentes y contestar preguntas generales cuando no encuentra información relevante.

Lo que más me ha costado ha sido ajustar la recuperación de fragmentos, porque una puntuación alta no siempre significa que la sección encontrada contenga la respuesta exacta. Aun así, el funcionamiento principal del asistente y el guardado de las consultas han quedado probados.
