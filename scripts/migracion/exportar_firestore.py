#!/usr/bin/env python3
# ruff: noqa: T201 - a command-line script: it reports with print
"""Exporta la app original de Acciones Correctivas ISO (Firestore) para migrarla a Odoo.

Tiene dos órdenes separadas:

- ``esquema``: escribe un resumen **sin datos de personas** (colecciones, campos, tipos y los valores de
  los campos de catálogo, como origen, tipo, proceso y estado). Ese resumen se puede compartir.
- ``datos``: baja cada colección a un JSON. Esos archivos tienen nombres, mails y textos de los
  hallazgos: quedan en la máquina donde se corre y no se comparten ni se suben a un repositorio.

``esquema`` también puede leer una carpeta ya exportada (``--desde``), sin conectarse.
"""
import argparse
import base64
import datetime as dt
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

# Colecciones de primer nivel que se migran, y las subcolecciones (se leen como grupo, de una sola vez).
COLLECTIONS = ("users", "findings", "special_releases", "change_requests", "iso_calendars", "config")
SUBCOLLECTIONS = ("analysis", "correctiveActions", "tasks")
# Avisos, historial y pruebas de conexión: no se migran y no se bajan salvo con --todas.

# Campos que nunca se guardan, ni siquiera en `datos`: son credenciales de Google de cada usuario.
SECRET_FIELDS = {"googleSheetsToken", "googleSheetsTokenTime"}

# Campos de catálogo: lo único cuyos valores aparecen en el resumen.
CATALOG_FIELDS = {
    "company", "origin", "type", "process", "status", "findingCategory", "role", "frequency", "instanceLabel",
    "originalTaskName", "mission", "applies", "requiresAction", "finalApprovalStatus", "year",
    "isVerified", "isSpecialRelease", "isChangeRequest", "isConfirmed", "isPlaceholder", "excluded", "confirmed",
    "communicationSent",
}
# Fechas de las que se informa la cantidad por año.
YEAR_FIELDS = {
    "findingDate", "date", "deadline", "analysisDeadline", "executionDate", "verificationDate", "completedAt",
    "actionDate", "finalApprovalDate", "createdAt", "updatedAt",
}
# Campos de los que se informa el formato (dígitos como 9, letras como A), nunca el valor.
SHAPE_FIELDS = YEAR_FIELDS | {"findingNumber", "releaseNumber", "changeNumber"}

MAX_VALUES = 80        # más valores distintos que esto: no es un catálogo, se informa sólo la cantidad
MAX_VALUE_LENGTH = 80  # un valor más largo es texto libre: no se muestra
MAX_FIELDS = 150       # más campos distintos que esto: son claves dinámicas, no se listan
MAX_SHAPES = 8
# Un nombre de campo con @ o sólo de números es un mail o un identificador usado como clave: no se muestra.
_DYNAMIC_KEY = re.compile(r"@|^\d+$")
# Mapas con una clave por área y la misma forma adentro: se resumen juntos (`reviews.<área>.status`).
AREA_MAPS = {"reviews": "<área>"}


def _type_name(value):
    if value is None:
        return "vacío"
    if isinstance(value, bool):
        return "booleano"
    if isinstance(value, (int, float)):
        return "número"
    if isinstance(value, str):
        return "texto" if value.strip() else "texto vacío"
    if isinstance(value, list):
        return "lista"
    if isinstance(value, dict):
        return "mapa"
    return type(value).__name__


def _shape(value):
    """Formato de un valor: 'H-0012' → 'A-9999'."""
    text = re.sub(r"[^\W\d_]", "A", str(value), flags=re.UNICODE)
    return re.sub(r"\d", "9", text)


def _year(value):
    text = str(value)
    match = re.match(r"^(\d{4})-\d{2}-\d{2}", text) or re.match(r"^\d{1,2}/\d{1,2}/(\d{4})", text)
    return match.group(1) if match else None


def _walk(doc, prefix=""):
    """Recorre un documento y devuelve (ruta, nombre del campo, valor) de cada campo, también los anidados.

    Los mapas se abren con un punto (``approvals.calidad.status``) y las listas de mapas con ``[]``
    (``linkedActions[].deadline``). Las áreas de ``reviews`` se resumen juntas (``reviews.<área>.status``).
    """
    for name, value in doc.items():
        if name in ("_id", "_path"):
            continue
        shown = "<clave dinámica>" if _DYNAMIC_KEY.search(name) else name
        path = f"{prefix}{shown}"
        yield path, name, value
        if isinstance(value, dict) and name in AREA_MAPS:
            for area in value.values():
                if isinstance(area, dict):
                    yield f"{path}.{AREA_MAPS[name]}", name, area
                    yield from _walk(area, f"{path}.{AREA_MAPS[name]}.")
        elif isinstance(value, dict):
            yield from _walk(value, f"{path}.")
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, dict):
                    yield from _walk(item, f"{path}[].")


def summarize_collection(docs):
    """Resumen de una colección sin valores personales."""
    fields = defaultdict(lambda: {"presentes": 0, "tipos": Counter(), "valores": Counter(),
                                  "formatos": Counter(), "años": Counter()})
    for doc in docs:
        for path, name, value in _walk(doc):
            info = fields[path]
            info["presentes"] += 1
            kind = _type_name(value)
            info["tipos"][kind] += 1
            if kind in ("vacío", "texto vacío", "lista", "mapa"):
                continue
            if name in CATALOG_FIELDS:
                info["valores"][str(value).strip()] += 1
            if name in SHAPE_FIELDS:
                info["formatos"][_shape(value)] += 1
            if name in YEAR_FIELDS:
                info["años"][_year(value) or "sin año"] += 1

    summary = {"documentos": len(docs)}
    if len(fields) > MAX_FIELDS:
        summary["campos"] = f"{len(fields)} nombres de campo distintos: son claves dinámicas, no se listan"
        return summary
    summary["campos"] = {}
    for path in sorted(fields):
        info = fields[path]
        entry = {"presentes": info["presentes"], "tipos": dict(info["tipos"])}
        values = info["valores"]
        if values:
            if len(values) > MAX_VALUES or any(len(value) > MAX_VALUE_LENGTH or "@" in value for value in values):
                entry["valores"] = f"{len(values)} valores distintos (no se listan)"
            else:
                entry["valores"] = dict(values.most_common())
        if info["formatos"]:
            common = info["formatos"].most_common(MAX_SHAPES)
            entry["formatos"] = dict(common)
            rest = len(info["formatos"]) - len(common)
            if rest > 0:
                entry["otros_formatos"] = rest
        if info["años"]:
            entry["años"] = dict(sorted(info["años"].items()))
        summary["campos"][path] = entry
    return summary


def _parent_id(doc):
    """Identificador del documento padre de uno de subcolección (``findings/<id>/analysis/<id>``)."""
    parts = str(doc.get("_path") or "").split("/")
    return parts[-3] if len(parts) >= 4 else None


def cross_checks(collections):
    """Controles entre colecciones, sólo en cantidades."""
    checks = {}
    users = {doc["_id"] for doc in collections.get("users", [])}
    findings = collections.get("findings")
    actions = collections.get("correctiveActions")

    def unknown_users(docs, *fields):
        return sum(1 for doc in docs for field in fields if doc.get(field) and doc[field] not in users)

    if findings is not None:
        ids = {doc["_id"] for doc in findings}
        corrective = [doc for doc in findings if doc.get("findingCategory") != "improvement"]
        checks["hallazgos_correctivos_sin_tipo_o_proceso"] = sum(
            1 for doc in corrective if not (str(doc.get("type") or "").strip() and str(doc.get("process") or "").strip()))
        numbers = Counter((doc.get("findingCategory") or "corrective", doc.get("findingNumber")) for doc in findings)
        checks["números_de_hallazgo_repetidos"] = sum(1 for count in numbers.values() if count > 1)
        checks["hallazgos_de_liberación_especial"] = sum(1 for doc in findings if doc.get("specialReleaseId"))
        if users:
            checks["hallazgos_con_dueño_o_analista_que_no_es_usuario"] = unknown_users(
                findings, "ownerId", "analysisResponsibleId")
        analysis = collections.get("analysis")
        if analysis is not None:
            analysed = {_parent_id(doc) for doc in analysis}
            checks["hallazgos_con_análisis"] = len(analysed & ids)
            checks["análisis_de_un_hallazgo_que_no_existe"] = len(analysed - ids)
        if actions is not None:
            checks["hallazgos_sin_acciones"] = len(ids - {_parent_id(doc) for doc in actions})
            checks["acciones_de_un_hallazgo_que_no_existe"] = sum(1 for doc in actions if _parent_id(doc) not in ids)
    if actions is not None and users:
        checks["acciones_con_responsable_que_no_es_usuario"] = unknown_users(actions, "responsibleId")
    tasks = collections.get("tasks")
    if tasks is not None:
        calendars = {doc["_id"] for doc in collections.get("iso_calendars", [])}
        checks["tareas_de_una_planificación_que_no_existe"] = sum(1 for doc in tasks if _parent_id(doc) not in calendars)
        if users:
            checks["tareas_con_responsable_que_no_es_usuario"] = unknown_users(tasks, "responsibleId")
    return checks


def build_summary(collections):
    return {
        "colecciones": {name: summarize_collection(docs) for name, docs in sorted(collections.items())},
        "controles": cross_checks(collections),
    }


def render_summary(summary):
    lines = []
    for name, info in summary["colecciones"].items():
        lines.append(f"== {name}: {info['documentos']} documentos")
        if isinstance(info["campos"], str):
            lines.append(f"   {info['campos']}")
            continue
        for field, entry in info["campos"].items():
            types = ", ".join(f"{kind} {count}" for kind, count in entry["tipos"].items())
            lines.append(f"   {field}: en {entry['presentes']} ({types})")
            for label in ("valores", "formatos", "años"):
                value = entry.get(label)
                if isinstance(value, dict):
                    lines.append(f"      {label}: " + "; ".join(f"{key} = {count}" for key, count in value.items()))
                elif value:
                    lines.append(f"      {label}: {value}")
            if entry.get("otros_formatos"):
                lines.append(f"      y {entry['otros_formatos']} formatos más")
        lines.append("")
    if summary["controles"]:
        lines.append("== Controles")
        lines.extend(f"   {name.replace('_', ' ')}: {count}" for name, count in summary["controles"].items())
    return "\n".join(lines) + "\n"


def _plain(value):
    """Convierte los tipos de Firestore a algo que entra en un JSON y saca las credenciales."""
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items() if key not in SECRET_FIELDS}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    if isinstance(value, (dt.datetime, dt.date)):
        return value.isoformat()
    if isinstance(value, bytes):
        return base64.b64encode(value).decode()
    if hasattr(value, "latitude") and hasattr(value, "longitude"):
        return {"latitude": value.latitude, "longitude": value.longitude}
    if hasattr(value, "path") and not isinstance(value, (str, int, float, bool)):
        return value.path
    return value


def read_firestore(project, database, everything=False, skip=(), on_collection=None):
    """Lee las colecciones de primer nivel y, como grupo, las subcolecciones.

    Cada documento leído cuenta para la cuota diaria de Firestore (50.000 en el plan gratuito, compartida
    con la app). Si la cuota se agota, lo ya bajado queda guardado por `on_collection`.

    @param everything También avisos, historial y pruebas (por defecto, sólo lo que se migra).
    @param skip Colecciones que no se vuelven a leer.
    @param on_collection Se llama con (nombre, documentos) al terminar cada colección.
    """
    try:
        from google.cloud import firestore  # noqa: PLC0415
    except ImportError:
        sys.exit("Falta la librería: correr con  uv run --no-project --with google-cloud-firestore python …")
    client = firestore.Client(project=project, database=database)
    sources = [(ref.id, ref) for ref in client.collections() if everything or ref.id in COLLECTIONS]
    if not sources:
        sys.exit("La base no tiene las colecciones de la app: revisar --proyecto y --base (no es la '(default)').")
    sources += [(name, client.collection_group(name)) for name in SUBCOLLECTIONS]
    collections = {}
    for name, source in sources:
        if name in skip:
            continue
        try:
            docs = [
                {"_id": doc.id, "_path": doc.reference.path, **_plain(doc.to_dict() or {})} for doc in source.stream()
            ]
        except Exception as error:  # noqa: BLE001 - se corta con un mensaje claro en vez de la traza
            if "Quota exceeded" not in str(error) and "ResourceExhausted" not in type(error).__name__:
                raise
            sys.exit(
                f"Se agotó la cuota diaria de lecturas de Firestore en '{name}'. La app tampoco puede leer hasta "
                "que se renueve (medianoche de la hora del Pacífico). Volver a correr después: lo que ya se bajó "
                "no se vuelve a leer.")
        collections[name] = docs
        if on_collection:
            on_collection(name, docs)
        print(f"  {name}: {len(docs)}", file=sys.stderr)
    return collections


def read_folder(folder):
    files = sorted(Path(folder).expanduser().glob("*.json"))
    if not files:
        sys.exit(f"No hay archivos .json en {folder}")
    return {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in files}


def _private_folder(path):
    """Carpeta sólo para el usuario y fuera de cualquier repositorio."""
    folder = Path(path).expanduser().resolve()
    for parent in (folder, *folder.parents):
        if (parent / ".git").exists():
            sys.exit(f"{folder} está dentro de un repositorio ({parent}). Elegir una carpeta fuera de git.")
    folder.mkdir(parents=True, exist_ok=True)
    folder.chmod(0o700)
    return folder


def _write_private(path, text):
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(text)


def command_schema(args):
    if args.desde:
        collections = read_folder(args.desde)
    elif args.proyecto and args.base:
        collections = read_firestore(args.proyecto, args.base)
    else:
        sys.exit("Indicar --desde <carpeta>, o --proyecto y --base para leer de Firestore.")
    summary = build_summary(collections)
    text = render_summary(summary)
    if args.salida:
        target = Path(args.salida).expanduser()
        target.write_text(text, encoding="utf-8")
        target.with_suffix(".json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Resumen en {target}", file=sys.stderr)
    else:
        print(text)


def command_data(args):
    folder = _private_folder(args.salida)
    done = set() if args.rehacer else {path.stem for path in folder.glob("*.json")}
    if done:
        print(f"Ya estaban y no se vuelven a leer: {', '.join(sorted(done))}", file=sys.stderr)

    def save(name, docs):
        _write_private(folder / f"{name}.json", json.dumps(docs, ensure_ascii=False, indent=1))

    collections = read_firestore(args.proyecto, args.base, everything=args.todas, skip=done, on_collection=save)
    print(f"{len(collections)} colecciones nuevas en {folder}. Tienen datos personales: no compartir ni subir.",
          file=sys.stderr)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="orden", required=True)

    def connection(sub, required):
        sub.add_argument("--proyecto", required=required, help="ID del proyecto de Firebase")
        sub.add_argument("--base", required=required, help="ID de la base de Firestore (la de la app, no '(default)')")

    schema = commands.add_parser("esquema", help="resumen sin datos de personas, para compartir")
    connection(schema, required=False)
    schema.add_argument("--desde", help="carpeta ya exportada con 'datos'; no se conecta a Firestore")
    schema.add_argument("--salida", help="archivo .txt del resumen (por defecto, se muestra en pantalla)")
    schema.set_defaults(run=command_schema)

    data = commands.add_parser("datos", help="baja las colecciones completas a JSON (datos personales)")
    connection(data, required=True)
    data.add_argument("--salida", required=True, help="carpeta de destino, fuera de cualquier repositorio")
    data.add_argument("--todas", action="store_true", help="también avisos, historial y pruebas, que no se migran")
    data.add_argument("--rehacer", action="store_true", help="volver a leer las colecciones que ya están en la carpeta")
    data.set_defaults(run=command_data)

    args = parser.parse_args(argv)
    args.run(args)


if __name__ == "__main__":
    main()
