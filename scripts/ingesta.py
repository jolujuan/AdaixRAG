import os
import re
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient
from sentence_transformers import SentenceTransformer

BASE = Path("/opt/mongodb-unidad/juan_esteve_joseluis_mongodb")
DOCS = BASE / "documentos"

load_dotenv(
    dotenv_path=BASE / ".env.example",
    override=True
)

client = MongoClient(
    os.getenv("MONGODB_URI"),
    serverSelectionTimeoutMS=5000
)
client.admin.command("ping")

db = client[os.getenv("MONGODB_DB")]
coleccion = db.conocimiento

modelo = SentenceTransformer(
    os.getenv("EMBEDDING_MODEL")
)
tokenizer = modelo.tokenizer

FICHEROS = [
    "01_agencia.md",
    "02_compraventas.md",
    "03_alquileres.md",
]

MAX_TOKENS = 110
OVERLAP = 15


def contar_tokens(texto):
    return len(
        tokenizer.encode(
            texto,
            add_special_tokens=False
        )
    )


def extraer_secciones(markdown):
    jerarquia = {}
    secciones = []
    actual = []
    ruta = ["General"]
    titulo_documento = "Documento"

    def guardar():
        texto = "".join(actual).strip()
        if texto:
            secciones.append((list(ruta), texto))

    for linea in markdown.splitlines(keepends=True):
        m = re.match(
            r"^(#{1,3})\s+(.+?)\s*$",
            linea.rstrip()
        )

        if m:
            guardar()
            actual.clear()

            nivel = len(m.group(1))
            titulo = m.group(2).strip()

            if nivel == 1:
                titulo_documento = titulo

            jerarquia[nivel] = titulo

            for n in list(jerarquia):
                if n > nivel:
                    del jerarquia[n]

            ruta = [
                jerarquia[n]
                for n in sorted(jerarquia)
            ]
        else:
            actual.append(linea)

    guardar()
    return titulo_documento, secciones


def dividir(texto, max_tokens, overlap=15):
    piezas = re.findall(r"\S+\s*", texto)
    chunks = []
    actual = []

    for pieza in piezas:
        candidato = "".join(actual) + pieza

        if actual and contar_tokens(candidato) > max_tokens:
            chunks.append("".join(actual).strip())

            solape = []
            for elemento in reversed(actual):
                solape.insert(0, elemento)
                if contar_tokens("".join(solape)) >= overlap:
                    break

            actual = solape

            while (
                actual
                and contar_tokens("".join(actual) + pieza) > max_tokens
            ):
                actual.pop(0)

        actual.append(pieza)

    if actual:
        chunks.append("".join(actual).strip())

    return [c for c in chunks if c]


documentos = []

for nombre in FICHEROS:
    contenido = (DOCS / nombre).read_text(
        encoding="utf-8"
    )

    titulo_doc, secciones = extraer_secciones(
        contenido
    )

    numero_chunk = 0

    for ruta, texto in secciones:
        ruta_txt = " > ".join(ruta)

        prefijo = (
            f"Documento: {titulo_doc}\n"
            f"Sección: {ruta_txt}\n\n"
        )

        disponibles = max(
            40,
            MAX_TOKENS - contar_tokens(prefijo)
        )

        for fragmento in dividir(
            texto,
            disponibles,
            OVERLAP
        ):
            texto_embedding = prefijo + fragmento

            documentos.append(
                {
                    "origen": "documentacion_interna",
                    "fuente": nombre,
                    "titulo_documento": titulo_doc,
                    "ruta_seccion": ruta,
                    "seccion": ruta[-1],
                    "chunk": numero_chunk,
                    "texto": fragmento,
                    "texto_embedding": texto_embedding,
                    "tokens_embedding": contar_tokens(
                        texto_embedding
                    )
                }
            )

            numero_chunk += 1

    print(f"{nombre}: {numero_chunk} chunks")


vectores = modelo.encode(
    [d["texto_embedding"] for d in documentos],
    normalize_embeddings=True,
    batch_size=16,
    show_progress_bar=True
)

for doc, vector in zip(documentos, vectores):
    doc["embedding"] = vector.tolist()

coleccion.delete_many(
    {"origen": "documentacion_interna"}
)

resultado = coleccion.insert_many(
    documentos
)

print("Chunks insertados:", len(resultado.inserted_ids))
print("Dimensiones:", len(documentos[0]["embedding"]))
print(
    "Máximo tokens:",
    max(d["tokens_embedding"] for d in documentos)
)
