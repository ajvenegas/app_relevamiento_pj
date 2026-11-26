import os
import re
import sys
import unicodedata
import difflib
from datetime import datetime, date
from collections import Counter, defaultdict

import openpyxl
import pandas as pd

from database import SessionLocal
import models

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SEG_DIR = os.path.join(BASE_DIR, "seguimientos")
OUTPUT_EXCEL = os.path.join(BASE_DIR, "seguimientos.xlsx")

# ==============================================================================
# 1. CONSTANTES ESTÁNDAR DE LA BASE DE DATOS
# ==============================================================================
RES_BUENA = "Contactado – buena recepción"
RES_MALA = "Contactado – mala recepción"
RES_NO_CARTA = "No respondió – dejamos carta"
RES_NO_NADA = "No respondió – no dejamos nada"
RES_MUDO = "No vive más ahí / se mudó"
RES_DIR_INC = "Dirección incorrecta / no ubicado"
RES_FALLECIO = "Fallecido/a"
RES_NO_AFIL = "No está afiliado (según la persona)"
RES_BAJA = "Se desafilió / pidió baja"

CARNET_TENIA = "Ya tenía carnet"
CARNET_NO_QUIERE = "No quiere carnet"
CARNET_SOLICITO = "Solicitó – pendiente de entrega"
CARNET_ENTREGADO = "Entregado"

ORGS_CONCRETAS = {
    "La Cámpora", "NEP", "PxC", "PJ", "MOV. EVITA", "UC", "El Hormiguero", "Aliados"
}


# ==============================================================================
# 2. UTILIDADES DE TEXTO, TELÉFONO, MAIL Y CELDAS
# ==============================================================================
def reparar_mojibake(texto: str) -> str:
    if not texto:
        return ""
    s = str(texto)
    s = s.replace("_x0081_", "\x81").replace("_x008d_", "\x8d")
    if "Ã" in s:
        try:
            s = s.encode("latin1").decode("utf-8")
        except Exception:
            reemplazos = {
                "Ã¡": "á", "Ã©": "é", "Ã­": "í", "Ã³": "ó", "Ãº": "ú",
                "Ã\x81": "Á", "Ã‰": "É", "Ã\x8d": "Í", "Ã“": "Ó", "Ãš": "Ú",
                "Ã±": "ñ", "Ã‘": "Ñ",
            }
            for k, v in reemplazos.items():
                s = s.replace(k, v)
    return s


def limpiar_str(val) -> str:
    if val is None:
        return ""
    if isinstance(val, float):
        if pd.isna(val):
            return ""
        if val.is_integer():
            return str(int(val))
    s = reparar_mojibake(str(val)).strip()
    if s.lower() in ("nan", "none", "null"):
        return ""
    return s


def norm_ascii(texto) -> str:
    s = limpiar_str(texto).upper()
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    s = re.sub(r"[^A-Z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def limpiar_dni(val) -> str:
    s = limpiar_str(val)
    if not s:
        return ""
    s = re.sub(r"\.0$", "", s)
    digits = re.sub(r"\D", "", s)
    if len(digits) < 5 or len(digits) > 9:
        return ""
    return digits.lstrip("0") or ""


def get_fill_rgb(cell) -> str:
    fill = getattr(cell, "fill", None)
    if not fill or not fill.fill_type or fill.fill_type == "none":
        return ""
    sc = fill.start_color
    if sc and sc.type == "rgb":
        rgb = str(sc.rgb)
        if rgb not in ("00000000", "FFFFFFFF", "FFF8F9FA"):
            return rgb
    return ""


def parsear_fecha_segura(val, default_dt: datetime) -> datetime:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return default_dt
    if isinstance(val, pd.Timestamp):
        return val.to_pydatetime().replace(tzinfo=None)
    if isinstance(val, datetime):
        return val.replace(tzinfo=None)
    if isinstance(val, date):
        return datetime.combine(val, datetime.min.time())
    s = limpiar_str(val)
    if not s:
        return default_dt
    # Limpiar sufijos ISO Z
    s_clean = s.replace("T", " ").replace("Z", "").split(".")[0].strip()
    for fmt in (
        "%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y", "%d-%m-%Y %H:%M:%S", "%d-%m-%Y", "%d/%m/%y"
    ):
        try:
            return datetime.strptime(s_clean, fmt)
        except ValueError:
            pass
    try:
        dt = pd.to_datetime(s, dayfirst=True)
        if pd.notna(dt):
            return dt.to_pydatetime().replace(tzinfo=None)
    except Exception:
        pass
    return default_dt


EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
PHONE_TEXT_RE = re.compile(
    r"(?:(?:\+?54\s*9?\s*)?(?:0?11|15)(?:[\s\-]*\d){8})\b|\b(?:4\d{3}[\s\-]+\d{4})\b"
)


def extraer_telefonos(raw_tel, textos_extra=()):
    encontrados = []

    def agregar_candidato(cand_str):
        c = re.sub(r"\.0$", "", cand_str.strip())
        digits = re.sub(r"\D", "", c)
        if len(digits) < 8 or len(digits) > 13:
            return
        if digits not in encontrados:
            encontrados.append(digits)

    rt = limpiar_str(raw_tel)
    if rt and norm_ascii(rt) not in ("NO", "NONO", "NO DEJO", "TENEMOS", "SIN DATOS", "SIN DATO", "X", "0"):
        partes = re.split(r"[/,;|\n]+", rt)
        for p in partes:
            agregar_candidato(p)

    for txt in textos_extra:
        t = limpiar_str(txt)
        if not t:
            continue
        for m in PHONE_TEXT_RE.finditer(t):
            agregar_candidato(m.group(0))

    tel1 = encontrados[0] if len(encontrados) >= 1 else None
    tel2 = encontrados[1] if len(encontrados) >= 2 else None
    return tel1, tel2


def extraer_mail(raw_mail, textos_extra=()):
    rm = limpiar_str(raw_mail)
    if rm:
        m = EMAIL_RE.search(rm)
        if m:
            return m.group(0).lower()
    for txt in textos_extra:
        t = limpiar_str(txt)
        if t:
            m = EMAIL_RE.search(t)
            if m:
                return m.group(0).lower()
    return None


# ==============================================================================
# 3. ÍNDICE DE PADRÓN Y BÚSQUEDA DE AFILIADOS SIN DNI
# ==============================================================================
STOP_WORDS_CALLE = {
    "AV", "AVENIDA", "CALLE", "PJE", "PASAJE", "DR", "GRAL", "GENERAL",
    "TTE", "CNEL", "PRES", "PTE", "DE", "DEL", "LA", "LAS", "LOS", "EL", "Y"
}


def tokenizar_domicilio(dom_str: str):
    a = norm_ascii(dom_str)
    if not a:
        return set(), ""
    # Separar letras pegadas a números (ej: CRUZ6296 -> CRUZ 6296)
    a = re.sub(r"([A-Z])(\d)", r"\1 \2", a)
    a = re.sub(r"(\d)([A-Z])", r"\1 \2", a)
    a_main = re.split(r"\b(PISO|DEPTO|DTO|DPTO|CP|CIUDAD DE BUENOS AIRES|CABA|PB|PA)\b", a)[0]
    nums = re.findall(r"\b\d{1,5}\b", a_main)
    if not nums:
        nums = re.findall(r"\b\d{1,5}\b", a)
    num = nums[0] if nums else ""
    words = {w for w in a_main.split() if not w.isdigit() and w not in STOP_WORDS_CALLE and len(w) >= 3}
    return words, num


class BuscadorPadron:
    def __init__(self, db):
        self.dni_map = {}
        self.por_comuna = defaultdict(list)
        self.por_token_apellido = defaultdict(list)
        self.por_domicilio_comuna = defaultdict(list)

        afiliados = db.query(
            models.Afiliado.id,
            models.Afiliado.dni,
            models.Afiliado.apellido,
            models.Afiliado.nombre,
            models.Afiliado.comuna,
            models.Afiliado.barrio,
            models.Afiliado.circuito,
            models.Afiliado.domicilio,
            models.Afiliado.organizacion,
            models.Afiliado.referencia_gremial,
            models.Afiliado.grupo,
        ).all()

        for af in afiliados:
            d = limpiar_dni(af.dni)
            if d:
                self.dni_map[d] = af
            ap_n = norm_ascii(af.apellido)
            no_n = norm_ascii(af.nombre)
            ap_toks = set(ap_n.split())
            full_toks = set((ap_n + " " + no_n).split())
            st_words, st_num = tokenizar_domicilio(af.domicilio)
            rec = (af, ap_n, no_n, ap_toks, full_toks, st_words, st_num)
            self.por_comuna[af.comuna].append(rec)
            for t in ap_toks:
                if len(t) >= 3:
                    self.por_token_apellido[t].append(rec)
            if st_num and af.comuna:
                self.por_domicilio_comuna[(af.comuna, st_num)].append(rec)

    def _similitud_nombre(self, q_toks, ap_toks, full_toks, hay_pista_dom_o_nombre=False):
        if not q_toks:
            return 0, False
        q_set = set(q_toks)
        tiene_apellido = bool(q_set & ap_toks)
        best_ap_ratio = 0.0
        if not tiene_apellido:
            # Solo correr SequenceMatcher si comparte algún nombre, altura de domicilio, o prefijo/sufijo de 3 letras
            if not hay_pista_dom_o_nombre and not (q_set & full_toks):
                tiene_prefijo = any(
                    len(qt) >= 3 and len(at) >= 3 and (qt[:3] == at[:3] or qt[-3:] == at[-3:])
                    for qt in q_toks for at in ap_toks
                )
                if not tiene_prefijo:
                    return 0, False

            ap_concat = "".join(ap_toks)
            for qt in q_toks:
                if len(qt) < 3:
                    continue
                for at in ap_toks:
                    if len(at) < 3:
                        continue
                    r = difflib.SequenceMatcher(None, qt, at).ratio()
                    if r > best_ap_ratio:
                        best_ap_ratio = r
                if len(ap_toks) > 1:
                    r2 = difflib.SequenceMatcher(None, qt, ap_concat).ratio()
                    if r2 > best_ap_ratio:
                        best_ap_ratio = r2
            if best_ap_ratio >= 0.78:
                tiene_apellido = True

        if not tiene_apellido:
            return 0, False

        common = q_set & full_toks
        if q_set <= full_toks:
            score = 60 + len(q_set) * 6
        elif full_toks <= q_set:
            score = 55 + len(full_toks) * 6
        else:
            score = len(common) * 18 + (22 if best_ap_ratio >= 0.78 and not (q_set & ap_toks) else 0)
        return score, True

    def buscar(self, comuna: int, dni_raw=None, nombre_completo=None, apellido=None, nombre=None, domicilio=None, circuito=None):
        # 1. Por DNI directo
        d = limpiar_dni(dni_raw)
        if d and d in self.dni_map:
            return self.dni_map[d]

        # Caso especial columnas invertidas (ej: C11 fila 178 donde Domicilio='Pablo quiroga' y Nombre=2928)
        nc_clean = limpiar_str(nombre_completo)
        dom_clean = limpiar_str(domicilio)
        if nc_clean.isdigit() and dom_clean and not any(ch.isdigit() for ch in dom_clean):
            nc_clean, dom_clean = dom_clean, nc_clean

        q_str = norm_ascii(nc_clean) if nc_clean else norm_ascii(f"{limpiar_str(apellido)} {limpiar_str(nombre)}")
        if q_str in ("", "X", "A", "VARIOS", "SIN DATO", "SIN DATOS", "NONE"):
            q_toks = []
        else:
            q_toks = [t for t in q_str.split() if len(t) >= 2]

        st_words, st_num = tokenizar_domicilio(dom_clean)

        # 2. Si NO hay nombre en el Excel pero SÍ hay domicilio exacto en la comuna (ej. C11 17-4)
        if not q_toks and st_num and st_words and comuna:
            cands_dom = self.por_domicilio_comuna.get((comuna, st_num), [])
            matches_dom = []
            for rec in cands_dom:
                af, _, _, _, _, af_words, _ = rec
                if (st_words & af_words) or any(
                    difflib.SequenceMatcher(None, sw, aw).ratio() >= 0.82
                    for sw in st_words for aw in af_words
                ):
                    matches_dom.append(af)
            if len(matches_dom) == 1:
                return matches_dom[0]
            return None

        if not q_toks:
            return None

        def evaluar(candidatos, exigir_calle_si_un_token=True):
            mejores = []
            for af, ap_n, no_n, ap_toks, full_toks, af_st_words, af_num in candidatos:
                misma_altura = bool(st_num and af_num and st_num == af_num)
                n_score, ok_ap = self._similitud_nombre(q_toks, ap_toks, full_toks, hay_pista_dom_o_nombre=misma_altura)
                if not ok_ap:
                    continue
                d_score = 0
                calle_match = False
                if st_words and af_st_words:
                    inter = st_words & af_st_words
                    if inter:
                        calle_match = True
                        d_score += 25 + len(inter) * 5
                    elif any(
                        sw[:4] == aw[:4] or sw in aw or aw in sw
                        for sw in st_words for aw in af_st_words
                        if len(sw) >= 4 and len(aw) >= 4
                    ) or (
                        misma_altura and any(
                            difflib.SequenceMatcher(None, sw, aw).ratio() >= 0.82
                            for sw in st_words for aw in af_st_words
                        )
                    ):
                        calle_match = True
                        d_score += 22
                if st_num and af_num:
                    if st_num == af_num:
                        d_score += 35
                    elif calle_match and abs(int(st_num) - int(af_num)) <= 100:
                        d_score += 12

                if exigir_calle_si_un_token and len(q_toks) < 2 and d_score < 40:
                    continue
                # Si en el Excel vino un domicilio claro con calle+altura y hay candidatos,
                # evitar matchear un homónimo de otra punta de la ciudad salvo nombre de 3+ tokens exactos
                if st_words and st_num and d_score == 0 and n_score < 72:
                    continue

                c_score = 8 if (circuito and af.circuito and str(circuito).strip(".0") == str(af.circuito)) else 0
                total = n_score + d_score + c_score
                if total >= 62:
                    mejores.append((total, af))
            mejores.sort(key=lambda x: x[0], reverse=True)
            return mejores

        # Primero en la comuna indicada
        res_com = evaluar(self.por_comuna.get(comuna, []))
        if res_com and res_com[0][0] >= 68:
            return res_com[0][1]

        # Búsqueda ampliada en toda CABA por tokens de apellido
        cands_wide = []
        vistos = set()
        for t in q_toks:
            if len(t) >= 3:
                for rec in self.por_token_apellido.get(t, []):
                    if rec[0].id not in vistos:
                        vistos.add(rec[0].id)
                        cands_wide.append(rec)
        res_wide = evaluar(cands_wide)
        if res_wide and res_wide[0][0] >= 85:
            return res_wide[0][1]

        if res_com:
            return res_com[0][1]
        return None


# ==============================================================================
# 4. ESTANDARIZACIÓN DE CAMPOS Y COMENTARIOS
# ==============================================================================
def estandarizar_seguimiento(
    afiliado,
    usuario_carga: str,
    usuario_id: int,
    fecha_dt: datetime,
    stage_rank: float,
    quien_cargo_raw: str = "",
    se_logro_raw: str = "",
    recepcion_raw: str = "",
    motivo_no_raw: str = "",
    obs_contacto_raw: str = "",
    obs_extra_raw: str = "",
    carnet_tiene_raw: str = "",
    carnet_quiere_raw: str = "",
    org_raw: str = "",
    k_raw: str = "",
    vinculo_raw: str = "",
    quien_atendio_raw: str = "",
    certificador_raw: str = "",
    tel_raw: str = "",
    mail_raw: str = "",
    punteado_raw: str = "",
    resultado_directo: str = "",
    notas_adicionales: list = None,
):
    notas_adicionales = [limpiar_str(x) for x in (notas_adicionales or []) if limpiar_str(x)]
    se_logro = norm_ascii(se_logro_raw)
    recep = norm_ascii(recepcion_raw)
    motivo = limpiar_str(motivo_no_raw)
    obs_c = limpiar_str(obs_contacto_raw)
    obs_e = limpiar_str(obs_extra_raw)
    org_s = limpiar_str(org_raw)
    k_s = limpiar_str(k_raw)
    vinc_s = limpiar_str(vinculo_raw)
    punt_s = limpiar_str(punteado_raw)

    todo_texto = " | ".join(filter(None, [motivo, obs_c, obs_e, org_s, k_s, vinc_s] + notas_adicionales))
    todo_norm = norm_ascii(todo_texto)
    motivo_norm = norm_ascii(motivo)

    # 1. Teléfono y Mail (columnas + extracción desde comentarios)
    telefono, telefono_alt = extraer_telefonos(tel_raw, [obs_c, obs_e, motivo] + notas_adicionales)
    mail = extraer_mail(mail_raw, [obs_c, obs_e] + notas_adicionales)

    # 2. Estado Carnet
    ct_norm = norm_ascii(carnet_tiene_raw)
    cq_norm = norm_ascii(carnet_quiere_raw)
    estado_carnet = None
    if (
        ct_norm == "ENTREGADO"
        or cq_norm == "ENTREGADO"
        or norm_ascii(resultado_directo) == "ENTREGAMOS CARNET"
        or "ENTREGAMOS CREDENCIAL" in todo_norm
        or "CARNET ENTREGADO" in todo_norm
    ):
        estado_carnet = CARNET_ENTREGADO
    elif ct_norm in ("SI", "TIENE", "YA TIENE"):
        estado_carnet = CARNET_TENIA
    elif (
        cq_norm in ("QUIERE TRAMITARLO", "QUIERE", "SI", "HACER CARNET", "PENDIENTE DE ENTREGA", "PENDIENTE RETIRO PJ")
        or ct_norm in ("QUIERE", "HACER CARNET", "PENDIENTE DE ENTREGA", "PENDIENTE RETIRO PJ")
        or any(p in todo_norm for p in (
            "LLEVAR CARNET", "DARLE CARNET", "ENTREGARLE EL CARNET", "ENTREGAR CARNET",
            "VOLVER CON CREDENCIAL", "VOLVER POR LA CREDENCIAL", "PEDIR CREDENCIAL",
            "QUIERE EL CARNET", "CARNET LO PIDIO", "RECIBIR EL CARNET",
            "CARNET PENDIENTE DE ENTREGA", "SOLICITUD CARNET"
        ))
    ):
        estado_carnet = CARNET_SOLICITO
    elif (
        cq_norm in ("NO MUESTRA INTERES", "NO LE INTERESA", "NO")
        or ct_norm in ("NO LE INTERESA", "NO QUIERE")
        or "NO ESTABA INTERESADA EN QUE LE TRAIGAMOS EL CARNET" in todo_norm
    ):
        estado_carnet = CARNET_NO_QUIERE

    # 3. Resultado del Contacto
    resultado_contacto = None
    rd_norm = norm_ascii(resultado_directo)

    if resultado_directo in {
        RES_BUENA, RES_MALA, RES_NO_CARTA, RES_NO_NADA,
        RES_MUDO, RES_DIR_INC, RES_FALLECIO, RES_NO_AFIL, RES_BAJA
    }:
        resultado_contacto = resultado_directo
    elif any(w in todo_norm or w in rd_norm for w in ("FALLECI", "MURIO", "DIFUNTO")):
        resultado_contacto = RES_FALLECIO
    elif any(w in todo_norm or w in rd_norm for w in ("SE DESAFILI", "SE QUIERE DESAFILIAR", "SE VA A DESAFILIAR", "PIDIO BAJA")):
        resultado_contacto = RES_BAJA
    elif any(w in todo_norm or w in rd_norm for w in (
        "DICE NO ESTAR AFILIAD", "DICE QUE NO ESTA AFILIAD", "DICE NO SER AFILIAD",
        "DICE NO HABERSE AFILIAD", "DICE QUE NO SE AFILIO", "NO SABIA QUE ESTABA AFILIAD",
        "NO QUIERE NI ESTAR AFILIAD", "AFILIADA RADICAL POR ERROR", "AFILIACION REBOTADA"
    )):
        resultado_contacto = RES_NO_AFIL
    else:
        # Detectar mudanza o domicilio inexistente cuando NO hubo contacto positivo directo
        es_mudo = any(w in motivo_norm or w in rd_norm for w in (
            "YA NO VIVE", "NO VIVE MAS", "SE MUDO", "NO VIVE AHI", "NO VIVE ALLI",
            "NO VIVE ACA", "VIVE EN ITALIA", "VIVE EN TORTUGUITAS", "NO HAY AFILIADO",
            "CASA DEL PADRE", "INTERNADA EN GERIATRICO", "DUENO DEL INMUEBLE PERO NO VIVE"
        )) or (se_logro not in ("SI",) and any(w in todo_norm for w in (
            "NO VIVE MAS", "SE MUDO", "NO VIVE AHI", "NO VIVE ALLI", "NO VIVE ACA"
        )))

        es_dir_inc = any(w in motivo_norm or w in rd_norm for w in (
            "NO EXISTE EL DOMICILIO", "NO EXISTE LA DIRECCION", "NO EXISTE DIRECCION",
            "NO EXISTE DOMICILIO", "NO EXISTE LA PROPIEDAD", "NO EXISTE EDIFICIO",
            "NO EXISTE EL PISO", "NO EXISTE PISO", "NO EXISTE BOTON",
            "MAL DOMICILIO", "MAL LA DIRECCION", "ESTA MAL LA DIRECCION",
            "INCORRECTA DIRECCION", "DIRECCION PARECE INCORRECTA", "DIRECCION ES INCORRECTA",
            "DOMICILIO TAPIADO", "CASA TAPEADA", "CASA ABANDONADA", "PH ESTA ABANDONADO",
            "DEMOLIERON LA CASA", "PROPIEDAD CERRADA", "FABRICA CERRADA",
            "ES UNA IGLESIA", "JARDIN DE INFANTES", "LOCAL ESPASA", "LOCAL DE CUEROS",
            "SIN PISO", "SIN DATO DE PISO", "NO TIENE NUMERO DE PISO", "NO SABIAMOS DTO",
            "FALTA UN TIMBRE", "FALTA TIMBRE", "CASA EN OBRA", "NO VIVE NADIE"
        )) or (se_logro not in ("SI",) and any(w in todo_norm for w in (
            "NO EXISTE EL DOMICILIO", "NO EXISTE LA DIRECCION", "NO EXISTE DIRECCION",
            "NO EXISTE DOMICILIO", "MAL LA DIRECCION", "ESTA MAL LA DIRECCION", "DOMICILIO TAPIADO"
        )))

        dejo_carta = any(w in todo_norm or w in rd_norm or w in recep for w in (
            "DEJAMOS CARTA", "DEJAMOS LA CARTA", "SE DEJA BAJO PUERTA", "SE DEJO BAJO PUERTA",
            "SE DEJA ABAJO DE LA PUERTA", "SE DEJO ABAJO DE LA PUERTA", "SE DEJAN ABAJO DE LA PUERTA",
            "SE DEJA EN BUZON", "SE DEJA EN EL BUZON", "DEJAMOS EN EL BUZON", "CARTA EN BUZON",
            "CARTA EN EL BUZON", "CARTA BAJO PUERTA", "CARTA BAJOPUERTA", "CARTA ENTREGADA",
            "SE ENTREGO NOTA", "SE LE DEJO NOTA", "SE LE DEJO VOLANTE", "DEJO VOLANTE",
            "SOLO CARTA", "DEJAMOS VOLANTE", "SE DEJO CARTA"
        ))

        mala_recep = (
            recep in ("MALA", "MALA GORILA", "NO LE INTERESA")
            or "MALA RECEPCION" in rd_norm
            or "NO ESTA INTERESADO" in rd_norm
            or "NO ESTA INTERESADO" in motivo_norm
            or "NO LE INTERESA" in motivo_norm
            or norm_ascii(k_s) in ("ANTIKIRCHNERISTA", "DESINTERESADA")
            or norm_ascii(org_s) in ("ANTI K", "OPOSITOR", "NO NOS QUIERE")
            or any(w in todo_norm for w in (
                "ODIA A CRISTINA", "ODIA A LA CAMPORA", "GORILA", "VIEJO FACHO",
                "LIBERTARIO", "ANTIK", "MALA ONDA", "NO QUIERE SABER NADA",
                "NO LE INTERESA", "CONTRARIO A NUESTRA FUERZA", "NO ROTUNDO",
                "NO NOS QUIERE"
            ))
            or (rd_norm == "NO ESTABA" and norm_ascii(obs_e) == "CORTO")
        )

        # Casos donde 'No' en formulario en realidad dice 'es compañera de la UB' / 'MILITANTE'
        conocido_ub_sin_timbre = se_logro == "NO" and any(w in motivo_norm for w in (
            "ES COMPANERA DE LA UB", "ES COMPANERO DE LA UB", "COMPANERA MILITANTE"
        ))

        if es_dir_inc and se_logro != "SI":
            resultado_contacto = RES_DIR_INC
        elif es_mudo and se_logro != "SI":
            resultado_contacto = RES_MUDO
        elif (
            se_logro == "SI"
            or recep == "PUDIMOS CONTACTAR BUENA RECEPCION"
            or rd_norm in ("CONTACTADO", "PUDIMOS CONTACTAR BUENA RECEPCION", "ENTREGAMOS CARNET", "PUDIMOS CONTACTAR MALA RECEPCION", "NOS ATENDIO", "BUENA RECEPCION COMPANERAS", "BUENA RECEPCION COMPANERO", "COMPANERO DE LA UB MONO ESCALANTE", "VECINO ADHERENTE", "CARTA ENTREGADA BUENA RECEPCION")
            or conocido_ub_sin_timbre
        ):
            # Si en formulario pusieron Sí pero recepción fue 'NO RESPONDIO PERO DEJAMOS CARTA/CONTACTO' (pasa en C1 10 filas!)
            if "NO RESPONDIO" in recep and dejo_carta:
                resultado_contacto = RES_NO_CARTA
            elif mala_recep:
                resultado_contacto = RES_MALA
            else:
                resultado_contacto = RES_BUENA
        elif mala_recep:
            resultado_contacto = RES_MALA
        elif dejo_carta:
            resultado_contacto = RES_NO_CARTA
        else:
            resultado_contacto = RES_NO_NADA

    # 4. Quién atendió
    qa_norm = norm_ascii(quien_atendio_raw)
    quien_atendio = None
    if qa_norm in ("EL TITULAR", "SI"):
        quien_atendio = "El titular"
    elif "FAMILIAR" in qa_norm or "ESPOSA" in qa_norm or any(w in todo_norm for w in (
        "ATENDIO LA MADRE", "ATENDIO EL PADRE", "ATENDIO EL PAPA", "ATENDIO EL HIJO",
        "ATENDIO LA HIJA", "ATENDIO LA HIJIA", "ATENDIO EL HERMANO", "ATENDIO LA HERMANA",
        "NOS ATENDIO SU COMPANERA", "HABLAMOS CON EL PADRE", "HABLAMOS CON LA HIJA",
        "RESPONDE SU MADRE", "RECIBE CONYUGE", "RECIBIO CONYUGE", "RECIBE HIJA",
        "ES LA MADRE DEL AFILIADO", "ES EL PADRE DEL AFILIADO", "ES LA ESPOSA DEL AFILIADO",
        "ES LA MUJER DEL AFILIADO", "NOS RECIBIO UN FAMILIAR", "COMUNICAMOS POR MEDIO DE SU MADRE",
        "DEJAMOS CARTA A PARIENTE", "VOLANTE A LA HNA"
    )):
        quien_atendio = "Familiar"
    elif "VECINO" in qa_norm or "PORTERO" in qa_norm or any(w in todo_norm for w in (
        "RESPONDIO OTRA PERSONA", "ATENDIO UN VECINO", "MEDIO DE VECINO",
        "DEJAMOS CARTA AL PORTERO", "PORTERO NOS DIJO"
    )):
        quien_atendio = "Vecino o portero"
    elif resultado_contacto in (RES_NO_CARTA, RES_NO_NADA, RES_DIR_INC):
        quien_atendio = "Nadie"
    elif resultado_contacto in (RES_BUENA, RES_MALA):
        quien_atendio = "El titular"

    # 5. Certificador de afiliación
    cert_norm = norm_ascii(certificador_raw)
    certificador = None
    if cert_norm == "UC" or "CERTIFICADOR UC" in norm_ascii(org_s) or "CERTIFICADOR UC" in todo_norm:
        certificador = "UC"
    elif cert_norm == "NEP" or "CERTIFICADOR NEP" in norm_ascii(org_s) or "CERTIFICADOR NEP" in todo_norm or "NEP ALIADOS" in norm_ascii(punt_s):
        certificador = "NEP"
    elif afiliado and afiliado.grupo:
        g_up = afiliado.grupo.strip().upper()
        if g_up in ("UC", "NEP"):
            certificador = g_up
        elif g_up:
            certificador = "Otro"

    # 6. Organización Política y Vínculo
    organizacion = None
    vinculo = None
    org_n = norm_ascii(org_s)
    k_n = norm_ascii(k_s)
    vinc_n = norm_ascii(vinc_s)

    es_ex_lc = any(w in todo_norm for w in ("EX MILITANTE LC", "EX MILITANTES LC", "EX ADHERENTE LC", "EX CAMPORA", "EX ORGA", "MILITO ANTERIORMENTE EN LA CAMPORA", "EX GATICA"))
    contra_lc = any(w in todo_norm for w in ("ODIA A LA CAMPORA", "NO LE GUSTA MAXIMO NI LA CAMPORA", "ENOJADA CON LA INTERNA Y LA POSTURA DE LA CAMPORA", "QUE HACE LA CAMPORA"))

    if resultado_contacto == RES_MALA and any(w in todo_norm for w in ("GORILA", "LIBERTARIO", "VIEJO FACHO", "ANTIK", "ANTI K", "ANTIKIRCHNERISTA", "OPOSITOR", "RADICAL", "NO NOS QUIERE")):
        organizacion = "Sin organización"
    elif (
        org_n in ("LA CAMPORA", "CAMPORA", "LC", "LC PROPIO", "LC ADHERENTE", "DE LA ORGA", "LA CAMPORA ADHERENTE")
        or ("MILITANTE LC" in todo_norm and not es_ex_lc)
        or ("MILITA EN LC" in todo_norm and not es_ex_lc)
        or ("ADHERENTE LC" in todo_norm and not es_ex_lc)
        or ("ES MILITANTE DE LA CAMPORA" in todo_norm and not es_ex_lc)
        or any(w in todo_norm for w in (
            "COMPA UB", "COMPANERA UB", "COMPANERO DE LA UB", "MILITANTE DE CASA GATICA",
            "MILITANTE DEL LIMONERO", "CRO DE LA VALLESE", "MILITANTE ORGANICO",
            "ADHERENTE WALSH", "ADHERENTE LEGADO"
        ))
    ) and not contra_lc:
        organizacion = "La Cámpora"
    elif (
        org_n in ("NEP", "NEP ALIADO")
        or "VOTA NEP" in todo_norm
        or "REFERENCIA CON EL NEP" in todo_norm
        or "SOLICITUD CARNET NEP" in todo_norm
        or ("PUNTEAD" in todo_norm and "NEP" in todo_norm)
        or norm_ascii(obs_c) == "NEP"
        or norm_ascii(obs_e) == "NEP"
    ):
        organizacion = "NEP"
    elif "PXC" in org_n or "PXC" in todo_norm:
        organizacion = "PxC"
    elif "HORMIGUERO" in org_n or "HORMIGUERO" in todo_norm:
        organizacion = "El Hormiguero"
    elif ("MOV EVITA" in org_n or "MOVIMIENTO EVITA" in todo_norm) and "MILITABA EN EL EVITA" not in todo_norm:
        organizacion = "MOV. EVITA"
    elif org_n in ("ALIADOS", "ALIADO"):
        organizacion = "Aliados"
    elif any(w in org_n or w in todo_norm for w in (
        "MDF", "PATRIA SOLIDARIA", "LA PATRIA ES EL OTRO OM", "LPO", "FORJANDO",
        "TEJIENDO EL BARRIO", "UYO", "MILITANTE DEL PM", "LAMMENS", "NUEVO ENCUENTRO",
        "GRABOIS", "FTP", "MEGAFON", "JUP", "DE OTRA ORGANIZACION", "COMPANERO OTROS SECTORES"
    )):
        organizacion = "Otro espacio (especificar)"
    elif (
        k_n in ("CFK MK", "AK", "CFK PERO")
        or org_n in ("CERCANO", "ADHERENTE DE CFK", "COMPANERO NOSOTROS")
        or any(w in todo_norm for w in (
            "AMA A CRISTINA", "AMA A CFK", "QUIERE A CRISTINA", "QUIERE A CFK",
            "BANCA A CRISTINA", "BANCA A CFK", "BANCA CFK", "VOTA A CRISTINA", "VOTA CFK",
            "CRISTINISTA", "KIRCHNERISTA", "KIRCHNERSITA", "NOS VOTA", "LO VOTARIA A MARIANO",
            "CFK MK", "OJO HOY AK", "CFK PERO"
        ))
    ):
        organizacion = "Kirchnerismo no Organizado"

    # Enriquecer con organización de la BD si no fue contradicha ni especificada más concretamente
    if afiliado and afiliado.organizacion and afiliado.organizacion.strip():
        org_bd = afiliado.organizacion.strip()
        if organizacion is None:
            organizacion = org_bd
        elif organizacion == "Kirchnerismo no Organizado" and org_bd in ORGS_CONCRETAS:
            organizacion = org_bd

    # Vínculo ('Militante activo' vs 'Adherente')
    if (
        any(w in todo_norm or w in vinc_n or w in org_n for w in (
            "MILITANTE ACTIVO", "MILITANTE ACTIVA", "MILITANTE LC", "MILITA EN LC",
            "MILITANTE DE CASA GATICA", "MILITANTE DEL LIMONERO", "MILITANTE ORGANICO",
            "ES MILITANTE DE LA CAMPORA", "COMPANERA MILITANTE", "MILITANTE DEL PM",
            "MILITA CJ", "MILITA EN LA UNQ"
        )) and not es_ex_lc
    ) or (org_n == "LC PROPIO" and "MILITANTE" in norm_ascii(obs_c)):
        vinculo = "Militante activo"
    elif (
        any(w in todo_norm or w in vinc_n or w in org_n for w in (
            "ADHERENTE", "ADHERENCIA", "CERCANO", "COMPANERO NOSOTROS", "COMPA UB",
            "NOS VOTA", "VECINO ADHERENTE", "VECINA ADHERENTE", "VECINO WALSH", "VECINA WALSH"
        ))
        or k_n in ("CFK MK", "AK")
        or (organizacion in ("La Cámpora", "Kirchnerismo no Organizado") and resultado_contacto == RES_BUENA)
    ):
        vinculo = "Adherente"

    # 7. Referencia Gremial
    referencia_gremial = None
    if any(w in todo_norm for w in ("CENTRO DE JUBILADOS", "CENTRO DE JUBI", "CENTRO DE JUB", "ADHERENTE CJ", "MILITA CJ")):
        referencia_gremial = "Centro de Jubilados"
    elif "SUTERH" in todo_norm or "SINDICATO PORTEROS" in todo_norm:
        referencia_gremial = "SUTERH"
    elif "UPCN" in todo_norm or "DI PROSPERO" in todo_norm:
        referencia_gremial = "UPCN"
    elif re.search(r"\bATE\b", todo_norm):
        referencia_gremial = "ATE"
    elif re.search(r"\bUTE\b", todo_norm):
        referencia_gremial = "UTE"
    elif re.search(r"\bAFIP\b", todo_norm):
        referencia_gremial = "AFIP"
    elif "TAXISTA" in todo_norm:
        referencia_gremial = "Taxistas"
    elif any(w in todo_norm for w in ("MILITA EN LA CTA", "MILITA GREMIALMENTE", "PASEADORES DE PERRO", "MILITA EN UN SINDICATO")):
        referencia_gremial = "Otro"
    elif afiliado and afiliado.referencia_gremial and afiliado.referencia_gremial.strip():
        referencia_gremial = afiliado.referencia_gremial.strip()

    # 8. Requiere Seguimiento
    if resultado_contacto in (RES_FALLECIO, RES_BAJA, RES_NO_AFIL):
        requiere_seguimiento = "NO"
    elif (
        estado_carnet == CARNET_SOLICITO
        or any(w in todo_norm for w in (
            "VOLVER A PASAR", "VOLVER A VISITAR", "VOLVER DE DIA", "VOLVER SI HAY",
            "VOLVER A PREGUNTAR", "PASAR EN LA SEMANA", "TOCARLE TIMBRE POST",
            "CONTACTAR AL AFILIADO", "HAY QUE VOLVER", "VER EVA", "VER ESTEFI",
            "VER BARROSO", "INTERESADA EN SUMARSE", "GANAS DE SUMARSE", "SE SUMA A MILITAR",
            "HAY QUE AFILIAR", "SE PUEDE CONVENCER", "NECESITA MOVILIDAD",
            "PUEDE BUSCARLO PARA IR A VOTAR", "NO PUDO RESPONDER EN ESE MOMENTO VOLVER"
        ))
    ):
        requiere_seguimiento = "SI"
    else:
        requiere_seguimiento = "NO"

    # 9. Quién cargó (obligatorio NOT NULL en DB)
    quien_cargo = limpiar_str(quien_cargo_raw)
    if not quien_cargo:
        quien_cargo = usuario_carga

    # 10. Observaciones limpias y consolidadas
    partes_obs = []
    vistos_obs = set()
    for p in [obs_c, obs_e, motivo if motivo_norm not in ("", "NO HABIA NADIE", "YA NO VIVE EN EL DOMICILIO", "FALLECIO") else ""] + notas_adicionales:
        p_limpio = limpiar_str(p)
        if p_limpio and norm_ascii(p_limpio) not in vistos_obs:
            vistos_obs.add(norm_ascii(p_limpio))
            partes_obs.append(p_limpio)
    observaciones = " | ".join(partes_obs) if partes_obs else None

    return {
        "afiliado_id": afiliado.id,
        "dni": str(afiliado.dni).strip(),
        "usuario_id": usuario_id,
        "usuario que carga": usuario_carga,
        "fecha": fecha_dt,
        "ultimo_contacto": None,
        "quien_cargo": quien_cargo,
        "resultado_contacto": resultado_contacto,
        "estado_carnet": estado_carnet,
        "organizacion": organizacion,
        "vinculo": vinculo,
        "referencia_gremial": referencia_gremial,
        "quien_atendio": quien_atendio,
        "certificador_afiliacion": certificador,
        "requiere_seguimiento": requiere_seguimiento,
        "telefono": telefono,
        "telefono_alt": telefono_alt,
        "mail": mail,
        "observaciones": observaciones,
        "_stage_rank": stage_rank,
        "_es_basica": not usuario_carga.startswith("comuna"),
    }


# ==============================================================================
# 5. EXTRACCIÓN DE NOTAS DE FORMULARIO GOOGLE ESTÁNDAR
# ==============================================================================
def armar_notas_formulario(sumar_raw, vinc_ref_raw, nom_ref_raw, dom_ref_raw, tel_ref_raw, prob_caba_raw, prob_barrio_raw):
    notas = []
    if norm_ascii(sumar_raw) == "SI" or limpiar_str(nom_ref_raw):
        partes_ref = [x for x in map(limpiar_str, [vinc_ref_raw, nom_ref_raw, dom_ref_raw, tel_ref_raw]) if x]
        if partes_ref:
            notas.append("Referido: " + " - ".join(partes_ref))
    pc = limpiar_str(prob_caba_raw)
    if pc and norm_ascii(pc) not in ("NO CONTESTO", "NO DIJO"):
        notas.append(f"Problema CABA: {pc}")
    pb = limpiar_str(prob_barrio_raw)
    if pb and norm_ascii(pb) not in ("NO CONTESTO", "NO DIJO"):
        notas.append(f"Problema barrio: {pb}")
    return notas


# ==============================================================================
# 6. PARSERS POR COMUNA
# ==============================================================================
def procesar_todos_los_excels(db, buscador: BuscadorPadron, usuarios_map: dict):
    registros = []
    omitidos = []

    def uid(uname):
        return usuarios_map[uname]

    def abrir_wb(rel_path, con_estilos=False):
        full = os.path.join(SEG_DIR, rel_path)
        f = open(full, "rb")
        return openpyxl.load_workbook(f, data_only=True, read_only=not con_estilos), f

    def iter_filas(ws, min_row=2, max_col=32):
        vacias_seguidas = 0
        for r_i, row in enumerate(ws.iter_rows(min_row=min_row, max_col=max_col, values_only=True), start=min_row):
            if not row or not any(x is not None and str(x).strip() != "" for x in row):
                vacias_seguidas += 1
                if vacias_seguidas >= 80:
                    break
                continue
            vacias_seguidas = 0
            # Asegurar longitud mínima cómoda para indexar sin IndexError
            if len(row) < max_col:
                row = tuple(row) + (None,) * (max_col - len(row))
            yield r_i, row

    # --------------------------------------------------------------------------
    # COMUNA 1
    # --------------------------------------------------------------------------
    ub_c1_map = {
        "UB AMOR A LA PATRIA": ("amor_a_la_patria", "UB Amor a la Patria"),
        "UB MONO ESCALANTE": ("oscar_mono_escalante", "UB Mono Escalante"),
        "UB LA PATRIA DE LOS HUMILDES": ("la_patria_de_los_humildes", "UB La Patria de los Humildes"),
        "UB MARTINA CHAPANAY": ("martina_chapanay", "UB Martina Chapanay"),
        "UB MARIA REMEDIOS DEL VALLE": ("maria_remedios", "UB María Remedios del Valle"),
        "UB ESPACIO CHACABUCO": ("espacio_chacabuco", "UB Espacio Chacabuco"),
    }
    wb, f = abrir_wb("comuna  1/Comuna 1 nuevo.xlsx")
    ws = wb["Respuestas de formulario 1"]
    for r_i, row in iter_filas(ws, min_row=2, max_col=28):
        if not any(row[:12]):
            continue
        ub_raw = limpiar_str(row[1])
        uname, qc_label = ub_c1_map.get(norm_ascii(ub_raw), ("comuna1", ub_raw or "comuna1"))
        nom_completo = limpiar_str(row[2]) or limpiar_str(row[25])
        dom = limpiar_str(row[4])
        af = buscador.buscar(1, nombre_completo=nom_completo, domicilio=dom)
        if not af:
            omitidos.append(("C1 Comuna 1.xlsx", r_i, nom_completo, dom))
            continue
        dt = parsear_fecha_segura(row[0], datetime(2026, 6, 1))
        notas = armar_notas_formulario(row[13], row[14], row[15], row[16] if norm_ascii(row[16]) != "RETIRO" else "", row[17], row[18], row[19])
        registros.append(estandarizar_seguimiento(
            af, uname, uid(uname), dt, 2.0,
            quien_cargo_raw=qc_label, se_logro_raw=row[7], recepcion_raw=row[8],
            obs_contacto_raw=row[9], motivo_no_raw=row[10],
            carnet_tiene_raw=row[11], carnet_quiere_raw=row[12],
            tel_raw=row[5], mail_raw=row[6], obs_extra_raw=row[20],
            notas_adicionales=notas,
        ))
    wb.close()
    f.close()

    wb, f = abrir_wb("comuna  1/Timbreo Comuna 1 Montserrat c15.xlsx")
    ws = wb["Hoja1"]
    for r_i, row in iter_filas(ws, min_row=2, max_col=12):
        if not any(row[:9]):
            continue
        resp = limpiar_str(row[0])
        if not resp:
            continue
        af = buscador.buscar(1, dni_raw=row[5], apellido=row[2], nombre=row[3], domicilio=row[7], circuito=row[1])
        if not af:
            omitidos.append(("C1 Montserrat c15", r_i, f"{row[2]} {row[3]}", row[5]))
            continue
        uname = "oscar_mono_escalante" if "MONO ESCALANTE" in norm_ascii(resp) else "comuna1"
        qc = "UB Mono Escalante" if uname == "oscar_mono_escalante" else "comuna1"
        registros.append(estandarizar_seguimiento(
            af, uname, uid(uname), datetime(2026, 5, 30), 1.0,
            quien_cargo_raw=qc, resultado_directo=resp, obs_contacto_raw=resp,
            punteado_raw=row[8],
        ))
    wb.close()
    f.close()

    # --------------------------------------------------------------------------
    # COMUNA 5 (3 etapas cronológicas: Abril -> Junio V2 -> Julio 13.07.26)
    # --------------------------------------------------------------------------
    # Primero indexamos a qué UB pertenece cada DNI según las pestañas de V2
    c5_ub_por_dni = {}
    v2_suffix_map = {
        "58 - C": ("cfk", "UB CFK"),
        "59 - C": ("cfk", "UB CFK"),
        "58-M": ("tita_merello", "UB Tita Merello"),
        "59 - M": ("tita_merello", "UB Tita Merello"),
        "60 - D": ("casa_cultural_los_dandys_de_boedo", "Los Dandys de Boedo"),
        "62 - D": ("casa_cultural_los_dandys_de_boedo", "Los Dandys de Boedo"),
        "61 - Le": ("leales_de_corazon", "UB Leales de Corazón"),
        "67 - Le": ("leales_de_corazon", "UB Leales de Corazón"),
        "64 - L": ("centro_cultural_limonero", "CC Limonero"),
        "65 - L": ("centro_cultural_limonero", "CC Limonero"),
        "66 - L": ("centro_cultural_limonero", "CC Limonero"),
        "64 - G": ("casa_gatica", "Casa Gática"),
        "65 - G": ("casa_gatica", "Casa Gática"),
    }

    def ub_por_circuito_c5(circ):
        c_int = int(circ) if circ else 0
        if c_int in (60, 62):
            return "casa_cultural_los_dandys_de_boedo", "Los Dandys de Boedo"
        if c_int in (61, 67):
            return "leales_de_corazon", "UB Leales de Corazón"
        if c_int == 66:
            return "centro_cultural_limonero", "CC Limonero"
        return "comuna5", "comuna5"

    def parsear_hoja_padron_c5(ws, fecha_dt, stage_rank, default_ub_tuple=None, usar_mapa_dni=False, registrar_mapa_v2=False):
        fila_hdr = next(ws.iter_rows(min_row=1, max_row=1, max_col=32, values_only=True), ())
        hdrs = {c: norm_ascii(val) for c, val in enumerate(fila_hdr, start=1) if val is not None}
        # Localizar columnas clave dinámicamente
        col_org = next((c for c, h in hdrs.items() if "ORGANIZACION" in h), None)
        col_k = next((c for c, h in hdrs.items() if h == "K"), None)
        col_timb = next((c for c, h in hdrs.items() if h in ("TIMBREO", "VIVIENDA")), None)
        if col_timb is None and col_k:
            col_timb = col_k + 1  # ej hoja '62 - D' cuyo encabezado es ' '
        col_carnet = next((c for c, h in hdrs.items() if h == "CARNET"), None)
        col_est_carnet = next((c for c, h in hdrs.items() if h == "ESTADO CARNET"), None)
        col_cel = next((c for c, h in hdrs.items() if h == "CELULAR"), None)
        col_mail = next((c for c, h in hdrs.items() if h == "MAIL"), None)
        col_votar = next((c for c, h in hdrs.items() if "VOTAR" in h), None)
        col_obs = next((c for c, h in hdrs.items() if h == "OBSERVACIONES"), None)
        col_gatica1 = next((c for c, h in hdrs.items() if "COMENTARIO GATICA" in h), None)
        col_gatica2 = next((c for c, h in hdrs.items() if "COMPANERO" in h), None)
        col_punt = next((c for c, h in hdrs.items() if h == "PUNTEADO"), None)

        for r_i, row in iter_filas(ws, min_row=2, max_col=32):
            if row[8] is None and row[4] is None:
                continue
            if registrar_mapa_v2 and default_ub_tuple and row[8] is not None:
                dc_map = limpiar_dni(row[8])
                if dc_map and dc_map not in c5_ub_por_dni:
                    c5_ub_por_dni[dc_map] = default_ub_tuple

            af = buscador.buscar(5, dni_raw=row[8], apellido=row[4], nombre=row[5], domicilio=row[17], circuito=row[3])
            if not af:
                continue

            def gv(c_idx):
                if c_idx and c_idx <= len(row):
                    return limpiar_str(row[c_idx - 1])
                return ""

            v_org = gv(col_org)
            v_k = gv(col_k)
            v_timb = gv(col_timb)
            v_carnet = gv(col_carnet)
            v_est_c = gv(col_est_carnet)
            v_cel = gv(col_cel)
            v_mail = gv(col_mail)
            v_votar = gv(col_votar)
            v_obs = gv(col_obs)
            v_g1 = gv(col_gatica1)
            v_g2 = gv(col_gatica2)
            v_punt = gv(col_punt)

            # Reparar desfasaje de 1 columna en hojas combinadas '64' y '59' de 13.07.26
            if norm_ascii(v_org) in ("CFK MK", "AK", "CFK PERO") or norm_ascii(v_k) in ("CONTACTADO", "SE MUDO", "NO ATENDIO DEJAMOS CARTA"):
                # En hoja '64' se pegaron filas de '64 - G' desplazadas 1 col a la izquierda
                v_org_fixed = gv(col_org - 1) if col_org and norm_ascii(gv(col_org - 1)) not in ("", "CIUDAD DE BUENOS AIRES") and not gv(col_org - 1).startswith("CP:") else ""
                v_k_fixed = v_org
                v_timb_fixed = v_k
                v_carnet_fixed = v_timb
                v_cel_fixed = v_carnet
                v_mail_fixed = gv(col_carnet + 1) if col_carnet else ""
                v_g1 = gv(col_carnet + 2) if col_carnet else ""
                v_g2 = v_votar
                v_votar = ""
                v_org, v_k, v_timb, v_carnet, v_cel, v_mail = v_org_fixed, v_k_fixed, v_timb_fixed, v_carnet_fixed, v_cel_fixed, v_mail_fixed

            if v_est_c and re.sub(r"\D", "", re.sub(r"\.0$", "", v_est_c)).isdigit() and len(re.sub(r"\D", "", re.sub(r"\.0$", "", v_est_c))) >= 8:
                # En hoja '59' de 13.07.26 el celular de '59 - M' cayó en col 24 (ESTADO CARNET)
                if not v_cel:
                    v_cel = v_est_c
                v_est_c = ""

            # Capturar cualquier nota suelta en columnas extra al final (ej: col 25 en '66' o col 29 en '65')
            notas_extra = []
            if v_votar:
                if "MILITANTE" in norm_ascii(v_votar) or "ALIADO" in norm_ascii(v_votar):
                    v_g2 = v_votar
                elif any(w in norm_ascii(v_votar) for w in ("TORRES", "DOMICILIO", "MADRE", "SUMARSE")):
                    v_g1 = v_votar
                else:
                    notas_extra.append(f"¿Iría a votar?: {v_votar}")
            for extra_c in range((col_mail or 24) + 1, min(len(row), 32) + 1):
                if extra_c in (col_votar, col_obs, col_gatica1, col_gatica2):
                    continue
                ev = gv(extra_c)
                if ev and not ev.startswith("CIUDAD DE BUENOS") and not ev.startswith("CP:"):
                    notas_extra.append(ev)
            if v_g1:
                notas_extra.append(v_g1)
            if v_g2:
                notas_extra.append(v_g2)

            # IMPORTANTE: Ignorar filas del padrón que NO tienen ningún dato de relevamiento cargado
            if not any([v_timb, v_carnet, v_est_c, v_cel, v_mail, v_obs, v_org, v_k, notas_extra]):
                continue

            # Determinar UB que cargó
            d_clean = limpiar_dni(af.dni)
            if "GATICA" in norm_ascii(v_g2) or "GATICA" in norm_ascii(v_obs):
                uname, qc = "casa_gatica", "Casa Gática"
            elif "LIMONERO" in norm_ascii(v_g2) or "LIMONERO" in norm_ascii(v_obs):
                uname, qc = "centro_cultural_limonero", "CC Limonero"
            elif "UB CFK" in norm_ascii(v_obs):
                uname, qc = "cfk", "UB CFK"
            elif usar_mapa_dni and d_clean in c5_ub_por_dni:
                uname, qc = c5_ub_por_dni[d_clean]
            elif default_ub_tuple:
                uname, qc = default_ub_tuple
            else:
                uname, qc = ub_por_circuito_c5(af.circuito)

            if default_ub_tuple and default_ub_tuple[0] != "comuna5":
                c5_ub_por_dni[d_clean] = default_ub_tuple

            # Si no hay texto en Timbreo pero sí entregaron/pidieron carnet o es militante conocido
            res_dir = v_timb
            if not res_dir:
                if v_carnet or v_cel or v_mail or v_k in ("CFK/MK", "AK", "CFK, PERO...") or v_org or v_g2:
                    res_dir = "Contactado"

            registros.append(estandarizar_seguimiento(
                af, uname, uid(uname), fecha_dt, stage_rank,
                quien_cargo_raw=qc, resultado_directo=res_dir,
                carnet_quiere_raw=v_carnet, org_raw=v_org, k_raw=v_k,
                tel_raw=v_cel, mail_raw=v_mail, obs_extra_raw=v_obs,
                punteado_raw=v_punt, notas_adicionales=notas_extra,
            ))

    # Primero leer V2 (Stage 2: 02/06/2026) para poblar c5_ub_por_dni con precisión por pestaña!
    wb_v2, f_v2 = abrir_wb("Comuna 5/Actualización - 2_06_26/C5 consolidado V2.xlsx")
    for sname, ub_tup in v2_suffix_map.items():
        if sname in wb_v2.sheetnames:
            ws_s = wb_v2[sname]
            parsear_hoja_padron_c5(ws_s, datetime(2026, 6, 2), 2.0, default_ub_tuple=ub_tup, registrar_mapa_v2=True)

    # V2 Hoja 'Rta formulario'
    ws_rta = wb_v2["Rta formulario"]
    for r_i, row in iter_filas(ws_rta, min_row=2, max_col=24):
        if not any(row[:12]):
            continue
        af = buscador.buscar(5, dni_raw=row[2], nombre_completo=row[1], domicilio=row[4])
        if not af:
            omitidos.append(("C5 V2 Rta formulario", r_i, row[1], row[2]))
            continue
        dc = limpiar_dni(af.dni)
        uname, qc = c5_ub_por_dni.get(dc, ub_por_circuito_c5(af.circuito))
        dt = parsear_fecha_segura(row[0], datetime(2026, 5, 15))
        notas = armar_notas_formulario(row[13], row[14], row[15], row[16], row[17], row[18], row[19])
        registros.append(estandarizar_seguimiento(
            af, uname, uid(uname), dt, 2.1,
            quien_cargo_raw=qc, se_logro_raw=row[7], recepcion_raw=row[8],
            obs_contacto_raw=row[9], motivo_no_raw=row[10],
            carnet_tiene_raw=row[11], carnet_quiere_raw=row[12],
            tel_raw=row[5], mail_raw=row[6], obs_extra_raw=row[20],
            notas_adicionales=notas,
        ))
    wb_v2.close()
    f_v2.close()

    # Stage 1 C5 (18/04/2026)
    wb_s1, f_s1 = abrir_wb("Comuna 5/Primera etapa/C5 - CONSOLIDADO (1).xlsx")
    parsear_hoja_padron_c5(wb_s1["58-62"], datetime(2026, 4, 18), 1.0, usar_mapa_dni=True)
    parsear_hoja_padron_c5(wb_s1["58BIS"], datetime(2026, 4, 18), 1.0, default_ub_tuple=("tita_merello", "UB Tita Merello"))
    parsear_hoja_padron_c5(wb_s1["64-66"], datetime(2026, 4, 18), 1.0, usar_mapa_dni=True)
    parsear_hoja_padron_c5(wb_s1["67"], datetime(2026, 4, 18), 1.0, default_ub_tuple=("leales_de_corazon", "UB Leales de Corazón"))
    wb_s1.close()
    f_s1.close()

    # Stage 3 C5 (13/07/2026)
    wb_s3, f_s3 = abrir_wb("Comuna 5/Actualización 13.07.26/C5 13.07.26.xlsx")
    parsear_hoja_padron_c5(wb_s3["58 "], datetime(2026, 7, 13), 3.0, default_ub_tuple=("cfk", "UB CFK"), usar_mapa_dni=True)
    parsear_hoja_padron_c5(wb_s3["59"], datetime(2026, 7, 13), 3.0, default_ub_tuple=("tita_merello", "UB Tita Merello"))
    parsear_hoja_padron_c5(wb_s3["64"], datetime(2026, 7, 13), 3.0, default_ub_tuple=("centro_cultural_limonero", "CC Limonero"), usar_mapa_dni=True)
    parsear_hoja_padron_c5(wb_s3["65"], datetime(2026, 7, 13), 3.0, default_ub_tuple=("centro_cultural_limonero", "CC Limonero"), usar_mapa_dni=True)
    parsear_hoja_padron_c5(wb_s3["66"], datetime(2026, 7, 13), 3.0, default_ub_tuple=("centro_cultural_limonero", "CC Limonero"))

    # Hojas '60' y '62' (formato app Dandys de Boedo)
    for s_dandys in ("60", "62"):
        ws_d = wb_s3[s_dandys]
        for r_i, row in iter_filas(ws_d, min_row=2, max_col=18):
            if not any(row[:15]):
                continue
            af = buscador.buscar(5, dni_raw=row[5], apellido=row[3], nombre=row[4], domicilio=row[7], circuito=row[2])
            if not af:
                omitidos.append((f"C5 Jul {s_dandys}", r_i, f"{row[3]} {row[4]}", row[5]))
                continue
            dt = parsear_fecha_segura(row[11], datetime(2026, 7, 13))
            qc = limpiar_str(row[13]) or "Los Dandys de Boedo"
            registros.append(estandarizar_seguimiento(
                af, "casa_cultural_los_dandys_de_boedo", uid("casa_cultural_los_dandys_de_boedo"),
                dt, 3.0, quien_cargo_raw=qc, resultado_directo=limpiar_str(row[12]),
                carnet_quiere_raw=row[10], org_raw=row[9], tel_raw=row[8], obs_extra_raw=row[14],
            ))

    # Hoja '61' (formulario Leales de Corazón sin columna Marca temporal)
    ws_61 = wb_s3["61"]
    for r_i, row in iter_filas(ws_61, min_row=2, max_col=24):
        if not any(row[:12]):
            continue
        af = buscador.buscar(5, dni_raw=row[1], nombre_completo=row[0], domicilio=row[3])
        if not af:
            omitidos.append(("C5 Jul 61", r_i, row[0], row[1]))
            continue
        notas = armar_notas_formulario(row[12], row[13], row[14], row[15], row[16], row[17], row[18])
        registros.append(estandarizar_seguimiento(
            af, "leales_de_corazon", uid("leales_de_corazon"), datetime(2026, 7, 13), 3.0,
            quien_cargo_raw="UB Leales de Corazón", se_logro_raw=row[6], recepcion_raw=row[7],
            obs_contacto_raw=row[8], motivo_no_raw=row[9],
            carnet_tiene_raw=row[10], carnet_quiere_raw=row[11],
            tel_raw=row[4], mail_raw=row[5], obs_extra_raw=row[19],
            notas_adicionales=notas,
        ))
    wb_s3.close()
    f_s3.close()

    # Stage 4 C5 (Noviembre 2026: padron_relevamiento comuna 5.xlsx)
    wb_s4, f_s4 = abrir_wb("Comuna 5/padron_relevamiento comuna 5.xlsx")
    ws_s4 = wb_s4["Padrón"]
    for r_i, row in iter_filas(ws_s4, min_row=2, max_col=19):
        if not any(row[10:19]):
            continue
        af = buscador.buscar(5, dni_raw=row[5], apellido=row[3], nombre=row[4], domicilio=row[9], circuito=row[2])
        if not af:
            omitidos.append(("C5 padron_relevamiento", r_i, f"{row[3]} {row[4]}", row[5]))
            continue
        qc_raw = limpiar_str(row[17])
        qc_n = norm_ascii(qc_raw)
        if "DANDYS" in qc_n:
            uname, qc = "casa_cultural_los_dandys_de_boedo", qc_raw or "Los Dandys de Boedo"
        elif "LEALES" in qc_n:
            uname, qc = "leales_de_corazon", qc_raw or "UB Leales de Corazón"
        elif "CFK" in qc_n:
            uname, qc = "cfk", qc_raw or "UB CFK"
        elif "GATICA" in qc_n and "LIMO" not in qc_n:
            uname, qc = "casa_gatica", qc_raw or "Casa Gática"
        elif "LIMO" in qc_n:
            uname, qc = "centro_cultural_limonero", qc_raw or "CC Limonero"
        elif "MERELLO" in qc_n:
            uname, qc = "tita_merello", qc_raw or "UB Tita Merello"
        else:
            uname, qc = c5_ub_por_dni.get(limpiar_dni(af.dni), ub_por_circuito_c5(af.circuito))
            if qc_raw:
                qc = qc_raw

        dt = parsear_fecha_segura(row[15], datetime(2026, 11, 16))
        tel_comb = " / ".join(filter(None, [limpiar_str(row[10]), limpiar_str(row[11])]))
        registros.append(estandarizar_seguimiento(
            af, uname, uid(uname), dt, 4.0,
            quien_cargo_raw=qc,
            resultado_directo=limpiar_str(row[16]),
            carnet_quiere_raw=row[14],
            org_raw=row[13],
            tel_raw=tel_comb,
            mail_raw=row[12],
            obs_extra_raw=row[18],
        ))
    wb_s4.close()
    f_s4.close()

    # --------------------------------------------------------------------------
    # COMUNA 6
    # --------------------------------------------------------------------------
    wb, f = abrir_wb("Comuna 6/COMUNA 6.xlsx")
    ws = wb.worksheets[0]
    for r_i, row in iter_filas(ws, min_row=2, max_col=10):
        if not any(row[:5]):
            continue
        af = buscador.buscar(6, nombre_completo=row[1], domicilio=row[2])
        if not af:
            omitidos.append(("C6 COMUNA 6.xlsx", r_i, row[1], row[2]))
            continue
        dt = parsear_fecha_segura(row[0], datetime(2025, 1, 4))
        res_t = limpiar_str(row[3])
        se_log = "SI" if res_t and norm_ascii(res_t) != "NO ESTABA" else "NO"
        registros.append(estandarizar_seguimiento(
            af, "comuna6", uid("comuna6"), dt, 1.0,
            quien_cargo_raw="comuna6", se_logro_raw=se_log,
            obs_contacto_raw=res_t if se_log == "SI" else "",
            obs_extra_raw=row[4], resultado_directo=res_t if se_log == "NO" else "",
        ))
    wb.close()
    f.close()

    # --------------------------------------------------------------------------
    # COMUNA 7
    # --------------------------------------------------------------------------
    def resolver_ub_c7(ub_col, email_col, obs_txt=""):
        u_n = norm_ascii(ub_col)
        e_l = limpiar_str(email_col).lower()
        o_n = norm_ascii(obs_txt)
        if any(w in u_n for w in ("GLORIOSA", "HLORIOSA", "GLORKOSA", "GLORISA")) or e_l in ("andradejuli15@gmail.com", "dariotankemaceiras@gmail.com"):
            return "la_gloriosa_jp", limpiar_str(email_col) or "UB La Gloriosa JP"
        if "EVA DUARTE" in u_n or e_l == "palomadiciervo@gmail.com":
            return "eva_duarte", limpiar_str(email_col) or "UB Eva Duarte"
        if "NOMEOLVIDES" in u_n or e_l == "xicarortiz@gmail.com":
            return "nomeolvides", limpiar_str(email_col) or "UB Nomeolvides"
        if "VALLESE" in o_n:
            return "felipe_vallese", "UB Felipe Vallese"
        return "comuna7", limpiar_str(email_col) or "comuna7"

    # C7 1ra carga
    wb, f = abrir_wb("Comuna 7/C7 Formulario de Contacto a Afiliados – PJ CABA (respuestas) .xlsx")
    ws = wb.worksheets[0]
    for r_i, row in iter_filas(ws, min_row=2, max_col=26):
        if not any(row[:12]):
            continue
        af = buscador.buscar(7, dni_raw=row[2], nombre_completo=row[1], domicilio=row[4])
        if not af:
            omitidos.append(("C7 1ra carga", r_i, row[1], row[2]))
            continue
        uname, qc = resolver_ub_c7("", row[21], f"{row[9]} {row[10]}")
        dt = parsear_fecha_segura(row[0], datetime(2026, 5, 14))
        notas = armar_notas_formulario(row[13], row[14], row[15], row[16], row[17], row[18], row[19])
        if limpiar_str(row[22]):
            notas.append(limpiar_str(row[22]))
        registros.append(estandarizar_seguimiento(
            af, uname, uid(uname), dt, 1.0,
            quien_cargo_raw=qc, se_logro_raw=row[7], recepcion_raw=row[8],
            obs_contacto_raw=row[9], motivo_no_raw=row[10],
            carnet_tiene_raw=row[11], carnet_quiere_raw=row[12],
            tel_raw=row[5], mail_raw=row[6], obs_extra_raw=row[20],
            notas_adicionales=notas,
        ))
    wb.close()
    f.close()

    # C7 2da carga (sin fila de encabezado, datos desde fila 2; R1 vacía) y 3ra carga (con encabezado en R1)
    for fn_c7, min_r, s_rank, def_dt in [
        ("Comuna 7/C7 Formulario de Contacto a Afiliados – PJ CABA (respuestas) 2da carga.xlsx", 1, 2.0, datetime(2026, 6, 20)),
        ("Comuna 7/C7 Formulario de Contacto a Afiliados – PJ CABA (respuestas) 3er carga.xlsx", 2, 3.0, datetime(2026, 7, 6)),
        ("Comuna 7/C7 Formulario de Contacto a Afiliados – PJ CABA (respuestas).xlsx", 2, 4.0, datetime(2026, 11, 26)),
    ]:
        wb, f = abrir_wb(fn_c7)
        ws = wb.worksheets[0]
        for r_i, row in iter_filas(ws, min_row=min_r, max_col=26):
            if not any(row[:12]) or norm_ascii(row[0]) == "MARCA TEMPORAL":
                continue
            af = buscador.buscar(7, dni_raw=row[3], nombre_completo=row[2], domicilio=row[5])
            if not af:
                omitidos.append((fn_c7, r_i, row[2], row[3]))
                continue
            uname, qc = resolver_ub_c7(row[1], row[22])
            dt = parsear_fecha_segura(row[0], def_dt)
            notas = armar_notas_formulario(row[14], row[15], row[16], row[17], row[18], row[19], row[20])
            if limpiar_str(row[23]):
                notas.append(limpiar_str(row[23]))
            registros.append(estandarizar_seguimiento(
                af, uname, uid(uname), dt, s_rank,
                quien_cargo_raw=qc, se_logro_raw=row[8], recepcion_raw=row[9],
                obs_contacto_raw=row[10], motivo_no_raw=row[11],
                carnet_tiene_raw=row[12], carnet_quiere_raw=row[13],
                tel_raw=row[6], mail_raw=row[7], obs_extra_raw=row[21],
                notas_adicionales=notas,
            ))
        wb.close()
        f.close()

    # C7 PADRON FLORES X.xlsx (recorrida 23/05: solo filas coloreadas o con nota en col 21)
    wb, f = abrir_wb("Comuna 7/PADRON FLORES X.xlsx", con_estilos=True)
    ws = wb.worksheets[0]
    vacias_c7 = 0
    for r_i, row in enumerate(ws.iter_rows(min_row=3, max_col=22), start=3):
        vals = [c.value for c in row]
        if len(vals) < 10 or vals[9] is None:
            vacias_c7 += 1
            if vacias_c7 >= 80:
                break
            continue
        vacias_c7 = 0
        fills = {get_fill_rgb(c) for c in row[:21] if get_fill_rgb(c)}
        nota21 = limpiar_str(vals[20]) if len(vals) > 20 else ""
        if not fills and not nota21:
            continue  # Fila de padrón no visitada
        af = buscador.buscar(7, dni_raw=vals[9], apellido=vals[5], nombre=vals[6], domicilio=vals[18], circuito=vals[4])
        if not af:
            omitidos.append(("C7 PADRON FLORES X", r_i, f"{vals[5]} {vals[6]}", vals[9]))
            continue
        uname, qc = resolver_ub_c7("", "", nota21)
        res_dir = ""
        if "FF00FF00" in fills:
            res_dir = RES_BUENA
        elif "FFFFFF00" in fills:
            res_dir = RES_NO_CARTA if "VOLANTE" in norm_ascii(nota21) else RES_NO_NADA
        elif "FFFF0000" in fills:
            res_dir = nota21 if nota21 else RES_MALA
        registros.append(estandarizar_seguimiento(
            af, uname, uid(uname), datetime(2026, 5, 23), 1.5,
            quien_cargo_raw=qc, resultado_directo=res_dir, obs_extra_raw=nota21,
        ))
    wb.close()
    f.close()

    # --------------------------------------------------------------------------
    # COMUNA 8
    # --------------------------------------------------------------------------
    wb, f = abrir_wb("Comuna 8/Comuna 8.xlsx")
    ws = wb.worksheets[0]
    for r_i, row in iter_filas(ws, min_row=2, max_col=12):
        if not any(row[:9]):
            continue
        af = buscador.buscar(8, dni_raw=row[5], apellido=row[2], nombre=row[3], domicilio=row[7], circuito=row[1])
        if not af:
            omitidos.append(("C8 Comuna 8.xlsx", r_i, f"{row[2]} {row[3]}", row[7]))
            continue
        resp = limpiar_str(row[0])
        punt = limpiar_str(row[8])
        se_log = "SI" if "NOS ATENDIO" in norm_ascii(resp) and "NO VIVE MAS" not in norm_ascii(punt) and "NO ESTA AFILIADA" not in norm_ascii(punt) else "NO"
        registros.append(estandarizar_seguimiento(
            af, "comuna8", uid("comuna8"), datetime(2026, 6, 1), 1.0,
            quien_cargo_raw="comuna8", se_logro_raw=se_log,
            quien_atendio_raw=resp, motivo_no_raw=punt if se_log == "NO" else "",
            obs_contacto_raw=punt if se_log == "SI" else "", resultado_directo=resp if se_log == "NO" and not punt else "",
        ))
    wb.close()
    f.close()

    # --------------------------------------------------------------------------
    # COMUNA 9
    # --------------------------------------------------------------------------
    # 1ra carga C9 (sin encabezado, col 6=DNI, col 14=estado)
    wb, f = abrir_wb("Comuna 9/1ra CARGA C9 - C96.xlsx")
    ws = wb.worksheets[0]
    for r_i, row in iter_filas(ws, min_row=1, max_col=18):
        if not any(row[:14]):
            continue
        af = buscador.buscar(9, dni_raw=row[5], apellido=row[2], nombre=row[3], domicilio=row[12], circuito=row[1])
        if not af:
            omitidos.append(("C9 1ra carga", r_i, f"{row[2]} {row[3]}", row[5]))
            continue
        est14 = limpiar_str(row[13])
        est_n = norm_ascii(est14)
        se_log = "NO" if any(w in est_n for w in ("NO ESTABA", "NO SALIO NADIE", "NO VIVE", "ABANDONADA")) else "SI"
        registros.append(estandarizar_seguimiento(
            af, "comuna9", uid("comuna9"), datetime(2026, 5, 1), 1.0,
            quien_cargo_raw="comuna9", se_logro_raw=se_log,
            obs_contacto_raw=est14 if se_log == "SI" else "",
            motivo_no_raw=est14 if se_log == "NO" else "",
        ))
    wb.close()
    f.close()

    # 2da, 4ta, Carga 22/7 y 5ta carga C9
    c9_forms = [
        ("Comuna 9/2da carga C9 16_05 - C96.xlsx", 2, 2.0, datetime(2026, 5, 16), "comuna9"),
        ("Comuna 9/4ta carga C9 circ 96.xlsx", 1, 4.0, datetime(2026, 7, 11), "lealtad_ahora_y_siempre"),
        ("Comuna 9/Carga 22 7 circ 97 C9.xlsx", 1, 4.5, datetime(2026, 7, 22), "sebastian_borro"),
        ("Comuna 9/5ta carga C9.xlsx", 2, 5.0, datetime(2026, 7, 23), "comuna9"),
    ]
    for fn_c9, min_r, s_rank, def_dt, def_ub in c9_forms:
        wb, f = abrir_wb(fn_c9)
        ws = wb.worksheets[0]
        for r_i, row in iter_filas(ws, min_row=min_r, max_col=26):
            if not any(row[:12]) or norm_ascii(row[0]) == "MARCA TEMPORAL":
                continue
            af = buscador.buscar(9, dni_raw=row[2], nombre_completo=row[1], domicilio=row[4])
            if not af:
                omitidos.append((fn_c9, r_i, row[1], row[2]))
                continue
            op_col = limpiar_str(row[22])
            op_n = norm_ascii(op_col)
            if "LEALTA" in op_n:
                uname = "lealtad_ahora_y_siempre"
            elif "BORRO" in op_n or "BHORRO" in op_n:
                uname = "sebastian_borro"
            else:
                uname = def_ub
            qc = op_col or uname
            dt = parsear_fecha_segura(row[0], def_dt)
            notas = armar_notas_formulario(row[13], row[14], row[15], row[16], row[17], row[18], row[19])
            registros.append(estandarizar_seguimiento(
                af, uname, uid(uname), dt, s_rank,
                quien_cargo_raw=qc, se_logro_raw=row[7], recepcion_raw=row[8],
                obs_contacto_raw=row[9], motivo_no_raw=row[10],
                carnet_tiene_raw=row[11], carnet_quiere_raw=row[12],
                org_raw=row[20],
                vinculo_raw=row[14] if "ADHERENTE" in norm_ascii(row[14]) else "",
                tel_raw=row[5], mail_raw=row[6],
                obs_extra_raw=row[21],
                notas_adicionales=notas,
            ))
        wb.close()
        f.close()

    # --------------------------------------------------------------------------
    # COMUNA 10
    # --------------------------------------------------------------------------
    for fn_c10, s_rank, def_dt in [
        ("comuna 10/Timbreo 25.7", 1.0, datetime(2026, 7, 27)),
        ("comuna 10/Timbreo 27.7.xlsx", 2.0, datetime(2026, 7, 28)),
    ]:
        wb, f = abrir_wb(fn_c10)
        ws = wb.worksheets[0]
        for r_i, row in iter_filas(ws, min_row=2, max_col=24):
            if not any(row[:12]):
                continue
            af = buscador.buscar(10, dni_raw=row[2], nombre_completo=row[1], domicilio=row[4])
            if not af:
                omitidos.append((fn_c10, r_i, row[1], row[2]))
                continue
            dt = parsear_fecha_segura(row[0], def_dt)
            notas = armar_notas_formulario(row[13], row[14], row[15], row[16], row[17], row[18], row[19])
            registros.append(estandarizar_seguimiento(
                af, "comuna10", uid("comuna10"), dt, s_rank,
                quien_cargo_raw="comuna10", se_logro_raw=row[7], recepcion_raw=row[8],
                obs_contacto_raw=row[9], motivo_no_raw=row[10],
                carnet_tiene_raw=row[11], carnet_quiere_raw=row[12],
                tel_raw=row[5], mail_raw=row[6], obs_extra_raw=row[20],
                notas_adicionales=notas,
            ))
        wb.close()
        f.close()

    # --------------------------------------------------------------------------
    # COMUNA 11
    # --------------------------------------------------------------------------
    barrio_ub_c11 = {
        "VILLA SANTA RITA": ("no_nos_han_vencido", "UB No Nos Han Vencido"),
        "VILLA DEL PARQUE": ("lucio_leone", "UB Lucio Leone"),
        "VILLA MITRE": ("fernando_chicho_benitez", "UB Fernando Chicho Benítez"),
        "VILLA GRAL MITRE": ("fernando_chicho_benitez", "UB Fernando Chicho Benítez"),
        "VILLA DEVOTO": ("heroe_colectivo", "UB Héroe Colectivo"),
    }
    wb, f = abrir_wb("comuna 11/RESPUESTAS TIMBREO C11 17-4.xlsx")
    # Enriquecer detalle de col 6 desde pestañas barriales cuando GEN tenía 'NO' genérico
    bar_col6 = {}
    for bs in ("VILLA SANTA RITA", "VILLA MITRE", "VILLA DEL PARQUE", "VILLA DEVOTO"):
        ws_b = wb[bs]
        for _, row in iter_filas(ws_b, min_row=3, max_col=8):
            if row[0] is not None and row[5] is not None:
                bar_col6[str(row[0])] = limpiar_str(row[5])

    ws_gen = wb["RESPUESTAS GENERAL"]
    for r_i, row in iter_filas(ws_gen, min_row=2, max_col=18):
        if not any(row[:11]):
            continue
        bar_raw = limpiar_str(row[1])
        uname, qc = barrio_ub_c11.get(norm_ascii(bar_raw), ("comuna11", "comuna11"))
        af = buscador.buscar(11, nombre_completo=row[3], domicilio=row[2])
        if not af:
            omitidos.append(("C11 17-4", r_i, row[3], row[2]))
            continue
        dt = parsear_fecha_segura(row[0], datetime(2026, 4, 17))
        atendio = norm_ascii(row[4])
        atendio_af = limpiar_str(row[5])
        if norm_ascii(atendio_af) == "NO" and str(row[0]) in bar_col6:
            atendio_af = bar_col6[str(row[0])]
        at_af_n = norm_ascii(atendio_af)

        se_log = "NO"
        motivo_11 = ""
        qa_11 = ""
        if atendio == "MAL DOMICILIO":
            motivo_11 = "MAL DOMICILIO"
        elif atendio == "SI":
            if "FALLECIO" in at_af_n:
                motivo_11 = "FALLECIO"
            elif "NO HAY AFILIADO" in at_af_n or "NO VIVE MAS" in at_af_n:
                motivo_11 = "NO VIVE MAS AHI"
            elif "FAMILIAR" in at_af_n:
                se_log = "SI"
                qa_11 = "Familiar"
            elif at_af_n == "SI":
                se_log = "SI"
                qa_11 = "El titular"
            else:
                qa_11 = "Vecino o portero"
                if "BUENA" in norm_ascii(row[15]):
                    se_log = "SI"

        notas_11 = []
        op_mr = limpiar_str(row[7])
        if op_mr and norm_ascii(op_mr) not in ("SIN DATOS", "NO SABE NO SE HABLO"):
            notas_11.append(f"Opinión MR: {op_mr}")
        if limpiar_str(row[11]):
            notas_11.append(f"Atendió familiar: {limpiar_str(row[11])}")
        if limpiar_str(row[13]):
            notas_11.append(limpiar_str(row[13]))
        if limpiar_str(row[14]):
            notas_11.append(f"Vecino: {limpiar_str(row[14])}")
        if limpiar_str(row[16]):
            notas_11.append(limpiar_str(row[16]))

        tel_comb = " / ".join(filter(None, [limpiar_str(row[9]), limpiar_str(row[12])]))
        carnet_11 = limpiar_str(row[8])
        registros.append(estandarizar_seguimiento(
            af, uname, uid(uname), dt, 1.0,
            quien_cargo_raw=qc, se_logro_raw=se_log,
            recepcion_raw=row[15] if not limpiar_str(row[6]) else "",
            motivo_no_raw=motivo_11, obs_contacto_raw=row[10],
            carnet_tiene_raw="SI" if norm_ascii(carnet_11) == "TIENE" else "",
            carnet_quiere_raw="QUIERE" if norm_ascii(carnet_11) == "QUIERE" else "",
            org_raw=row[6], quien_atendio_raw=qa_11,
            tel_raw=tel_comb, notas_adicionales=notas_11,
        ))
    wb.close()
    f.close()

    # C11 17-7
    wb, f = abrir_wb("comuna 11/Respuestas Timbreo C11 17-7.xlsx")
    ws = wb.worksheets[0]
    for r_i, row in iter_filas(ws, min_row=2, max_col=26):
        if not any(row[:12]):
            continue
        af = buscador.buscar(11, dni_raw=row[3], nombre_completo=row[2], domicilio=row[5])
        if not af:
            omitidos.append(("C11 17-7", r_i, row[2], row[3]))
            continue
        obs_22 = limpiar_str(row[21])
        uname = "fernando_chicho_benitez" if "VILLA MITRE" in norm_ascii(obs_22) else "comuna11"
        qc = "UB Fernando Chicho Benítez" if uname == "fernando_chicho_benitez" else "comuna11"
        dt = parsear_fecha_segura(row[0], datetime(2026, 7, 17))
        notas = armar_notas_formulario(row[14], row[15], row[16], row[17], row[18], row[19], row[20])
        registros.append(estandarizar_seguimiento(
            af, uname, uid(uname), dt, 2.0,
            quien_cargo_raw=qc, se_logro_raw=row[8], recepcion_raw=row[9],
            obs_contacto_raw=row[10], motivo_no_raw=row[11],
            carnet_tiene_raw=row[12], carnet_quiere_raw=row[13],
            tel_raw=row[6], mail_raw=row[7], obs_extra_raw=obs_22,
            notas_adicionales=notas,
        ))
    wb.close()
    f.close()

    # --------------------------------------------------------------------------
    # COMUNA 12
    # --------------------------------------------------------------------------
    wb, f = abrir_wb("comuna 12/PJ COMUNA 12 240726.xlsx")
    for sname in wb.sheetnames:
        ws = wb[sname]
        for r_i, row in iter_filas(ws, min_row=2, max_col=25):
            if not any(row[:15]):
                continue
            af = buscador.buscar(12, dni_raw=row[5], apellido=row[2], nombre=row[3], domicilio=row[23], circuito=row[1])
            if not af:
                omitidos.append((f"C12 {sname}", r_i, f"{row[2]} {row[3]}", row[5]))
                continue
            cercania = limpiar_str(row[12])
            obs12 = limpiar_str(row[11])
            obs20 = limpiar_str(row[19])
            comb_ub = norm_ascii(f"{cercania} {obs12} {obs20}")
            if "WALSH" in comb_ub:
                uname, qc = "rodolfo_walsh", "UB Rodolfo Walsh (C12)"
            elif "LEGADO" in comb_ub or "LC VU" in comb_ub:
                uname, qc = "el_legado_de_nestor", "UB El Legado de Néstor"
            else:
                uname, qc = "comuna12", "comuna12"

            se_log = limpiar_str(row[17])
            motivo21 = limpiar_str(row[20])
            if not se_log and not motivo21:
                # Filas curadas de adherentes/militantes relevados por la UB en padrón C12
                se_log = "SI"
            carnet15 = norm_ascii(row[14])
            votaria = limpiar_str(row[13])
            notas12 = armar_notas_formulario("", "", "", "", "", row[21], row[22])
            if votaria and norm_ascii(votaria) not in ("NS NC", ""):
                notas12.append(f"¿Vendría a votarnos?: {votaria}")
            registros.append(estandarizar_seguimiento(
                af, uname, uid(uname), datetime(2026, 7, 24), 1.0,
                quien_cargo_raw=qc, se_logro_raw=se_log, recepcion_raw=row[18],
                obs_contacto_raw=obs20, motivo_no_raw=motivo21,
                carnet_tiene_raw="SI" if carnet15 == "TIENE" else "",
                carnet_quiere_raw=row[14] if carnet15 != "TIENE" else "",
                org_raw=cercania if norm_ascii(cercania) not in ("LEGADO VILLA URQUIZA", "WALSH VILLA PUEYRREDON", "SIN DATOS") else "",
                certificador_raw=row[10], tel_raw=row[15], mail_raw=row[16],
                obs_extra_raw=obs12, notas_adicionales=notas12,
            ))
    wb.close()
    f.close()

    # --------------------------------------------------------------------------
    # COMUNA 13
    # --------------------------------------------------------------------------
    for fn_c13, s_rank_c13, def_dt_c13 in [
        ("Comuna 13/Comuna 13  Formulario de Contacto a Afiliados – PJ CABA (Respuestas).xlsx", 1.0, datetime(2026, 7, 17)),
        ("Comuna 13/Comuna 13 Formulario de Contacto a Afiliados – PJ CABA (Respuestas) 11-2026.xlsx", 2.0, datetime(2026, 11, 26)),
    ]:
        wb, f = abrir_wb(fn_c13)
        ws = wb.worksheets[0]
        for r_i, row in iter_filas(ws, min_row=2, max_col=26):
            if not any(row[:12]):
                continue
            af = buscador.buscar(13, dni_raw=row[2], nombre_completo=row[1], domicilio=row[4], circuito=row[21])
            if not af:
                omitidos.append(("C13", r_i, row[1], row[2]))
                continue
            cargado_por = limpiar_str(row[23]) or limpiar_str(row[22])
            cp_n = norm_ascii(cargado_por)
            if "NESTOR SIEMPRE" in cp_n:
                uname = "nestor_siempre"
            elif "MANUELA SAENZ" in cp_n:
                uname = "manuela_saenz"
            elif "GRITO DE CORAZON" in cp_n:
                uname = "un_grito_de_corazon"
            else:
                uname = "comuna13"
            dt = parsear_fecha_segura(row[0], def_dt_c13)
            notas = armar_notas_formulario(row[13], row[14], row[15], row[16], row[17], row[18], row[19])
            registros.append(estandarizar_seguimiento(
                af, uname, uid(uname), dt, s_rank_c13,
                quien_cargo_raw=cargado_por or uname, se_logro_raw=row[7], recepcion_raw=row[8],
                obs_contacto_raw=row[9], motivo_no_raw=row[10],
                carnet_tiene_raw=row[11], carnet_quiere_raw=row[12],
                tel_raw=row[5], mail_raw=row[6], obs_extra_raw=row[20],
                notas_adicionales=notas,
            ))
        wb.close()
        f.close()

    # --------------------------------------------------------------------------
    # COMUNA 14
    # --------------------------------------------------------------------------
    wb, f = abrir_wb("Comuna 14/Formulario de Contacto a Afiliados – PJ CABA (Respuestas).xlsx")
    ws = wb.worksheets[0]
    for r_i, row in iter_filas(ws, min_row=2, max_col=25):
        if not any(row[:12]):
            continue
        af = buscador.buscar(14, dni_raw=row[2], nombre_completo=row[1], domicilio=row[4], circuito=row[21])
        if not af:
            omitidos.append(("C14", r_i, row[1], row[2]))
            continue
        dt = parsear_fecha_segura(row[0], datetime(2026, 5, 18))
        notas = armar_notas_formulario(row[13], row[14], row[15], row[16], row[17], row[18], row[19])
        registros.append(estandarizar_seguimiento(
            af, "comuna14", uid("comuna14"), dt, 1.0,
            quien_cargo_raw="comuna14", se_logro_raw=row[7], recepcion_raw=row[8],
            obs_contacto_raw=row[9], motivo_no_raw=row[10],
            carnet_tiene_raw=row[11], carnet_quiere_raw=row[12],
            tel_raw=row[5], mail_raw=row[6], obs_extra_raw=row[20],
            notas_adicionales=notas,
        ))
    wb.close()
    f.close()

    # --------------------------------------------------------------------------
    # COMUNA 15
    # --------------------------------------------------------------------------
    wb, f = abrir_wb("Comuna 15/Padrón PJ 2026 - versión junio.xlsx", con_estilos=True)
    for sname, min_r, s_rank in [
        ("Padrón actualizado junio 2026", 6, 2.0),
        ("Nuevas incorporaciones", 2, 1.0),
    ]:
        ws = wb[sname]
        vacias_c15 = 0
        for r_i, row in enumerate(ws.iter_rows(min_row=min_r, max_col=22), start=min_r):
            if len(row) < 9 or row[8].value is None:
                vacias_c15 += 1
                if vacias_c15 >= 80:
                    break
                continue
            vacias_c15 = 0
            fills = {get_fill_rgb(c) for c in row[:20] if get_fill_rgb(c)}
            c19 = limpiar_str(row[18].value) if len(row) > 18 else ""
            c20 = limpiar_str(row[19].value) if len(row) > 19 else ""
            dom_str = limpiar_str(row[17].value) if len(row) > 17 else ""

            # Descartar ruido en filas no coloreadas (ej: domicilio copiado en col 20 o '<')
            if c20 and (norm_ascii(c20) == norm_ascii(dom_str) or c20 == "<"):
                c20 = ""

            c19_custom = c19 if norm_ascii(c19) not in ("", "SIN DATO", "LC ALIADOS", "NEP ALIADOS") else ""
            color_visita = fills & {"FF00FF00", "FFFFFF00", "FFFF0000"}

            if not color_visita and not c19_custom and not c20:
                continue  # Fila de padrón sin visita

            af = buscador.buscar(15, dni_raw=row[8].value, apellido=row[4].value, nombre=row[5].value, domicilio=dom_str, circuito=row[3].value)
            if not af:
                omitidos.append((f"C15 {sname}", r_i, f"{row[4].value} {row[5].value}", row[8].value))
                continue

            comb_15 = norm_ascii(f"{c19_custom} {c20}")
            if "LUCHE Y VUELVE" in comb_15:
                uname, qc = "luche_y_vuelve", "UB Luche y Vuelve"
            elif "FONTOVA" in comb_15:
                uname, qc = "negro_fontova", "UB Negro Fontova"
            elif re.search(r"\bISLA\b", comb_15):
                uname, qc = "primero_la_patria", "UB Primero la Patria (La Isla)"
            elif "FISCAL SALVO" in comb_15 or "JUAN SALVO" in comb_15:
                uname, qc = "juan_salvo", "UB Juan Salvo"
            elif "MADRES" in comb_15:
                uname, qc = "madres_de_la_plaza", "UB Madres de la Plaza"
            else:
                uname = "comuna15"
                if re.search(r"\bMACA\b|\bM ACA\b", comb_15):
                    qc = "Maca"
                elif re.search(r"\bGASTON\b", comb_15):
                    qc = "Gastón"
                else:
                    qc = "comuna15"

            # Determinar resultado base según color de referencia + comentarios
            res_dir = ""
            notas_15 = []
            if "FF00FF00" in color_visita and "FFFF0000" not in color_visita:
                if "NO ESTA" in comb_15 and "CARTA" in comb_15:
                    res_dir = RES_NO_CARTA
                elif "SE MUDO" in comb_15 or "NO VIVE" in comb_15:
                    res_dir = RES_MUDO
                else:
                    res_dir = RES_BUENA
            elif "FFFFFF00" in color_visita and "FF00FF00" not in color_visita and "FFFF0000" not in color_visita:
                if any(w in comb_15 for w in ("CARTA", "VOLANTE")):
                    res_dir = RES_NO_CARTA
                elif any(w in comb_15 for w in ("INTERNADO", "CRISTINA SI")):
                    res_dir = RES_BUENA
                else:
                    res_dir = RES_NO_NADA
            elif "FFFF0000" in color_visita:
                if "NOS VOTA" in comb_15:
                    res_dir = RES_BUENA
                elif not c19_custom and not c20:
                    res_dir = RES_MALA
                    notas_15.append("Marcado en rojo en padrón C15 (antikirchnerista / se mudó / falleció / no le interesa)")
            elif not color_visita and c20:
                res_dir = RES_BUENA

            # Limpiar etiquetas cortas de operador en observación si era solo 'maca' / 'ttt'
            obs_20_clean = c20 if norm_ascii(c20) not in ("MACA", "M ACA", "TTT") else ""

            registros.append(estandarizar_seguimiento(
                af, uname, uid(uname), datetime(2026, 6, 15), s_rank,
                quien_cargo_raw=qc, resultado_directo=res_dir,
                obs_contacto_raw=c19_custom, obs_extra_raw=obs_20_clean,
                k_raw="CFK/MK" if ("FF00FF00" in color_visita and "LC ALIADOS" in norm_ascii(c19)) else "",
                punteado_raw=c19 if not c19_custom else "",
                notas_adicionales=notas_15,
            ))
    wb.close()
    f.close()

    return registros, omitidos


# ==============================================================================
# 7. DEDUPLICACIÓN POR PERSONA CONSERVANDO LA VERSIÓN MÁS NUEVA
# ==============================================================================
def deduplicar_por_persona(registros: list) -> list:
    por_afiliado = defaultdict(list)
    for r in registros:
        por_afiliado[r["afiliado_id"]].append(r)

    consolidados = []
    for af_id, lista in por_afiliado.items():
        if len(lista) == 1:
            item = dict(lista[0])
            item["fecha"] = item["fecha"].strftime("%Y-%m-%d")
            item.pop("_stage_rank", None)
            item.pop("_es_basica", None)
            consolidados.append(item)
            continue

        # Ordenar de más antiguo a más nuevo: (fecha, _stage_rank, tiene_datos_ricos)
        def clave_orden(x):
            riqueza = sum(1 for k in ("telefono", "mail", "estado_carnet", "organizacion", "observaciones") if x.get(k))
            return (x["fecha"], x["_stage_rank"], 1 if x["_es_basica"] else 0, riqueza)

        ordenados = sorted(lista, key=clave_orden)
        mas_nuevo = dict(ordenados[-1])

        # Fecha del contacto anterior (si hubo uno previo en distinta fecha)
        fechas_previas = [
            prev["fecha"].strftime("%Y-%m-%d")
            for prev in ordenados[:-1]
            if prev["fecha"].date() < mas_nuevo["fecha"].date()
        ]
        if fechas_previas:
            mas_nuevo["ultimo_contacto"] = fechas_previas[-1]

        # Enriquecer campos faltantes en la última carga que sí estaban en una carga previa
        # (ej: UB específica, teléfono, mail, carnet entregado, certificador)
        for prev in reversed(ordenados[:-1]):
            if not mas_nuevo["_es_basica"] and prev["_es_basica"]:
                mas_nuevo["usuario que carga"] = prev["usuario que carga"]
                mas_nuevo["usuario_id"] = prev["usuario_id"]
                mas_nuevo["_es_basica"] = True
                if mas_nuevo["quien_cargo"].startswith("comuna"):
                    mas_nuevo["quien_cargo"] = prev["quien_cargo"]
            for campo in ("telefono", "telefono_alt", "mail", "estado_carnet", "organizacion", "vinculo", "referencia_gremial", "certificador_afiliacion"):
                if not mas_nuevo.get(campo) and prev.get(campo):
                    mas_nuevo[campo] = prev[campo]

        mas_nuevo["fecha"] = mas_nuevo["fecha"].strftime("%Y-%m-%d")
        mas_nuevo.pop("_stage_rank", None)
        mas_nuevo.pop("_es_basica", None)
        consolidados.append(mas_nuevo)

    consolidados.sort(key=lambda x: (x["usuario_id"], x["afiliado_id"]))
    return consolidados


def main():
    db = SessionLocal()
    try:
        usuarios_map = {u.usuario.strip(): u.id for u in db.query(models.User).all()}
        print("🔍 Indexando padrón de afiliados desde la base de datos...")
        buscador = BuscadorPadron(db)

        print("📂 Procesando todos los archivos Excel en 'seguimientos/'...")
        registros, omitidos = procesar_todos_los_excels(db, buscador, usuarios_map)
        print(f"   -> Registros extraídos antes de deduplicar: {len(registros)}")
        print(f"   -> Filas sin afiliado en padrón actual: {len(omitidos)}")
        for om in omitidos[:20]:
            print(f"      [Sin match padrón] {om}")

        consolidados = deduplicar_por_persona(registros)
        print(f"✅ Total de seguimientos únicos (versión más nueva por persona): {len(consolidados)}")

        columnas_orden = [
            "afiliado_id",
            "dni",
            "usuario_id",
            "usuario que carga",
            "fecha",
            "ultimo_contacto",
            "quien_cargo",
            "resultado_contacto",
            "estado_carnet",
            "organizacion",
            "vinculo",
            "referencia_gremial",
            "quien_atendio",
            "certificador_afiliacion",
            "requiere_seguimiento",
            "telefono",
            "telefono_alt",
            "mail",
            "observaciones",
        ]
        df = pd.DataFrame(consolidados)[columnas_orden]
        df.to_excel(OUTPUT_EXCEL, index=False)
        print(f"💾 Archivo Excel consolidado guardado en: {OUTPUT_EXCEL}")

        print("\n📊 Resumen por resultado_contacto:")
        print(df["resultado_contacto"].value_counts(dropna=False).to_string())
        print("\n📊 Top 25 'usuario que carga':")
        print(df["usuario que carga"].value_counts(dropna=False).head(25).to_string())
        print("\n📊 Campos completados:")
        for col in columnas_orden:
            print(f"   {col:25s}: {df[col].notna().sum():5d} / {len(df)}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
