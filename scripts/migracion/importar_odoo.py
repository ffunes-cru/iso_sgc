# ruff: noqa: T201, EM101, EM102 - a script for `odoo shell`: it reports with print and skips with short messages
"""@file
Carga en Odoo lo exportado con `exportar_firestore.py datos`. Corre dentro de `odoo shell`:

    MIGRACION_DATOS=<carpeta> MIGRACION_EQUIVALENCIAS=<archivo.json> \
        odoo shell -d <base> --no-http --log-level=warn < importar_odoo.py

Sin `MIGRACION_APLICAR=1` es una simulación: hace todo, informa y deshace. Se puede correr las veces que haga
falta: lo que ya se cargó se reconoce por su identificador de la app y no se vuelve a tocar.

A diferencia del importador de planillas del módulo (que sólo crea hallazgos abiertos), éste carga cada cosa con
el estado que tenía: hallazgos cerrados, acciones verificadas, liberaciones firmadas, solicitudes aprobadas y
tareas finalizadas. No manda ningún correo.

El informe que se imprime sólo tiene cantidades, números de documento y valores de catálogo. Los mails de las
personas que faltan en Odoo van a un archivo aparte dentro de la carpeta de datos, que no se comparte.
"""
import datetime as dt
import json
import os
from collections import Counter, defaultdict
from pathlib import Path
from zoneinfo import ZoneInfo

MODULE = "__migracion_iso__"
# Nada de esto avisa a nadie: ni correos de asignación, ni seguidores, ni historial de cambios campo por campo.
QUIET = {
    "tracking_disable": True, "mail_create_nosubscribe": True, "mail_create_nolog": True, "mail_notrack": True,
    "mail_activity_quick_update": True, "mail_auto_subscribe_no_notify": True, "no_reset_password": True,
    "iso_import": True, "iso_transition": True,
}
TODO = "mail.mail_activity_data_todo"
MAX_DESCRIPTION = 2000

FINDING_STATES = {"pending_analysis", "pending_action", "pending_verification", "completed", "cancelled", "rejected"}
ACTION_STATES = {"pending", "finished", "cancelled", "rejected"}
RELEASE_STATES = {"draft", "pending_approval", "approved", "rejected"}
REQUEST_STATES = {"draft", "pending_review", "pending_approval", "approved", "rejected"}
SIGNATURE_STATES = {"pending", "approved", "rejected"}
RELEASE_AREAS = ("calidad", "ingenieria", "comercial", "operaciones")
# Clave del área en la app → código del área en Odoo
REVIEW_AREAS = {
    "ingenieriaProcesos": "ingenieria_procesos", "produccion": "produccion", "mantenimiento": "mantenimiento",
    "calidad": "calidad", "supplyChain": "supply_chain", "hse": "hse", "infraestructura": "infraestructura",
    "recursosHumanos": "recursos_humanos",
}
MISSIONS = {
    "Seguridad y Medio Ambiente": "safety", "Productividad": "productivity", "Calidad": "quality",
    "Costos": "costs", "Otros": "other",
}
TASK_STATES = {
    "No iniciado": "not_started", "No iniciada": "not_started", "En proceso": "in_progress",
    "Finalizado": "done", "Finalizada": "done",
}
FREQUENCIES = {"Anual": "annual", "Semestral": "semester", "Trimestral": "quarterly", "Mensual": "monthly"}
AUDIT_LISTS = {"opportunities": "opportunity", "minorNonConformities": "minor", "majorNonConformities": "major"}
YES_NO = {"SI": "yes", "NO": "no", "NA": "no"}  # «No aplica» pasó a ser «No» (el módulo sólo tiene Sí/No)
# Catálogos del hallazgo: clave de las equivalencias → modelo
CATALOGS = {"origenes": "iso.finding.origin", "tipos": "iso.finding.type", "procesos": "iso.finding.process"}


class Skip(Exception):
    """El documento no se carga; el mensaje va al informe."""


class Importer:
    """Importa hallazgos, liberaciones especiales, solicitudes de cambio y planificaciones de la app original."""

    def __init__(self, env, folder, config=None):
        self.env = env(context=dict(env.context, **QUIET))
        self.folder = Path(folder)
        self.config = config or {}
        self.tz = ZoneInfo(self.config.get("zona_horaria", "America/Argentina/Buenos_Aires"))
        self.counts = defaultdict(Counter)   # colección → creados / ya estaban / omitidos
        self.issues = defaultdict(list)      # aviso → referencias de documento
        self.blocking = defaultdict(Counter)  # decisión que falta → valor → cantidad
        self.missing_people = Counter()      # mail → cantidad de veces que hizo falta
        self.created_users = 0
        self.records = {}                    # (colección, id de documento) → registro
        self._loaded = {}
        self._users = {}
        self._companies = {}
        self._options = {}

    # ------------------------------------------------------------------
    # Lectura
    # ------------------------------------------------------------------
    def load(self, collection):
        """Documentos de una colección exportada, del más viejo al más nuevo."""
        if collection not in self._loaded:
            path = self.folder / f"{collection}.json"
            docs = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
            self._loaded[collection] = sorted(docs, key=lambda d: str(d.get("createdAt") or ""))
        return self._loaded[collection]

    @staticmethod
    def parent_id(doc):
        """Id del documento padre de uno de una subcolección (`findings/<id>/correctiveActions/<id>`)."""
        parts = str(doc.get("_path") or "").split("/")
        return parts[-3] if len(parts) >= 4 else None

    def moment(self, value):
        """Fecha y hora de la app, con su zona; None si no hay o no se entiende."""
        if isinstance(value, dict) and "seconds" in value:
            return dt.datetime.fromtimestamp(value["seconds"], dt.timezone.utc)
        if not value or not isinstance(value, str):
            return None
        text = value.strip().replace("Z", "+00:00")
        try:
            parsed = dt.datetime.fromisoformat(text)
        except ValueError:
            return None
        if len(text) <= 10:  # sólo fecha: es el día tal cual, en la zona de la planta
            return parsed.replace(tzinfo=self.tz)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=self.tz)

    def date(self, value):
        """Día, en la zona horaria de la planta (la app guardaba la medianoche local como hora UTC)."""
        parsed = self.moment(value)
        return parsed.astimezone(self.tz).date() if parsed else None

    def datetime(self, value):
        """Fecha y hora como las guarda Odoo: UTC sin zona."""
        parsed = self.moment(value)
        return parsed.astimezone(dt.timezone.utc).replace(tzinfo=None, microsecond=0) if parsed else None

    @staticmethod
    def text(value, default=""):
        return value.strip() if isinstance(value, str) and value.strip() else default

    # ------------------------------------------------------------------
    # Lo ya importado
    # ------------------------------------------------------------------
    def existing(self, collection, doc_id, model):
        """El registro que una corrida anterior creó para este documento, si sigue existiendo."""
        data = self.env["ir.model.data"].sudo().search(
            [("module", "=", MODULE), ("name", "=", f"{collection}_{doc_id}"), ("model", "=", model)], limit=1,
        )
        record = self.env[model].browse(data.res_id).exists() if data else self.env[model]
        if record:
            self.records[collection, doc_id] = record
            self.counts[collection]["ya estaban"] += 1
        return record

    def remember(self, collection, doc_id, record, created_at=None):
        """Anota de qué documento salió el registro y le deja la fecha de carga original."""
        self.env["ir.model.data"].sudo().create(
            {"module": MODULE, "name": f"{collection}_{doc_id}", "model": record._name, "res_id": record.id, "noupdate": True},
        )
        self.records[collection, doc_id] = record
        self.counts[collection]["creados"] += 1
        created = self.datetime(created_at)
        if created:
            record.flush_recordset()
            self.env.cr.execute(f'UPDATE "{record._table}" SET create_date = %s WHERE id = %s', (created, record.id))  # noqa: S608
            record.invalidate_recordset(["create_date"])

    def skip(self, collection, ref, reason):
        self.counts[collection]["omitidos"] += 1
        self.issues[reason].append(ref)

    def each(self, collection, model, ref, build):
        """Carga cada documento que todavía no está; un `Skip` o un error de validación lo deja afuera."""
        for doc in self.load(collection):
            if self.existing(collection, doc["_id"], model):
                continue
            label = ref(doc)
            try:
                with self.env.cr.savepoint():
                    record = build(doc)
                    self.remember(collection, doc["_id"], record, doc.get("createdAt"))
            except Skip as reason:
                self.skip(collection, label, str(reason))
            except Exception as error:  # noqa: BLE001 un documento malo no frena al resto; queda en el informe
                self.skip(collection, label, f"no se pudo cargar ({type(error).__name__})")

    # ------------------------------------------------------------------
    # Personas, empresas y catálogos
    # ------------------------------------------------------------------
    def app_users(self):
        """Usuarios de la app por id de documento (y por su campo `id`, que algunos traen)."""
        if "app" not in self._users:
            people = {}
            for doc in self.load("users"):
                people[doc["_id"]] = doc
                if doc.get("id"):
                    people.setdefault(doc["id"], doc)
            self._users["app"] = people
        return self._users["app"]

    def user(self, app_id=None, email=None, name=None):
        """Usuario de Odoo de una persona de la app, por mail. Vacío si no está (queda anotada como faltante)."""
        profile = self.app_users().get(app_id) or {}
        mail = self.text(profile.get("email") or email).lower()
        if not mail:
            return self.env["res.users"]
        if mail not in self._users:
            login = self.text(self.config.get("usuarios", {}).get(mail), mail)
            Users = self.env["res.users"].sudo().with_context(active_test=False)
            found = Users.search([("login", "=ilike", login)], limit=1) or Users.search([("email", "=ilike", login)], limit=1)
            if not found and self.config.get("usuarios_faltantes") == "crear":
                found = Users.create(
                    {
                        "name": self.text(profile.get("displayName") or name, mail.split("@")[0]),
                        "login": mail, "email": mail,
                        "group_ids": [(6, 0, self.env.ref("iso_sgc.group_iso_user").ids)],
                    },
                )
                self.created_users += 1
            self._users[mail] = found
        if not self._users[mail]:
            self.missing_people[mail] += 1
        return self._users[mail]

    def required_user(self, what, app_id=None, email=None, name=None):
        found = self.user(app_id, email, name)
        if not found:
            raise Skip(f"{what} no es usuario de Odoo")
        return found

    def company(self, name):
        """Empresa de Odoo para el nombre de la app (o la empresa por defecto si el documento no trae)."""
        name = self.text(name, self.text(self.config.get("empresa_por_defecto")))
        if not name:
            self.blocking["empresa_por_defecto"]["documentos sin empresa"] += 1
            raise Skip("no tiene empresa")
        if name not in self._companies:
            target = self.text(self.config.get("empresas", {}).get(name), name)
            self._companies[name] = self.env["res.company"].sudo().search([("name", "=ilike", target)], limit=1)
        if not self._companies[name]:
            self.blocking["empresas"][name] += 1
            raise Skip("empresa sin equivalencia")
        return self._companies[name]

    def option(self, catalog, value, company):
        """Opción del desplegable (origen, tipo o proceso) con ese nombre; las equivalencias mandan.

        Sin equivalencia sólo vale el mismo nombre: los parecidos no se unifican solos.
        """
        value = self.text(value)
        if not value:
            return self.env[CATALOGS[catalog]]
        key = catalog, value, company.id
        if key not in self._options:
            mapping = self.config.get(catalog, {})
            target = self.text(mapping.get(value), value)
            Model = self.env[CATALOGS[catalog]].sudo().with_context(active_test=False)
            found = Model.search(
                [("name", "=ilike", target), ("company_id", "in", [False, company.id])], order="company_id", limit=1,
            )
            if not found and value in mapping:  # nombre pedido a mano en las equivalencias: se crea
                found = Model.create({"name": target})
            self._options[key] = found
        if not self._options[key]:
            self.blocking[catalog][value] += 1
            raise Skip(f"{catalog}: valor sin equivalencia")
        return self._options[key]

    def todo(self, record, user, summary, deadline=None):
        """Pendiente en «Mi agenda» para lo que quedó abierto."""
        if user:
            record.sudo().activity_schedule(
                TODO, date_deadline=deadline or dt.date.today(), user_id=user.id, summary=summary,
            )

    # ------------------------------------------------------------------
    # Liberaciones especiales
    # ------------------------------------------------------------------
    def import_releases(self):
        self.each(
            "special_releases", "iso.special.release", lambda d: f"LE-{d.get('releaseNumber')}", self._release,
        )

    def _release(self, doc):
        state = doc.get("status")
        if state not in RELEASE_STATES:
            raise Skip("estado desconocido")
        posventa = (doc.get("notifications") or {}).get("posventa") or {}
        release = self.env["iso.special.release"].create(
            {
                "name": f"LE-{int(doc.get('releaseNumber') or 0):04d}",
                "company_id": self.company(doc.get("company")).id,
                "release_type": doc.get("type") if doc.get("type") in ("raw_material", "finished_product") else "finished_product",
                "date": self.date(doc.get("date")) or self.date(doc.get("createdAt")),
                "deviation_description": self.text(doc.get("deviationDescription"), "-"),
                "client_impact": self.text(doc.get("clientImpact"), "-"),
                "creator_id": self.required_user(
                    "quien creó la liberación", doc.get("creatorId"), doc.get("creatorEmail"), doc.get("creatorName"),
                ).id,
                "purchase_order_number": self.text(doc.get("purchaseOrderNumber")),
                "code": self.text(doc.get("code")),
                "material_description": self.text(doc.get("description")),
                "vendor": self.text(doc.get("vendor")),
                "of_number": self.text(doc.get("ofNumber")),
                "machine_model": self.text(doc.get("machineModel")),
                "client_dealer": self.text(doc.get("clientDealer")),
                "sales_note_number": self.text(doc.get("salesNoteNumber")),
                "posventa_user_id": self.user(posventa.get("userId"), posventa.get("userEmail"), posventa.get("userName")).id,
            },
        )
        pending = self.env["res.users"]
        for row in release.approval_ids:
            legacy = (doc.get("approvals") or {}).get(row.area) or {}
            signer = self.user(legacy.get("userId"), legacy.get("userEmail"), legacy.get("userName"))
            signature = legacy.get("status") if legacy.get("status") in SIGNATURE_STATES else "pending"
            excluded = bool(legacy.get("excluded")) and row.area != "comercial"
            if excluded:
                row.write({"excluded": True})  # excluir un área le borra la firma y el aprobador: va primero y solo
            else:
                row.write(
                    {
                        "user_id": signer.id, "state": signature, "comments": self.text(legacy.get("comments")),
                        "action_date": self.datetime(legacy.get("actionDate")),
                    },
                )
            if signature == "pending" and not excluded:
                pending |= signer
        confirmed = bool(posventa.get("confirmed"))
        release.write(
            {
                "state": state, "posventa_confirmed": confirmed,
                "posventa_confirmed_date": self.datetime(posventa.get("confirmedDate")) if confirmed else False,
            },
        )
        if state == "pending_approval":
            for signer in pending:
                self.todo(release, signer, f"Firma pendiente: {release.name}")
            if not confirmed:
                self.todo(release, release.posventa_user_id, f"Confirmar recepción: {release.name}")
        return release

    # ------------------------------------------------------------------
    # Solicitudes de cambio
    # ------------------------------------------------------------------
    def import_requests(self):
        self.each("change_requests", "iso.change.request", lambda d: f"SC-{d.get('changeNumber')}", self._request)

    def _request(self, doc):
        state = doc.get("status")
        if state not in REQUEST_STATES:
            raise Skip("estado desconocido")
        final_state = doc.get("finalApprovalStatus") if doc.get("finalApprovalStatus") in SIGNATURE_STATES else False
        request = self.env["iso.change.request"].create(
            {
                "name": f"SC-{int(doc.get('changeNumber') or 0):04d}",
                "title": self.text(doc.get("title"), "-"),
                "company_id": self.company(doc.get("company")).id,
                "mission": MISSIONS.get(doc.get("mission"), "other"),
                "description": self.text(doc.get("description"), "-"),
                "objective": self.text(doc.get("objective"), "-"),
                "current_situation": self.text(doc.get("currentSituation"), "-"),
                "proposed_situation": self.text(doc.get("proposedSituation"), "-"),
                "impact_analysis": self.text(doc.get("impactAnalysis"), "-"),
                "creator_id": self.required_user(
                    "quien creó la solicitud", doc.get("creatorId"), doc.get("creatorEmail"), doc.get("creatorName"),
                ).id,
            },
        )
        reviews = {v.area_id.code: v for v in request.review_ids}
        waiting = []
        for key, legacy in (doc.get("reviews") or {}).items():
            review = reviews.get(REVIEW_AREAS.get(key, key))
            if not review or not isinstance(legacy, dict):
                self.issues["solicitud con un área que Odoo no tiene (esa revisión no se cargó)"].append(request.name)
                continue
            applies = bool(legacy.get("applies"))
            reviewer = self.user(legacy.get("responsibleId"), legacy.get("responsibleEmail"), legacy.get("responsibleName"))
            decision = legacy.get("status") if legacy.get("status") in SIGNATURE_STATES else "pending"
            questions = [q for q in legacy.get("checklist") or [] if isinstance(q, dict) and self.text(q.get("question"))]
            review.write(
                {
                    "applies": applies, "user_id": reviewer.id, "date_deadline": self.date(legacy.get("deadline")),
                    "state": decision, "comments": self.text(legacy.get("comments")),
                    "action_date": self.datetime(legacy.get("actionDate")),
                },
            )
            if questions:  # las preguntas con las que se respondió, no las de la plantilla de hoy
                review.line_ids.unlink()
                for position, question in enumerate(questions, start=1):
                    line = self.env["iso.change.review.line"].create(
                        {
                            "review_id": review.id, "sequence": position * 10, "name": self.text(question.get("question")),
                            "applies": YES_NO.get(question.get("applies"), False),
                            "requires_action": YES_NO.get(question.get("requiresAction"), False)
                            if question.get("requiresAction") in ("SI", "NO") else False,
                        },
                    )
                    if question.get("findingId"):
                        self._line_findings.append((line, question["findingId"], request.name))
            if applies and decision == "pending":
                waiting.append((reviewer, review))
        approver = self.user(doc.get("finalApproverId"), doc.get("finalApproverEmail"), doc.get("finalApproverName"))
        sent = bool(doc.get("communicationSent"))
        request.write(
            {
                "state": state, "final_approver_id": approver.id,
                "final_deadline": self.date(doc.get("finalApprovalDeadline")), "final_state": final_state,
                "final_comments": self.text(doc.get("finalApprovalComments")),
                "final_date": self.datetime(doc.get("finalApprovalDate")),
                "communication_sent": sent,
                "communication_date": self.datetime(doc.get("communicationSentDate")) if sent else False,
                "communication_notes": self.text(doc.get("communicationNotes")),
            },
        )
        if state == "pending_review":
            for reviewer, review in waiting:
                self.todo(request, reviewer, f"Revisar {review.area_id.name}: {request.name}", review.date_deadline)
        elif state == "pending_approval" and final_state == "pending":
            self.todo(request, approver, f"Aprobación final: {request.name}", request.final_deadline)
        elif state == "pending_approval":
            self.todo(request, request.creator_id, f"Asignar el aprobador final: {request.name}")
        return request

    # ------------------------------------------------------------------
    # Hallazgos y acciones
    # ------------------------------------------------------------------
    def import_findings(self):
        self._analysis = {self.parent_id(doc): doc for doc in self.load("analysis")}
        # A qué liberación pertenece un hallazgo: casi siempre lo dice la liberación, no el hallazgo.
        self._release_of = {
            linked.get("findingId"): release["_id"]
            for release in self.load("special_releases") for linked in release.get("linkedActions") or []
            if isinstance(linked, dict)
        }
        self.each("findings", "iso.finding", self._finding_ref, self._finding)
        self.each("correctiveActions", "iso.finding.action", lambda d: f"acción de {self._action_ref(d)}", self._action)
        self._close_findings()

    @staticmethod
    def _finding_ref(doc):
        prefix = "M" if doc.get("findingCategory") == "improvement" else "H"
        return f"{prefix}-{int(doc.get('findingNumber') or 0):04d}"

    def _action_ref(self, doc):
        finding = self.records.get(("findings", self.parent_id(doc) or doc.get("findingId")))
        return finding.name if finding else "un hallazgo que no se cargó"

    def _finding(self, doc):
        if doc.get("status") not in FINDING_STATES:
            raise Skip("estado desconocido")
        improvement = doc.get("findingCategory") == "improvement"
        company = self.company(doc.get("company"))
        name = self._finding_ref(doc)
        if self.env["iso.finding"].sudo().search_count([("name", "=", name), ("company_id", "=", company.id)], limit=1):
            raise Skip("ya hay un hallazgo con ese número")
        description = self.text(doc.get("description"), "-")
        analysis = self._analysis.get(doc["_id"]) or {}
        release = self.records.get(("special_releases", doc.get("specialReleaseId") or self._release_of.get(doc["_id"])))
        request = self.records.get(("change_requests", doc.get("changeRequestId")))
        finding = self.env["iso.finding"].create(
            {
                "name": name,
                "company_id": company.id,
                "category": "improvement" if improvement else "corrective",
                "finding_date": self.date(doc.get("findingDate")) or self.date(doc.get("createdAt")),
                "origin_id": self.option("origenes", doc.get("origin"), company).id,
                "type_id": self.option("tipos", doc.get("type"), company).id,
                "process_id": self.option("procesos", doc.get("process"), company).id,
                "description": description[:MAX_DESCRIPTION],
                "owner_id": self.required_user("el dueño", doc.get("ownerId"), doc.get("ownerEmail")).id,
                "analysis_user_id": self.user(doc.get("analysisResponsibleId"), doc.get("analysisResponsibleEmail")).id,
                "analysis_deadline": self.date(doc.get("analysisDeadline")),
                "analysis_summary": self.text(analysis.get("summary")),
                "contingency_actions": self.text(analysis.get("contingencyActions")),
                "special_release_id": release.id if release else False,
                "change_request_id": request.id if request else False,
                # Las acciones sólo se agregan con el hallazgo «pendiente de acción»: el estado real va al final.
                "state": "pending_action",
            },
        )
        if len(description) > MAX_DESCRIPTION:
            finding.sudo().message_post(body=description, subtype_xmlid="mail.mt_note")
            self.issues["descripción de más de 2000 caracteres: quedó cortada, y completa en una nota"].append(name)
        if not improvement and not finding.analysis_user_id and doc.get("status") in ("pending_analysis", "pending_action"):
            self.issues["hallazgo abierto sin responsable del análisis en Odoo: asignarlo a mano"].append(name)
        self._final_state[finding.id] = doc
        return finding

    def _action(self, doc):
        finding = self.records.get(("findings", self.parent_id(doc) or doc.get("findingId")))
        if not finding:
            raise Skip("es de un hallazgo que no se cargó")
        if finding.id not in self._final_state:
            raise Skip("el hallazgo ya estaba cargado: sus acciones nuevas se agregan a mano")
        state = doc.get("status")
        if state not in ACTION_STATES:
            raise Skip("estado desconocido")
        responsible = self.required_user("el responsable de la acción", doc.get("responsibleId"), doc.get("responsibleEmail"))
        action = self.env["iso.finding.action"].create(
            {
                "finding_id": finding.id,
                "name": self.text(doc.get("description"), "-"),
                "user_id": responsible.id,
                "date_deadline": self.date(doc.get("deadline")) or finding.finding_date,
            },
        )
        verified = doc.get("isVerified")
        action.write(
            {
                "state": state,
                "implementation_comment": self.text(doc.get("implementationComment")),
                "execution_date": self.datetime(doc.get("executionDate")),
                "verification_state": "unverified" if verified is None else "ok" if verified else "nok",
                "verification_comment": self.text(doc.get("verificationComment")),
                "verification_date": self.datetime(doc.get("verificationDate")),
            },
        )
        if state != "pending":
            action.sudo().activity_unlink([TODO])
        return action

    def _close_findings(self):
        """Con las acciones ya cargadas, deja cada hallazgo nuevo en el estado que tenía en la app."""
        for finding in self.env["iso.finding"].browse(list(self._final_state)):
            doc = self._final_state[finding.id]
            state = doc["status"]
            finding.write(
                {
                    "state": state, "is_verified": bool(doc.get("isVerified")),
                    "verification_date": self.datetime(doc.get("verificationDate")),
                },
            )
            if state == "pending_analysis":
                finding._schedule_analysis_activity()
            elif state == "pending_verification":
                self.todo(finding, finding.owner_id, f"Verificar la eficacia de {finding.name}")
            if state != "pending_action":
                finding.action_ids.sudo().activity_unlink([TODO])
        for line, finding_id, ref in self._line_findings:
            finding = self.records.get(("findings", finding_id))
            if finding:
                line.write({"finding_id": finding.id})
            else:
                self.issues["pregunta de una solicitud cuya acción no se cargó"].append(ref)

    # ------------------------------------------------------------------
    # Planificaciones, tareas y auditorías
    # ------------------------------------------------------------------
    def import_calendars(self):
        self.each("iso_calendars", "iso.calendar", lambda d: f"planificación {d.get('year')}", self._calendar)
        self._processes = self.env["iso.audit.process"].sudo().search([])
        self.each("tasks", "iso.calendar.task", lambda d: f"tarea de {d.get('year')}", self._task)

    def _calendar(self, doc):
        year = int(doc.get("year") or 0)
        return self.env["iso.calendar"].create(
            {
                "name": self.text(doc.get("name"), f"Planificación {year}"), "year": year,
                "company_id": self.company(doc.get("company")).id, "description": self.text(doc.get("description")),
            },
        )

    def _task(self, doc):
        calendar = self.records.get(("iso_calendars", self.parent_id(doc) or doc.get("calendarId")))
        if not calendar:
            raise Skip("es de una planificación que no se cargó")
        state = TASK_STATES.get(doc.get("status"))
        if not state:
            raise Skip("estado desconocido")
        name = self.text(doc.get("name"), self.text(doc.get("originalTaskName"), "-"))
        deadline = self.date(doc.get("deadline"))
        if not deadline:
            raise Skip("no tiene fecha límite")
        # El proceso auditado sale del nombre («Auditoría Interna: Producción - T2»): el más largo que aparezca.
        process = max(
            (p for p in self._processes if p.name and p.name.lower() in name.lower()), key=lambda p: len(p.name),
            default=self._processes.browse(),
        )
        shared = self.env["res.users"]
        for mail in doc.get("sharedEmails") or []:
            shared |= self.user(email=mail)
        task = self.env["iso.calendar.task"].create(
            {
                "calendar_id": calendar.id, "name": name, "activity": self.text(doc.get("originalTaskName")),
                "frequency": FREQUENCIES.get(doc.get("frequency"), "annual"),
                "label": self.text(doc.get("instanceLabel")),
                "user_id": self.required_user(
                    "el responsable de la tarea", doc.get("responsibleId"), doc.get("responsibleEmail"),
                    doc.get("responsibleName"),
                ).id,
                "date_deadline": deadline, "state": state, "comments": self.text(doc.get("comments")),
                "date_completed": self.date(doc.get("completedAt")) if state == "done" else False,
                "audited_personnel": self.text(doc.get("auditedPersonnel")),
                "strengths": self.text(doc.get("strengths")),
                "shared_user_ids": [(6, 0, shared.ids)],
                **({"scope": self.text(doc.get("auditScope"))} if self.text(doc.get("auditScope")) else {}),
                **({"criteria": self.text(doc.get("auditCriteria"))} if self.text(doc.get("auditCriteria")) else {}),
            },
        )
        if task.is_audit and process:
            task.write({"audit_process_id": process.id})
        if self.text(doc.get("auditReportLink")):
            task.sudo().message_post(
                body=f"Informe de auditoría en la app anterior: {doc['auditReportLink'].strip()}", subtype_xmlid="mail.mt_note",
            )
        for key, kind in AUDIT_LISTS.items():
            for item in doc.get(key) or []:
                if not isinstance(item, dict) or not self.text(item.get("text")):
                    continue
                finding = self.records.get(("findings", item.get("linkedFindingId")))
                try:
                    process_option = self.option("procesos", item.get("process"), calendar.company_id)
                except Skip:
                    process_option = self.env["iso.finding.process"]
                self.env["iso.audit.line"].create(
                    {
                        "task_id": task.id, "kind": kind, "text": self.text(item.get("text")),
                        "process_id": process_option.id, "user_id": self.user(item.get("responsibleId")).id,
                        "date_deadline": self.date(item.get("deadline")),
                        "finding_id": finding.id if finding else False,
                    },
                )
                if item.get("linkedFindingId") and not finding:
                    self.issues["hallazgo de auditoría que no se cargó: el ítem quedó sin vincular"].append(task.name)
        if state == "done":
            task.sudo().activity_unlink([TODO])
        return task

    # ------------------------------------------------------------------
    # Numeración
    # ------------------------------------------------------------------
    def fix_sequences(self):
        """Los próximos números siguen después del más alto que quedó cargado."""
        for code, model, prefix in (
            ("iso.finding", "iso.finding", "H-"), ("iso.finding.improvement", "iso.finding", "M-"),
            ("iso.special.release", "iso.special.release", "LE-"), ("iso.change.request", "iso.change.request", "SC-"),
        ):
            names = self.env[model].sudo().with_context(active_test=False).search([("name", "=like", f"{prefix}%")]).mapped("name")
            numbers = [int(n[len(prefix):]) for n in names if n[len(prefix):].isdigit()]
            sequence = self.env["ir.sequence"].sudo().search([("code", "=", code)], limit=1)
            if numbers and sequence and sequence.number_next_actual <= max(numbers):
                sequence.number_next_actual = max(numbers) + 1

    # ------------------------------------------------------------------
    def run(self):
        self._final_state = {}   # id del hallazgo recién creado → su documento
        self._line_findings = []  # (pregunta, id del hallazgo en la app, solicitud)
        self.import_releases()
        self.import_requests()
        self.import_findings()
        self.import_calendars()
        self.fix_sequences()
        self.env.flush_all()
        return self

    @property
    def can_apply(self):
        """No se aplica mientras falte decidir una equivalencia: se cargaría a medias."""
        return not self.blocking

    # ------------------------------------------------------------------
    # Informe
    # ------------------------------------------------------------------
    def report(self):
        """Informe para mostrar: cantidades, números de documento y valores de catálogo; nunca personas."""
        lines = ["== Resultado"]
        for collection in ("special_releases", "change_requests", "findings", "correctiveActions", "iso_calendars", "tasks"):
            count = self.counts[collection]
            lines.append(
                f"   {collection}: {count['creados']} creados, {count['ya estaban']} ya estaban, {count['omitidos']} omitidos",
            )
        lines.append(f"   usuarios creados: {self.created_users}")
        lines.append(f"   personas de la app que no son usuarios de Odoo: {len(self.missing_people)}")
        if self.blocking:
            lines.append("")
            lines.append("== Falta decidir (no se puede aplicar hasta resolverlo en las equivalencias)")
            for key, values in self.blocking.items():
                for value, count in sorted(values.items()):
                    lines.append(f"   {key}: «{value}» ({count})")
        if self.issues:
            lines.append("")
            lines.append("== Avisos")
            for reason, refs in sorted(self.issues.items()):
                shown = ", ".join(sorted(set(refs))[:15])
                lines.append(f"   {reason}: {len(refs)}" + (f" ({shown}{'…' if len(set(refs)) > 15 else ''})" if shown else ""))
        return "\n".join(lines)

    def people_report(self):
        """Detalle con mails, para quien corre la migración: no se comparte."""
        lines = ["Personas de la app que no son usuarios de Odoo (mail, veces que hizo falta):"]
        lines += [f"  {mail}  {count}" for mail, count in sorted(self.missing_people.items())]
        return "\n".join(lines) + "\n"


def main(env):
    folder = os.environ.get("MIGRACION_DATOS")
    if not folder or not Path(folder).is_dir():
        print("Falta MIGRACION_DATOS=<carpeta con lo que bajó `exportar_firestore.py datos`>")
        return
    config_path = os.environ.get("MIGRACION_EQUIVALENCIAS")
    config = json.loads(Path(config_path).read_text(encoding="utf-8")) if config_path else {}
    apply = os.environ.get("MIGRACION_APLICAR") == "1"
    importer = Importer(env, folder, config).run()
    print(importer.report())
    if importer.missing_people:
        detail = Path(folder) / "personas-faltantes.txt"
        detail.write_text(importer.people_report(), encoding="utf-8")
        detail.chmod(0o600)
        print(f"\nEl detalle de las personas que faltan quedó en {detail} (tiene mails: no compartirlo).")
    if apply and importer.can_apply:
        env.cr.commit()
        print("\nAPLICADO.")
    else:
        env.cr.rollback()
        reason = "falta decidir equivalencias" if apply else "simulación; para aplicar: MIGRACION_APLICAR=1"
        print(f"\nNo se guardó nada ({reason}).")


if "env" in globals():
    main(env)  # noqa: F821 `env` lo pone `odoo shell`
