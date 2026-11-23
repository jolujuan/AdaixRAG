import os
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI
from pymongo import MongoClient
from sentence_transformers import SentenceTransformer

BASE = Path("/opt/mongodb-unidad/juan_esteve_joseluis_mongodb")

load_dotenv(
    dotenv_path=BASE / ".env.example",
    override=True
)

SCORE_MINIMO = float(
    os.getenv("RAG_SCORE_MIN", "0.70")
)

mongo = MongoClient(
    os.getenv("MONGODB_URI"),
    serverSelectionTimeoutMS=5000
)
mongo.admin.command("ping")

db = mongo[os.getenv("MONGODB_DB")]
conocimiento = db.conocimiento
consultas = db.consultas

embeddings = SentenceTransformer(
    os.getenv("EMBEDDING_MODEL")
)

llm = OpenAI(
    base_url=os.getenv("LLM_BASE_URL"),
    api_key=os.getenv("LLM_API_KEY"),
    timeout=120.0
)


def qwen(mensajes, temperatura=0.1):
    respuesta = llm.chat.completions.create(
        model=os.getenv("LLM_MODEL"),
        messages=mensajes,
        temperature=temperatura,
        max_tokens=700,
        extra_body={
            "chat_template_kwargs": {
                "enable_thinking": False
            }
        }
    )

    return respuesta.choices[0].message.content


def recuperar(pregunta):
    vector = embeddings.encode(
        pregunta,
        normalize_embeddings=True
    ).tolist()

    pipeline = [
        {
            "$vectorSearch": {
                "index": "indice_conocimiento",
                "path": "embedding",
                "queryVector": vector,
                "numCandidates": 200,
                "limit": 30
            }
        },
        {
            "$project": {
                "_id": 0,
                "fuente": 1,
                "titulo_documento": 1,
                "ruta_seccion": 1,
                "score": {
                    "$meta": "vectorSearchScore"
                }
            }
        }
    ]

    candidatos = list(
        conocimiento.aggregate(pipeline)
    )

    if not candidatos:
        return [], 0.0

    score_max = float(candidatos[0]["score"])

    secciones = []
    vistas = set()

    for doc in candidatos:
        clave = (
            doc["fuente"],
            tuple(doc["ruta_seccion"])
        )

        if clave in vistas:
            continue

        vistas.add(clave)

        chunks = list(
            conocimiento.find(
                {
                    "origen": "documentacion_interna",
                    "fuente": doc["fuente"],
                    "ruta_seccion": doc["ruta_seccion"]
                },
                {
                    "_id": 0,
                    "texto": 1,
                    "chunk": 1
                }
            ).sort("chunk", 1)
        )

        secciones.append(
            {
                "fuente": doc["fuente"],
                "ruta_seccion": doc["ruta_seccion"],
                "score": float(doc["score"]),
                "texto": "\n\n".join(
                    c["texto"] for c in chunks
                )
            }
        )

        if len(secciones) == 8:
            break

    return secciones, score_max


def contexto(secciones):
    partes = []

    for i, sec in enumerate(secciones, start=1):
        partes.append(
            f"""[Fuente {i}]
Documento: {sec["fuente"]}
Sección: {' > '.join(sec["ruta_seccion"])}

{sec["texto"]}"""
        )

    return "\n\n".join(partes)


def responder(pregunta):
    secciones, score = recuperar(pregunta)

    if secciones and score >= SCORE_MINIMO:
        ctx = contexto(secciones)

        respuesta = qwen(
            [
                {
                    "role": "system",
                    "content": (
                        "Eres el asistente inmobiliario de Adaix Canals. "
                        "Responde solo con el contexto interno. "
                        "No inventes información y cita [Fuente 1], "
                        "[Fuente 2], etc."
                    )
                },
                {
                    "role": "user",
                    "content": (
                        f"CONTEXTO:\n\n{ctx}\n\n"
                        f"PREGUNTA:\n{pregunta}"
                    )
                }
            ]
        )

        modo = "rag"

        fuentes = [
            {
                "documento": s["fuente"],
                "seccion": " > ".join(
                    s["ruta_seccion"]
                ),
                "score": s["score"]
            }
            for s in secciones
        ]

    else:
        respuesta = qwen(
            [
                {
                    "role": "system",
                    "content": (
                        "Eres un asistente inmobiliario general. "
                        "La base interna no contiene información "
                        "suficientemente relevante. Responde con "
                        "tu conocimiento general, pero no inventes "
                        "datos privados de Adaix Canals."
                    )
                },
                {
                    "role": "user",
                    "content": pregunta
                }
            ],
            temperatura=0.2
        )

        modo = "modelo"
        fuentes = []

    registro = {
        "fecha": datetime.now(timezone.utc),
        "pregunta": pregunta,
        "respuesta": respuesta,
        "modo": modo,
        "score_maximo": score,
        "umbral_rag": SCORE_MINIMO,
        "fuentes": fuentes
    }

    rid = consultas.insert_one(registro).inserted_id

    return modo, score, respuesta, fuentes, rid


print("ASISTENTE INMOBILIARIO ADAIX CANALS")
print("Escribe 'salir' para finalizar.")

while True:
    pregunta = input("\nPregunta: ").strip()

    if pregunta.lower() in {"salir", "exit", "quit"}:
        break

    if not pregunta:
        continue

    modo, score, respuesta, fuentes, rid = responder(
        pregunta
    )

    print(f"\nModo: {modo.upper()}")
    print(f"Score: {score:.4f}\n")
    print(respuesta)

    if fuentes:
        print("\nFuentes:")
        for i, f in enumerate(fuentes, start=1):
            print(
                f"[{i}] {f['documento']} — "
                f"{f['seccion']} — "
                f"{f['score']:.4f}"
            )

    print(f"\nConsulta guardada: {rid}")
