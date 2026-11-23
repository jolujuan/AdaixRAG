
import os
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient
from sentence_transformers import SentenceTransformer

BASE = Path("/opt/mongodb-unidad/juan_esteve_joseluis_mongodb")

load_dotenv(
    dotenv_path=BASE / ".env.example",
    override=True
)

mongo = MongoClient(
    os.getenv("MONGODB_URI"),
    serverSelectionTimeoutMS=5000
)
mongo.admin.command("ping")

db = mongo[os.getenv("MONGODB_DB")]
conocimiento = db.conocimiento

embeddings = SentenceTransformer(
    os.getenv("EMBEDDING_MODEL")
)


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
                "numCandidates": 100,
                "limit": 6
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

        secciones.append({
            "fuente": doc["fuente"],
            "ruta_seccion": doc["ruta_seccion"],
            "score": float(doc["score"]),
            "texto": "\n\n".join(
                c["texto"] for c in chunks
            )
        })

        if len(secciones) == 2:
            break

    return secciones, score_max


pregunta = "¿En qué localidades trabaja Adaix Canals?"

secciones, score = recuperar(pregunta)

print(f"\nPregunta: {pregunta}")
print(f"Score máximo: {score:.4f}")

for i, sec in enumerate(secciones, start=1):
    print(f"\n[Fuente {i}]")
    print(f"Documento: {sec['fuente']}")
    print(f"Sección: {' > '.join(sec['ruta_seccion'])}")
    print(f"Score: {sec['score']:.4f}")
    print(f"Texto:\n{sec['texto']}")

