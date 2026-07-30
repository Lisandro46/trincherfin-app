"""
TrincherFin — API de finanzas personales (FastAPI + PostgreSQL)

La usa:
  - El bot de Telegram (carga manual desde el cel).
  - El mailbot, para cargar automáticamente lo detectado en los mails (POST /tx).

Auth: X-API-Key para servicios internos o cookie HttpOnly para el panel web.
"""
from __future__ import annotations

import asyncio
import base64
import binascii
import hmac
import json
import logging
import os
import re
import secrets
import time
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Literal, Optional
from uuid import UUID
from zoneinfo import ZoneInfo

import asyncpg
from fastapi import Cookie, FastAPI, Depends, Header, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    condecimal,
    field_validator,
    model_validator,
)

if __package__:
    from .migrations import (
        assert_database_current,
        database_connect_kwargs,
        default_migrations_directory,
        discover_migrations,
    )
else:  # La imagen Docker copia ambos módulos directamente en /app.
    from migrations import (
        assert_database_current,
        database_connect_kwargs,
        default_migrations_directory,
        discover_migrations,
    )


if __package__:
    from .pulse import (
        PulseSourceError,
        fetch_bond_board,
        fetch_bond_history,
        fetch_credit_snapshot,
        fetch_dollar_history_board,
        fetch_dollar_rates,
        fetch_pulse,
    )
else:
    from pulse import (
        PulseSourceError,
        fetch_bond_board,
        fetch_bond_history,
        fetch_credit_snapshot,
        fetch_dollar_history_board,
        fetch_dollar_rates,
        fetch_pulse,
    )


def _required_env(name: str) -> str:
    value = os.environ.get(name)
    if value is None or not value.strip():
        raise RuntimeError(f"{name} debe estar configurada y no puede estar vacía")
    return value.strip()


API_KEY = _required_env("TRINCHERFIN_API_KEY")
API_KEY_BYTES = API_KEY.encode("utf-8")
SESSION_SECRET = _required_env("TRINCHERFIN_SESSION_SECRET")
SESSION_SECRET_BYTES = SESSION_SECRET.encode("utf-8")
if len(SESSION_SECRET_BYTES) < 32:
    raise RuntimeError("TRINCHERFIN_SESSION_SECRET debe tener al menos 32 bytes")
BCRA_PROFILE_ENCRYPTION_KEY = _required_env("BCRA_PROFILE_ENCRYPTION_KEY")
if len(BCRA_PROFILE_ENCRYPTION_KEY.encode("utf-8")) < 32:
    raise RuntimeError("BCRA_PROFILE_ENCRYPTION_KEY debe tener al menos 32 bytes")
SESSION_COOKIE_NAME = "__Secure-trincherfin_session"
SESSION_TTL_SECONDS = 30 * 24 * 60 * 60
SESSION_NONCE_BYTES = 16
BUSINESS_TZ = ZoneInfo("America/Argentina/Buenos_Aires")
DATABASE_CONNECT_KWARGS = database_connect_kwargs()
MIGRATION_CHAIN = discover_migrations(default_migrations_directory())
LOGGER = logging.getLogger("trincherfin.api")
# Orígenes permitidos para el panel web (coma-separados). Ej: "https://finanzas.example.com"
# Default vacío = sin CORS: solo tráfico same-origin (el panel detrás del mismo Caddy).
CORS_ORIGINS = [o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()]
BCRA_CACHE_TTL = timedelta(hours=24)
BCRA_FORCE_REFRESH_FLOOR = timedelta(minutes=5)

# ─── Pool de conexiones ────────────────────────────────────────────────────
_pool: Optional[asyncpg.Pool] = None


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    """No aceptar tráfico hasta verificar DB, ledger, checksums y contrato."""
    global _pool
    pool = await asyncpg.create_pool(
        **DATABASE_CONNECT_KWARGS,
        min_size=1,
        max_size=5,
        # pg_catalog primero evita que objetos de public sombreen funciones
        # internas; las tablas de la aplicación siguen resolviendo en public.
        server_settings={"search_path": "pg_catalog, public"},
    )
    try:
        async with pool.acquire() as connection:
            await assert_database_current(connection, MIGRATION_CHAIN)
    except Exception:
        await pool.close()
        raise

    _pool = pool
    try:
        yield
    finally:
        _pool = None
        await pool.close()


app = FastAPI(title="TrincherFin API", version="1.0.0", lifespan=_lifespan)

if CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        allow_methods=["*"],
        allow_headers=["*"],
    )


async def db() -> asyncpg.Pool:
    if _pool is None:
        raise HTTPException(status_code=503, detail="Base de datos no disponible")
    return _pool


# ─── Auth simple por API key ───────────────────────────────────────────────
def _new_session_token(
    *, epoch: int, now: Optional[int] = None, nonce: Optional[bytes] = None
) -> str:
    current = int(time.time()) if now is None else now
    token_nonce = secrets.token_bytes(SESSION_NONCE_BYTES) if nonce is None else nonce
    if len(token_nonce) != SESSION_NONCE_BYTES:
        raise ValueError(f"nonce debe tener {SESSION_NONCE_BYTES} bytes")
    if not 0 < epoch < 2**63:
        raise ValueError("epoch fuera de rango")
    payload = (
        (current + SESSION_TTL_SECONDS).to_bytes(8, "big")
        + epoch.to_bytes(8, "big")
        + token_nonce
    )
    signature = hmac.digest(SESSION_SECRET_BYTES, payload, "sha256")
    return base64.urlsafe_b64encode(payload + signature).rstrip(b"=").decode("ascii")


def _session_token_valid(token: object, *, epoch: int, now: Optional[int] = None) -> bool:
    """Firma válida, no vencido y emitido en el epoch vigente (revocable)."""
    if not isinstance(token, str) or not token or len(token) > 256:
        return False
    try:
        padding = "=" * (-len(token) % 4)
        raw = base64.b64decode(token + padding, altchars=b"-_", validate=True)
    except (binascii.Error, ValueError):
        return False
    expected_length = 8 + 8 + SESSION_NONCE_BYTES + 32
    if len(raw) != expected_length:
        return False
    payload, supplied_signature = raw[:-32], raw[-32:]
    expected_signature = hmac.digest(SESSION_SECRET_BYTES, payload, "sha256")
    if not hmac.compare_digest(supplied_signature, expected_signature):
        return False
    expires_at = int.from_bytes(payload[:8], "big")
    current = int(time.time()) if now is None else now
    if expires_at <= current:
        return False
    token_epoch = int.from_bytes(payload[8:16], "big")
    return token_epoch == epoch


async def _current_session_epoch(pool: Optional[asyncpg.Pool] = None) -> Optional[int]:
    """Epoch vigente desde la DB; None = fallo cerrado (ninguna sesión vale)."""
    target = pool if pool is not None else _pool
    if target is None:
        return None
    try:
        value = await target.fetchval(
            "SELECT epoch FROM session_state WHERE state_key = 'owner'"
        )
    except asyncpg.PostgresError as exc:
        LOGGER.warning("No se pudo leer session_state: %s", type(exc).__name__)
        return None
    return int(value) if value is not None else None


async def _session_valid_now(
    session_token: str, pool: Optional[asyncpg.Pool] = None
) -> bool:
    if not session_token:
        return False
    epoch = await _current_session_epoch(pool)
    if epoch is None:
        return False
    return _session_token_valid(session_token, epoch=epoch)


async def require_key(
    x_api_key: str = Header(default=""),
    session_token: str = Cookie(default="", alias=SESSION_COOKIE_NAME),
) -> None:
    key_valid = bool(x_api_key) and secrets.compare_digest(
        x_api_key.encode("utf-8"), API_KEY_BYTES
    )
    if not key_valid and not await _session_valid_now(session_token):
        raise HTTPException(status_code=401, detail="Credenciales inválidas")


# ─── Modelos ───────────────────────────────────────────────────────────────
async def require_session(
    session_token: str = Cookie(default="", alias=SESSION_COOKIE_NAME),
) -> None:
    """Protege datos personales: una API key de servicio no alcanza."""
    if not await _session_valid_now(session_token):
        raise HTTPException(status_code=401, detail="Sesión web inválida")


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SessionIn(StrictRequest):
    api_key: str = Field(..., min_length=1, max_length=4096)


class BcraProfileIn(StrictRequest):
    identification: str = Field(..., min_length=11, max_length=20)
    consent: Literal[True]

    @field_validator("identification", mode="before")
    @classmethod
    def normalize_identification(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("el CUIT, CUIL o CDI debe enviarse como texto")
        raw = value.strip()
        if re.search(r"[^0-9.\-\s]", raw):
            raise ValueError("usá solamente los 11 dígitos del CUIT, CUIL o CDI")
        digits = re.sub(r"\D", "", raw)
        if len(digits) != 11:
            raise ValueError("el CUIT, CUIL o CDI debe tener exactamente 11 dígitos")
        return digits


class TxIn(StrictRequest):
    tipo: str = Field(..., pattern="^(ingreso|gasto|transferencia)$")
    monto: condecimal(max_digits=14, decimal_places=2, gt=0)
    moneda: str = Field(default="ARS", pattern="^(ARS|USD)$")
    cuenta: str = "efectivo"
    categoria: str = "otros"
    clase: Optional[str] = Field(default=None, pattern="^(fijo|variable)$")
    descripcion: Optional[str] = None
    beneficiario: Optional[str] = None  # a quién le pagaste / de quién cobraste
    nota: Optional[str] = None          # nota libre editable
    fecha: Optional[date] = None
    cierre: Optional[date] = None       # fecha de cierre del resumen (solo tarjeta)
    origen: str = "api"
    ref_externa: Optional[str] = None  # para deduplicar cargas automáticas

    @field_validator("ref_externa")
    @classmethod
    def normalize_reference(cls, value: Optional[str]) -> Optional[str]:
        normalized = value.strip() if value is not None else ""
        return normalized or None


class PendienteIn(StrictRequest):
    beneficiario: str
    categoria: str = "otros"
    clase: Optional[str] = Field(default=None, pattern="^(fijo|variable)$")
    cuenta: str = "otro"
    moneda: str = Field(default="ARS", pattern="^(ARS|USD)$")
    descripcion: Optional[str] = None
    fecha: Optional[date] = None
    ref_externa: Optional[str] = None

    @field_validator("ref_externa")
    @classmethod
    def normalize_reference(cls, value: Optional[str]) -> Optional[str]:
        normalized = value.strip() if value is not None else ""
        return normalized or None


class MontoIn(StrictRequest):
    monto: condecimal(max_digits=14, decimal_places=2, gt=0)


class TxBatchIn(StrictRequest):
    transactions: list[TxIn] = Field(..., min_length=1, max_length=500)


class TxPatch(StrictRequest):
    descripcion: Optional[str] = None
    categoria: Optional[str] = None
    beneficiario: Optional[str] = None
    cuenta: Optional[str] = None
    clase: Optional[str] = Field(default=None, pattern="^(fijo|variable)$")
    nota: Optional[str] = None

    @field_validator("categoria", "cuenta")
    @classmethod
    def reject_null_non_nullable_fields(cls, value: Optional[str]) -> str:
        if value is None:
            raise ValueError("no puede ser null")
        return value


class BudgetItemIn(StrictRequest):
    categoria: str = Field(..., min_length=1, max_length=60)
    monto: condecimal(max_digits=14, decimal_places=2, gt=0)
    moneda: str = Field(default="ARS", pattern="^(ARS|USD)$")

    @field_validator("categoria")
    @classmethod
    def normalize_categoria(cls, value: str) -> str:
        normalized = " ".join(value.split()).lower()
        if not normalized:
            raise ValueError("la categoría no puede estar vacía")
        return normalized


class BudgetsIn(StrictRequest):
    presupuestos: list[BudgetItemIn] = Field(..., max_length=50)

    @field_validator("presupuestos")
    @classmethod
    def reject_duplicate_categories(
        cls, value: list[BudgetItemIn]
    ) -> list[BudgetItemIn]:
        seen: set[str] = set()
        for item in value:
            if item.categoria in seen:
                raise ValueError(f"categoría repetida: {item.categoria}")
            seen.add(item.categoria)
        return value


class AhorroIn(StrictRequest):
    tipo_activo: str = Field(..., pattern="^(usd|plazo_fijo|bono|fondo|otro)$")
    descripcion: str = Field(..., min_length=1, max_length=120)
    simbolo: Optional[str] = Field(default=None, max_length=20)
    moneda_aporte: str = Field(default="ARS", pattern="^(ARS|USD)$")
    monto_aporte: condecimal(max_digits=14, decimal_places=2, gt=0)
    cantidad: Optional[condecimal(max_digits=18, decimal_places=4, gt=0)] = None
    tasa: Optional[condecimal(max_digits=6, decimal_places=2, ge=0)] = None
    tasa_tipo: str = Field(default="TNA", pattern="^(TNA|TEA)$")
    valor_manual: Optional[condecimal(max_digits=14, decimal_places=2, ge=0)] = None
    fecha_aporte: Optional[date] = None
    vencimiento: Optional[date] = None

    @field_validator("simbolo")
    @classmethod
    def normalize_simbolo(cls, value: Optional[str]) -> Optional[str]:
        normalized = (value or "").strip().upper()
        if not normalized:
            return None
        if not re.fullmatch(r"[A-Z0-9]{2,20}", normalized):
            raise ValueError("símbolo inválido: usá solo letras y números")
        return normalized

    @model_validator(mode="after")
    def check_required_fields(self) -> "AhorroIn":
        if self.tipo_activo == "bono" and (not self.simbolo or self.cantidad is None):
            raise ValueError("un bono necesita símbolo y cantidad de nominales")
        if self.tipo_activo == "usd" and self.cantidad is None:
            raise ValueError("indicá cuántos dólares compraste (cantidad)")
        if self.tipo_activo == "plazo_fijo" and self.tasa is None:
            raise ValueError("un plazo fijo necesita la TNA (tasa)")
        return self


class AhorroPatch(StrictRequest):
    descripcion: Optional[str] = Field(default=None, min_length=1, max_length=120)
    cantidad: Optional[condecimal(max_digits=18, decimal_places=4, gt=0)] = None
    tasa: Optional[condecimal(max_digits=6, decimal_places=2, ge=0)] = None
    tasa_tipo: Optional[str] = Field(default=None, pattern="^(TNA|TEA)$")
    valor_manual: Optional[condecimal(max_digits=14, decimal_places=2, ge=0)] = None
    vencimiento: Optional[date] = None
    cerrado: Optional[bool] = None


class DebtIn(StrictRequest):
    descripcion: str
    total: Optional[condecimal(max_digits=14, decimal_places=2)] = None
    monto_cuota: Optional[condecimal(max_digits=14, decimal_places=2)] = None
    moneda: str = Field(default="ARS", pattern="^(ARS|USD)$")
    cuotas_total: Optional[int] = None
    cuotas_pagas: int = 0
    dia_venc: Optional[int] = Field(default=None, ge=1, le=31)
    notas: Optional[str] = None


# Los campos que el panel permite enriquecer no participan de la colisión. Una
# reingesta exacta debe seguir siendo idempotente después de recategorizar,
# corregir el comercio o agregar una nota, sin sobrescribir esos cambios.
TX_IDEMPOTENCY_FIELDS = (
    "tipo", "monto", "moneda", "fecha", "origen", "cierre",
)


class ReferenceCollision(Exception):
    def __init__(self, ref_externa: str):
        super().__init__(ref_externa)
        self.ref_externa = ref_externa


async def _business_date(conn: asyncpg.Connection) -> date:
    return await conn.fetchval(
        "SELECT (CURRENT_TIMESTAMP AT TIME ZONE 'America/Argentina/Buenos_Aires')::date"
    )


def _business_month(at: Optional[datetime] = None) -> str:
    current = at.astimezone(BUSINESS_TZ) if at is not None else datetime.now(BUSINESS_TZ)
    return current.strftime("%Y-%m")


def _expected_tx(tx: TxIn, default_date: date) -> dict:
    return {
        "tipo": tx.tipo,
        "clase": tx.clase,
        "monto": Decimal(tx.monto),
        "moneda": tx.moneda,
        "cuenta": tx.cuenta,
        "categoria": tx.categoria,
        "descripcion": tx.descripcion,
        "beneficiario": tx.beneficiario,
        "nota": tx.nota,
        "fecha": tx.fecha or default_date,
        "origen": tx.origen,
        "cierre": tx.cierre,
    }


def _tx_equivalent(row, tx: TxIn, default_date: date) -> bool:
    expected = _expected_tx(tx, default_date)
    fields = TX_IDEMPOTENCY_FIELDS
    # Si el cliente delegó la fecha al servidor, un retry posterior conserva la
    # fecha de la primera escritura en vez de transformarse en una colisión.
    if tx.fecha is None:
        fields = tuple(field for field in fields if field != "fecha")
    return all(row[field] == expected[field] for field in fields)


async def _insert_tx(conn: asyncpg.Connection, tx: TxIn, default_date: date):
    row = await conn.fetchrow(
        """
        INSERT INTO transactions
            (tipo, clase, monto, moneda, cuenta, categoria, descripcion, beneficiario, nota, fecha, origen, ref_externa, cierre)
        VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13)
        ON CONFLICT (ref_externa) DO NOTHING
        RETURNING *
        """,
        tx.tipo, tx.clase, tx.monto, tx.moneda, tx.cuenta, tx.categoria,
        tx.descripcion, tx.beneficiario, tx.nota, tx.fecha or default_date,
        tx.origen, tx.ref_externa, tx.cierre,
    )
    if row is not None:
        return "creado", row
    if not tx.ref_externa:
        raise RuntimeError("INSERT sin ref_externa no devolvió una fila")
    existing = await conn.fetchrow(
        "SELECT * FROM transactions WHERE ref_externa = $1", tx.ref_externa
    )
    if existing is not None and _tx_equivalent(existing, tx, default_date):
        return "duplicado", existing
    raise ReferenceCollision(tx.ref_externa)


def _collision_response(ref_externa: str) -> JSONResponse:
    return JSONResponse(
        status_code=409,
        content={
            "status": "colision",
            "detail": "ref_externa ya existe con contenido diferente",
            "ref_externa": ref_externa,
        },
    )


PENDING_COMPARE_FIELDS = (
    "beneficiario", "categoria", "clase", "cuenta", "moneda", "descripcion", "fecha",
)


def _pending_equivalent(row, pending: PendienteIn, default_date: date) -> bool:
    expected = {
        "beneficiario": pending.beneficiario,
        "categoria": pending.categoria,
        "clase": pending.clase,
        "cuenta": pending.cuenta,
        "moneda": pending.moneda,
        "descripcion": pending.descripcion,
        "fecha": pending.fecha or default_date,
    }
    fields = PENDING_COMPARE_FIELDS
    if pending.fecha is None:
        fields = tuple(field for field in fields if field != "fecha")
    return all(row[field] == expected[field] for field in fields)


# ─── Rutas ─────────────────────────────────────────────────────────────────
@app.get("/health")
async def health():
    pool = _pool
    if pool is None:
        return JSONResponse(
            status_code=503,
            content={"ok": False, "service": "trincherfin", "database": "unavailable"},
        )
    try:
        async with pool.acquire() as connection:
            await connection.fetchval("SELECT 1")
            await assert_database_current(connection, MIGRATION_CHAIN)
    except Exception as exc:
        LOGGER.warning("Readiness de PostgreSQL falló: %s", type(exc).__name__)
        return JSONResponse(
            status_code=503,
            content={"ok": False, "service": "trincherfin", "database": "unavailable"},
        )
    return {
        "ok": True,
        "service": "trincherfin",
        "database": "ok",
        "migration": MIGRATION_CHAIN[-1].identifier,
    }


def _session_response(content: dict) -> JSONResponse:
    response = JSONResponse(content)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/session")
async def session_status(
    session_token: str = Cookie(default="", alias=SESSION_COOKIE_NAME),
):
    return _session_response({"authenticated": await _session_valid_now(session_token)})


@app.post("/session")
async def create_session(body: SessionIn, pool: asyncpg.Pool = Depends(db)):
    if not secrets.compare_digest(body.api_key.encode("utf-8"), API_KEY_BYTES):
        raise HTTPException(
            status_code=401,
            detail="API key inválida",
            headers={"Cache-Control": "no-store"},
        )
    epoch = await _current_session_epoch(pool)
    if epoch is None:
        raise HTTPException(
            status_code=503,
            detail="Estado de sesión no disponible",
            headers={"Cache-Control": "no-store"},
        )
    response = _session_response({"authenticated": True})
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=_new_session_token(epoch=epoch),
        max_age=SESSION_TTL_SECONDS,
        path="/api",
        secure=True,
        httponly=True,
        samesite="strict",
    )
    return response


@app.delete("/session")
async def delete_session(
    session_token: str = Cookie(default="", alias=SESSION_COOKIE_NAME),
    pool: asyncpg.Pool = Depends(db),
):
    # Solo una sesión vigente puede revocar: un anónimo no puede desloguearte
    # a distancia bombardeando DELETE /session.
    if await _session_valid_now(session_token, pool):
        try:
            await pool.execute(
                "UPDATE session_state SET epoch = epoch + 1, updated_at = now() "
                "WHERE state_key = 'owner'"
            )
        except asyncpg.PostgresError as exc:
            LOGGER.error("No se pudo revocar la sesión: %s", type(exc).__name__)
            raise HTTPException(
                status_code=503,
                detail="No se pudo revocar la sesión",
                headers={"Cache-Control": "no-store"},
            ) from exc
    response = _session_response({"authenticated": False})
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/api",
        secure=True,
        httponly=True,
        samesite="strict",
    )
    return response


def _private_response(content: object, *, status_code: int = 200) -> JSONResponse:
    return JSONResponse(
        jsonable_encoder(content),
        status_code=status_code,
        headers={"Cache-Control": "no-store"},
    )


def _masked_identification(last4: object) -> str:
    return f"••-•••••-{str(last4 or '')[-4:]}"


async def _credit_profile(pool: asyncpg.Pool):
    try:
        return await pool.fetchrow(
            """
            SELECT id, identification_last4, consent_at, updated_at,
                   public.pgp_sym_decrypt(identification_ciphertext, $1) AS identification
              FROM bcra_profiles
             WHERE profile_key = 'owner'
            """,
            BCRA_PROFILE_ENCRYPTION_KEY,
        )
    except asyncpg.PostgresError as exc:
        LOGGER.error("No se pudo descifrar el perfil BCRA: %s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="El perfil BCRA no está disponible") from exc


async def _credit_snapshot(pool: asyncpg.Pool, profile_id: UUID):
    try:
        row = await pool.fetchrow(
            """
            SELECT fetched_at,
                   public.pgp_sym_decrypt(payload_ciphertext, $2) AS payload
              FROM bcra_snapshots
             WHERE profile_id = $1
            """,
            profile_id,
            BCRA_PROFILE_ENCRYPTION_KEY,
        )
    except asyncpg.PostgresError as exc:
        LOGGER.error("No se pudo descifrar la lectura BCRA: %s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="La lectura BCRA no está disponible") from exc
    if row is None:
        return None
    try:
        payload = json.loads(row["payload"])
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=503, detail="La lectura BCRA guardada es inválida") from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=503, detail="La lectura BCRA guardada es inválida")
    return {"payload": payload, "fetched_at": row["fetched_at"]}


def _credit_payload(
    profile,
    payload: dict,
    fetched_at: datetime,
    *,
    cached: bool,
    stale: bool,
) -> dict:
    result = dict(payload)
    result.update({
        "configured": True,
        "profile": {
            "identification_masked": _masked_identification(profile["identification_last4"]),
            "consent_at": profile["consent_at"],
        },
        "fetched_at": fetched_at,
        "refresh_available_at": fetched_at + BCRA_FORCE_REFRESH_FLOOR,
        "cached": cached,
        "stale": stale,
    })
    return result


async def _credit_situation(pool: asyncpg.Pool, *, force: bool) -> dict:
    profile = await _credit_profile(pool)
    if profile is None:
        return {"configured": False}

    stored = await _credit_snapshot(pool, profile["id"])
    now = datetime.now(timezone.utc)
    if stored is not None:
        age = now - stored["fetched_at"]
        if age < BCRA_CACHE_TTL and (not force or age < BCRA_FORCE_REFRESH_FLOOR):
            return _credit_payload(
                profile,
                stored["payload"],
                stored["fetched_at"],
                cached=True,
                stale=False,
            )

    try:
        payload = await fetch_credit_snapshot(profile["identification"])
    except PulseSourceError as exc:
        if stored is not None:
            stale_payload = dict(stored["payload"])
            warnings = list(stale_payload.get("partial_warnings") or [])
            warnings.append("El BCRA no respondió; mostramos la última lectura guardada.")
            stale_payload["partial_warnings"] = warnings
            return _credit_payload(
                profile,
                stale_payload,
                stored["fetched_at"],
                cached=True,
                stale=True,
            )
        return {
            "configured": True,
            "available": False,
            "record_found": False,
            "profile": {
                "identification_masked": _masked_identification(profile["identification_last4"]),
                "consent_at": profile["consent_at"],
            },
            "name": None,
            "current": None,
            "max_situation": 0,
            "situation_label": "Sin lectura",
            "history": [],
            "rejected_checks": {"count": 0, "total_amount": 0, "items": []},
            "partial_warnings": [str(exc)],
            "fetched_at": None,
            "refresh_available_at": now + BCRA_FORCE_REFRESH_FLOOR,
            "cached": False,
            "stale": False,
        }

    serialized = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    try:
        await pool.execute(
            """
            INSERT INTO bcra_snapshots (profile_id, payload_ciphertext, fetched_at)
            VALUES ($1, public.pgp_sym_encrypt($2, $3, 'cipher-algo=aes256, compress-algo=0'), $4)
            ON CONFLICT (profile_id) DO UPDATE
               SET payload_ciphertext = EXCLUDED.payload_ciphertext,
                   fetched_at = EXCLUDED.fetched_at
            """,
            profile["id"],
            serialized,
            BCRA_PROFILE_ENCRYPTION_KEY,
            now,
        )
    except asyncpg.PostgresError as exc:
        LOGGER.error("No se pudo guardar la lectura BCRA: %s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="No se pudo guardar la lectura BCRA") from exc
    return _credit_payload(profile, payload, now, cached=False, stale=False)


@app.get("/pulso", dependencies=[Depends(require_session)])
async def pulso_financiero(refresh: bool = False):
    return _private_response(await fetch_pulse(force=refresh))


@app.get("/pulso/dolares/historial", dependencies=[Depends(require_session)])
async def historial_dolares(refresh: bool = False):
    try:
        return _private_response(await fetch_dollar_history_board(force=refresh))
    except PulseSourceError as exc:
        raise HTTPException(
            status_code=503,
            detail="El histórico del dólar no está disponible en este momento",
        ) from exc


@app.get("/pulso/bonos", dependencies=[Depends(require_session)])
async def explorar_bonos(refresh: bool = False):
    try:
        return _private_response(await fetch_bond_board(force=refresh))
    except PulseSourceError as exc:
        raise HTTPException(
            status_code=503,
            detail="El panel de bonos no está disponible en este momento",
        ) from exc


@app.get("/pulso/bonos/historial", dependencies=[Depends(require_session)])
async def historial_bono(
    symbol: str = Query(..., min_length=2, max_length=20),
    settlement: str = Query("24 h", max_length=8),
    rango: str = Query("3m", max_length=4),
    refresh: bool = False,
):
    try:
        return _private_response(
            await fetch_bond_history(symbol, settlement, rango, force=refresh)
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except PulseSourceError as exc:
        raise HTTPException(
            status_code=503,
            detail="La serie histórica no está disponible en este momento",
        ) from exc


# ─── Ahorro: tenencias con rendimiento ─────────────────────────────────────
def _bond_price_map(board: Optional[dict]) -> dict[str, float]:
    """Mejor precio por especie: prioriza ARS 24 h, después cualquier variante."""
    prices: dict[str, tuple[int, float]] = {}
    for item in (board or {}).get("items") or []:
        if not isinstance(item, dict):
            continue
        symbol = item.get("symbol")
        last = item.get("last")
        if not isinstance(symbol, str) or not isinstance(last, (int, float)) or last <= 0:
            continue
        score = (
            2 if (item.get("currency") == "ARS" and item.get("settlement") == "24 h")
            else 1 if item.get("currency") == "ARS"
            else 0
        )
        current = prices.get(symbol)
        if current is None or score > current[0]:
            prices[symbol] = (score, float(last))
    return {symbol: price for symbol, (_, price) in prices.items()}


def _accrual(row: dict, today: date) -> Optional[tuple[Decimal, int]]:
    """Factor de devengamiento por tasa anual (TNA simple o TEA compuesta)."""
    tasa = row.get("tasa")
    if tasa is None:
        return None
    hasta = min(today, row["vencimiento"]) if row.get("vencimiento") else today
    dias = max((hasta - row["fecha_aporte"]).days, 0)
    if row.get("tasa_tipo") == "TEA":
        factor = (1 + float(tasa) / 100) ** (dias / 365)
        return Decimal(str(round(factor, 10))), dias
    factor = Decimal(1) + Decimal(tasa) / Decimal(100) * Decimal(dias) / Decimal(365)
    return factor, dias


def _valorizar_ahorro(
    row: dict,
    *,
    rate: Optional[float],
    bond_prices: dict[str, float],
    today: date,
) -> dict:
    """Valor actual en ARS de una posición; falla suave si falta cotización."""
    tipo = row["tipo_activo"]
    moneda = row["moneda_aporte"]
    rate_dec = Decimal(str(rate)) if rate else None
    accrual = _accrual(row, today) if tipo != "bono" else None
    tasa_label = (
        f"{row.get('tasa_tipo') or 'TNA'} {row['tasa']}% × {accrual[1]} días"
        if accrual is not None
        else None
    )

    valor: Optional[Decimal] = None
    detalle = None
    if tipo == "usd":
        if rate_dec and row.get("cantidad"):
            usd_total = Decimal(row["cantidad"])
            if accrual is not None:
                usd_total *= accrual[0]
            valor = usd_total * rate_dec
            detalle = f"{usd_total.quantize(Decimal('0.01'))} USD × $ {rate:,.2f}"
            if tasa_label:
                detalle += f" · {tasa_label}"
    elif tipo == "bono":
        price = bond_prices.get(row.get("simbolo") or "")
        if price and row.get("cantidad"):
            valor = Decimal(row["cantidad"]) * Decimal(str(price)) / Decimal(100)
            detalle = f"{row['cantidad']} nominales × $ {price:,.2f} / 100"
    else:  # plazo_fijo / fondo / otro: valor manual, o devengado por tasa
        base: Optional[Decimal] = None
        if tipo != "plazo_fijo" and row.get("valor_manual") is not None:
            base = Decimal(row["valor_manual"])
            detalle = "valor informado manualmente"
        elif accrual is not None:
            base = Decimal(row["monto_aporte"]) * accrual[0]
            detalle = tasa_label
        if base is not None:
            if moneda == "ARS":
                valor = base
            elif rate_dec:
                valor = base * rate_dec
                detalle = f"{detalle} · × $ {rate:,.2f}"

    aporte_ars: Optional[Decimal] = Decimal(row["monto_aporte"])
    if moneda == "USD":
        aporte_ars = Decimal(row["monto_aporte"]) * rate_dec if rate_dec else None

    resultado = {
        **{k: row[k] for k in (
            "id", "tipo_activo", "descripcion", "simbolo", "moneda_aporte",
            "monto_aporte", "cantidad", "tasa", "tasa_tipo", "valor_manual",
            "fecha_aporte", "vencimiento", "cerrado",
        )},
        "valorizado": valor is not None and aporte_ars is not None,
        "valor_actual": None,
        "aporte_ars": aporte_ars,
        "rendimiento": None,
        "rendimiento_pct": None,
        "detalle": detalle,
    }
    if valor is not None:
        resultado["valor_actual"] = valor.quantize(Decimal("0.01"))
        if aporte_ars is not None and aporte_ars > 0:
            rendimiento = valor - aporte_ars
            resultado["rendimiento"] = rendimiento.quantize(Decimal("0.01"))
            resultado["rendimiento_pct"] = float(
                round(rendimiento / aporte_ars * 100, 2)
            )
    return resultado


@app.post("/ahorros", dependencies=[Depends(require_session)])
async def crear_ahorro(body: AhorroIn, pool: asyncpg.Pool = Depends(db)):
    row = await pool.fetchrow(
        """
        INSERT INTO ahorros (tipo_activo, descripcion, simbolo, moneda_aporte,
                             monto_aporte, cantidad, tasa, tasa_tipo, valor_manual,
                             fecha_aporte, vencimiento)
        VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,COALESCE($10, current_date),$11)
        RETURNING *
        """,
        body.tipo_activo, body.descripcion, body.simbolo, body.moneda_aporte,
        body.monto_aporte, body.cantidad, body.tasa, body.tasa_tipo,
        body.valor_manual, body.fecha_aporte, body.vencimiento,
    )
    return _private_response({"status": "creado", "ahorro": dict(row)})


@app.get("/ahorros", dependencies=[Depends(require_session)])
async def listar_ahorros(
    pool: asyncpg.Pool = Depends(db), incluir_cerrados: bool = False
):
    condition = "" if incluir_cerrados else "WHERE NOT cerrado"
    rows = await pool.fetch(
        f"SELECT * FROM ahorros {condition} ORDER BY fecha_aporte DESC, created_at DESC"
    )
    return _private_response([dict(r) for r in rows])


@app.patch("/ahorros/{ahorro_id}", dependencies=[Depends(require_session)])
async def editar_ahorro(
    ahorro_id: UUID, body: AhorroPatch, pool: asyncpg.Pool = Depends(db)
):
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="No enviaste ningún cambio")
    assignments = ", ".join(f"{field} = ${i + 2}" for i, field in enumerate(changes))
    row = await pool.fetchrow(
        f"UPDATE ahorros SET {assignments} WHERE id = $1 RETURNING *",
        ahorro_id, *changes.values(),
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Ahorro inexistente")
    return _private_response({"status": "ok", "ahorro": dict(row)})


@app.delete("/ahorros/{ahorro_id}", dependencies=[Depends(require_session)])
async def borrar_ahorro(ahorro_id: UUID, pool: asyncpg.Pool = Depends(db)):
    result = await pool.execute("DELETE FROM ahorros WHERE id = $1", ahorro_id)
    if result == "DELETE 0":
        raise HTTPException(status_code=404, detail="Ahorro inexistente")
    return _private_response({"status": "ok"})


@app.get("/ahorros/resumen", dependencies=[Depends(require_session)])
async def resumen_ahorros(
    pool: asyncpg.Pool = Depends(db),
    dolar: str = Query(default="mep", pattern="^(mep|blue|oficial)$"),
):
    rows = await pool.fetch(
        "SELECT * FROM ahorros WHERE NOT cerrado ORDER BY fecha_aporte DESC, created_at DESC"
    )
    dolar_info = await _dolar_resumen()
    rate = (dolar_info or {}).get("rates", {}).get(dolar)
    bond_prices: dict[str, float] = {}
    if any(r["tipo_activo"] == "bono" for r in rows):
        try:
            board = await asyncio.wait_for(fetch_bond_board(), timeout=3.0)
            bond_prices = _bond_price_map(board)
        except (PulseSourceError, asyncio.TimeoutError, OSError):
            bond_prices = {}
    async with pool.acquire() as conn:
        today = await _business_date(conn)
    posiciones = [
        _valorizar_ahorro(dict(row), rate=rate, bond_prices=bond_prices, today=today)
        for row in rows
    ]
    valorizadas = [p for p in posiciones if p["valorizado"]]
    total_aporte = sum((p["aporte_ars"] for p in valorizadas), Decimal(0))
    total_valor = sum((p["valor_actual"] for p in valorizadas), Decimal(0))
    total_rendimiento = total_valor - total_aporte
    return _private_response({
        "dolar": {"tipo": dolar, "valor": rate},
        "posiciones": posiciones,
        "totales": {
            "aportado_ars": total_aporte,
            "valor_ars": total_valor,
            "rendimiento_ars": total_rendimiento,
            "rendimiento_pct": (
                float(round(total_rendimiento / total_aporte * 100, 2))
                if total_aporte > 0 else None
            ),
            "sin_valorizar": len(posiciones) - len(valorizadas),
        },
    })


@app.get("/pulso/bcra/perfil", dependencies=[Depends(require_session)])
async def obtener_perfil_bcra(pool: asyncpg.Pool = Depends(db)):
    row = await pool.fetchrow(
        """
        SELECT identification_last4, consent_at, updated_at
          FROM bcra_profiles
         WHERE profile_key = 'owner'
        """
    )
    if row is None:
        return _private_response({"configured": False})
    return _private_response({
        "configured": True,
        "identification_masked": _masked_identification(row["identification_last4"]),
        "consent_at": row["consent_at"],
        "updated_at": row["updated_at"],
    })


@app.put("/pulso/bcra/perfil", dependencies=[Depends(require_session)])
async def guardar_perfil_bcra(body: BcraProfileIn, pool: asyncpg.Pool = Depends(db)):
    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow(
                """
                INSERT INTO bcra_profiles
                    (profile_key, identification_ciphertext, identification_last4, consent_at)
                VALUES (
                    'owner',
                    public.pgp_sym_encrypt($1, $2, 'cipher-algo=aes256, compress-algo=0'),
                    $3,
                    now()
                )
                ON CONFLICT (profile_key) DO UPDATE
                   SET identification_ciphertext = EXCLUDED.identification_ciphertext,
                       identification_last4 = EXCLUDED.identification_last4,
                       consent_at = EXCLUDED.consent_at,
                       updated_at = now()
                RETURNING id, identification_last4, consent_at, updated_at
                """,
                body.identification,
                BCRA_PROFILE_ENCRYPTION_KEY,
                body.identification[-4:],
            )
            await conn.execute(
                "DELETE FROM bcra_snapshots WHERE profile_id = $1",
                row["id"],
            )
    return _private_response({
        "configured": True,
        "identification_masked": _masked_identification(row["identification_last4"]),
        "consent_at": row["consent_at"],
        "updated_at": row["updated_at"],
    })


@app.delete("/pulso/bcra/perfil", dependencies=[Depends(require_session)])
async def eliminar_perfil_bcra(pool: asyncpg.Pool = Depends(db)):
    result = await pool.execute(
        "DELETE FROM bcra_profiles WHERE profile_key = 'owner'"
    )
    return _private_response({
        "configured": False,
        "deleted": int(result.split()[-1]) > 0,
    })


@app.get("/pulso/bcra/situacion", dependencies=[Depends(require_session)])
async def obtener_situacion_bcra(pool: asyncpg.Pool = Depends(db)):
    return _private_response(await _credit_situation(pool, force=False))


@app.post("/pulso/bcra/actualizar", dependencies=[Depends(require_session)])
async def actualizar_situacion_bcra(pool: asyncpg.Pool = Depends(db)):
    return _private_response(await _credit_situation(pool, force=True))


@app.post("/tx", dependencies=[Depends(require_key)])
async def crear_tx(tx: TxIn, pool: asyncpg.Pool = Depends(db)):
    """Crea un movimiento; una ref repetida sólo es duplicado si el contenido coincide."""
    try:
        async with pool.acquire() as conn:
            async with conn.transaction():
                default_date = await _business_date(conn)
                status, row = await _insert_tx(conn, tx, default_date)
    except ReferenceCollision as exc:
        return _collision_response(exc.ref_externa)
    return {
        "status": status,
        "id": str(row["id"]),
        "fecha": row["fecha"].isoformat(),
    }


@app.post("/tx/batch", dependencies=[Depends(require_key)])
async def crear_tx_batch(body: TxBatchIn, pool: asyncpg.Pool = Depends(db)):
    """Carga un lote en una transacción: ante una colisión distinta no escribe nada."""
    creados: list[str] = []
    duplicados: list[str] = []
    try:
        async with pool.acquire() as conn:
            async with conn.transaction():
                default_date = await _business_date(conn)
                for tx in body.transactions:
                    status, row = await _insert_tx(conn, tx, default_date)
                    target = creados if status == "creado" else duplicados
                    target.append(str(row["id"]))
    except ReferenceCollision as exc:
        return _collision_response(exc.ref_externa)
    return {
        "status": "creado" if creados else "duplicado",
        "creados": len(creados),
        "duplicados": len(duplicados),
        "ids_creados": creados,
    }


@app.delete("/tx/{tx_id}", dependencies=[Depends(require_key)])
async def borrar_tx(tx_id: UUID, pool: asyncpg.Pool = Depends(db)):
    """Borra un movimiento por id."""
    res = await pool.execute("DELETE FROM transactions WHERE id = $1", tx_id)
    deleted = int(res.split()[-1])
    if deleted == 0:
        raise HTTPException(status_code=404, detail="Movimiento no encontrado")
    return {"status": "ok", "borrados": deleted}


@app.patch("/tx/{tx_id}", dependencies=[Depends(require_key)])
async def editar_tx(tx_id: UUID, body: TxPatch, pool: asyncpg.Pool = Depends(db)):
    """Edita campos sueltos de un movimiento (descripcion, categoria, beneficiario)."""
    campos = body.model_dump(exclude_unset=True)
    if not campos:
        return {"status": "sin cambios"}
    sets = ", ".join(f"{k} = ${i+2}" for i, k in enumerate(campos))
    result = await pool.execute(
        f"UPDATE transactions SET {sets} WHERE id = $1", tx_id, *campos.values()
    )
    if int(result.split()[-1]) == 0:
        raise HTTPException(status_code=404, detail="Movimiento no encontrado")
    return {"status": "ok"}


@app.get("/tx", dependencies=[Depends(require_key)])
async def listar_tx(
    pool: asyncpg.Pool = Depends(db),
    desde: Optional[date] = None,
    hasta: Optional[date] = None,
    tipo: Optional[str] = None,
    cuenta: Optional[str] = None,
    limit: int = Query(default=50, ge=1, le=500),
):
    cond, args = [], []
    if desde:
        args.append(desde); cond.append(f"fecha >= ${len(args)}")
    if hasta:
        args.append(hasta); cond.append(f"fecha <= ${len(args)}")
    if tipo:
        args.append(tipo); cond.append(f"tipo = ${len(args)}")
    if cuenta:
        args.append(cuenta); cond.append(f"cuenta = ${len(args)}")
    where = ("WHERE " + " AND ".join(cond)) if cond else ""
    args.append(limit)
    rows = await pool.fetch(
        f"SELECT * FROM transactions {where} ORDER BY fecha DESC, created_at DESC LIMIT ${len(args)}",
        *args,
    )
    return [dict(r) for r in rows]


# Cotizaciones que el panel puede elegir para valorizar los USD del balance.
DOLAR_RESUMEN_CODES = {"oficial": "oficial", "blue": "blue", "bolsa": "mep"}


async def _dolar_resumen() -> Optional[dict]:
    """Compra del dólar para valorizar tenencias. Nunca bloquea el resumen."""
    try:
        section = await asyncio.wait_for(fetch_dollar_rates(), timeout=3.0)
    except (PulseSourceError, asyncio.TimeoutError, OSError):
        return None
    rates: dict[str, float] = {}
    for item in section.get("items") or []:
        if not isinstance(item, dict):
            continue
        key = DOLAR_RESUMEN_CODES.get(item.get("code"))
        if key is None:
            continue
        value = item.get("buy") or item.get("sell")
        if isinstance(value, (int, float)) and value > 0:
            rates[key] = float(value)
    if not rates:
        return None
    return {
        "rates": rates,
        "fetched_at": section.get("fetched_at"),
        "stale": bool(section.get("stale")),
    }


@app.get("/resumen", dependencies=[Depends(require_key)])
async def resumen(
    pool: asyncpg.Pool = Depends(db),
    mes: Optional[str] = Query(default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
):
    """Resumen del mes (YYYY-MM; default = mes actual): balance, por categoría, saldo por cuenta."""
    response_month = mes or _business_month()
    mes_filtro = date.fromisoformat(f"{response_month}-01")
    balance = await pool.fetch(
        """
        SELECT moneda,
               COALESCE(SUM(monto) FILTER (WHERE tipo='ingreso'),0) AS ingresos,
               COALESCE(SUM(monto) FILTER (WHERE tipo='gasto'),0)   AS gastos,
               COALESCE(SUM(monto) FILTER (WHERE tipo='ingreso'),0)
                 - COALESCE(SUM(monto) FILTER (WHERE tipo='gasto'),0) AS balance
        FROM transactions
        WHERE date_trunc('month', fecha) = date_trunc(
            'month', $1::date
        )
        GROUP BY moneda ORDER BY moneda
        """,
        mes_filtro,
    )
    categorias = await pool.fetch(
        """
        SELECT categoria, moneda, clase, SUM(monto) AS total
        FROM transactions
        WHERE tipo='gasto'
          AND date_trunc('month', fecha) = date_trunc(
              'month', $1::date
          )
        GROUP BY categoria, moneda, clase ORDER BY total DESC
        """,
        mes_filtro,
    )
    saldos = await pool.fetch("SELECT * FROM v_saldo_cuenta")
    return {
        "mes": response_month,
        "balance": [dict(r) for r in balance],
        "categorias": [dict(r) for r in categorias],
        "saldo_cuenta": [dict(r) for r in saldos],
        "dolar": await _dolar_resumen(),
    }


@app.get("/presupuestos", dependencies=[Depends(require_key)])
async def listar_presupuestos(
    pool: asyncpg.Pool = Depends(db),
    mes: Optional[str] = Query(default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
):
    """Presupuestos con el gastado del mes (YYYY-MM; default = mes actual)."""
    response_month = mes or _business_month()
    mes_filtro = date.fromisoformat(f"{response_month}-01")
    rows = await pool.fetch(
        """
        SELECT b.categoria, b.monto, b.moneda, COALESCE(g.total, 0) AS gastado
          FROM budgets AS b
          LEFT JOIN (
            SELECT categoria, moneda, SUM(monto) AS total
              FROM transactions
             WHERE tipo = 'gasto'
               AND date_trunc('month', fecha) = date_trunc('month', $1::date)
             GROUP BY categoria, moneda
          ) AS g ON g.categoria = b.categoria AND g.moneda = b.moneda
         ORDER BY b.categoria
        """,
        mes_filtro,
    )
    items = []
    for row in rows:
        monto = row["monto"]
        gastado = row["gastado"]
        porcentaje = float(round(gastado / monto * 100, 1)) if monto else None
        items.append(
            {
                "categoria": row["categoria"],
                "monto": monto,
                "moneda": row["moneda"],
                "gastado": gastado,
                "porcentaje": porcentaje,
            }
        )
    return {"mes": response_month, "presupuestos": items}


@app.put("/presupuestos", dependencies=[Depends(require_key)])
async def reemplazar_presupuestos(body: BudgetsIn, pool: asyncpg.Pool = Depends(db)):
    """Reemplaza la lista completa: lo que no viene en el body se elimina."""
    async with pool.acquire() as conn:
        async with conn.transaction():
            await conn.execute("DELETE FROM budgets")
            for item in body.presupuestos:
                await conn.execute(
                    "INSERT INTO budgets (categoria, monto, moneda) VALUES ($1, $2, $3)",
                    item.categoria,
                    item.monto,
                    item.moneda,
                )
    return {"status": "ok", "cantidad": len(body.presupuestos)}


@app.post("/pendientes", dependencies=[Depends(require_key)])
async def crear_pendiente(p: PendienteIn, pool: asyncpg.Pool = Depends(db)):
    """Registra una factura que el robot no pudo leer (para preguntar por Telegram)."""
    try:
        async with pool.acquire() as conn:
            async with conn.transaction():
                default_date = await _business_date(conn)
                row = await conn.fetchrow(
                    """
                    INSERT INTO pendientes
                        (ref_externa, beneficiario, categoria, clase, cuenta, moneda, descripcion, fecha)
                    VALUES ($1,$2,$3,$4,$5,$6,$7,$8)
                    ON CONFLICT (ref_externa) DO NOTHING
                    RETURNING *
                    """,
                    p.ref_externa, p.beneficiario, p.categoria, p.clase, p.cuenta,
                    p.moneda, p.descripcion, p.fecha or default_date,
                )
                if row is not None:
                    status = "creado"
                elif p.ref_externa:
                    row = await conn.fetchrow(
                        "SELECT * FROM pendientes WHERE ref_externa = $1", p.ref_externa
                    )
                    if row is None or not _pending_equivalent(row, p, default_date):
                        raise ReferenceCollision(p.ref_externa)
                    status = "duplicado"
                else:
                    raise RuntimeError("INSERT de pendiente sin ref_externa no devolvió una fila")
    except ReferenceCollision as exc:
        return _collision_response(exc.ref_externa)
    return {"status": status, "id": str(row["id"])}


@app.get("/pendientes", dependencies=[Depends(require_key)])
async def listar_pendientes(pool: asyncpg.Pool = Depends(db), estado: str = "esperando"):
    rows = await pool.fetch(
        "SELECT * FROM pendientes WHERE estado = $1 ORDER BY created_at, id", estado
    )
    return [dict(r) for r in rows]


@app.post("/pendientes/{pid}/resolver", dependencies=[Depends(require_key)])
async def resolver_pendiente(pid: UUID, body: MontoIn, pool: asyncpg.Pool = Depends(db)):
    """Con el monto que mandó el usuario, crea el movimiento y marca el pendiente como resuelto."""
    try:
        async with pool.acquire() as conn:
            async with conn.transaction():
                p = await conn.fetchrow(
                    """
                    SELECT * FROM pendientes
                    WHERE id = $1 AND estado = 'esperando'
                    FOR UPDATE
                    """,
                    pid,
                )
                if p is None:
                    raise HTTPException(status_code=404, detail="Pendiente no encontrado o ya resuelto")
                default_date = await _business_date(conn)
                tx_in = TxIn(
                    tipo="gasto",
                    clase=p["clase"],
                    monto=body.monto,
                    moneda=p["moneda"],
                    cuenta=p["cuenta"],
                    categoria=p["categoria"],
                    descripcion=p["descripcion"],
                    beneficiario=p["beneficiario"],
                    fecha=p["fecha"],
                    origen="telegram",
                    ref_externa=p["ref_externa"],
                )
                status, _ = await _insert_tx(conn, tx_in, default_date)
                await conn.execute(
                    "UPDATE pendientes SET estado = 'resuelto' WHERE id = $1", pid
                )
    except ReferenceCollision as exc:
        return _collision_response(exc.ref_externa)
    return {
        "status": status,
        "beneficiario": p["beneficiario"],
        "monto": format(Decimal(body.monto), "f"),
        "moneda": p["moneda"],
        "categoria": p["categoria"],
    }


@app.get("/beneficiarios", dependencies=[Depends(require_key)])
async def beneficiarios(pool: asyncpg.Pool = Depends(db)):
    """Beneficiarios ya usados con su última categoría/cuenta/descripción (para autocompletar)."""
    rows = await pool.fetch(
        """
        SELECT DISTINCT ON (beneficiario)
               beneficiario, categoria, clase, cuenta, descripcion
        FROM transactions
        WHERE beneficiario IS NOT NULL AND beneficiario <> ''
        ORDER BY beneficiario, fecha DESC, created_at DESC
        """
    )
    return [dict(r) for r in rows]


@app.get("/deudas", dependencies=[Depends(require_key)])
async def listar_deudas(pool: asyncpg.Pool = Depends(db), activas: bool = True):
    where = "WHERE activo = TRUE" if activas else ""
    rows = await pool.fetch(f"SELECT * FROM debts {where} ORDER BY dia_venc NULLS LAST")
    return [dict(r) for r in rows]


@app.post("/deudas", dependencies=[Depends(require_key)])
async def crear_deuda(d: DebtIn, pool: asyncpg.Pool = Depends(db)):
    row = await pool.fetchrow(
        """
        INSERT INTO debts (descripcion, total, monto_cuota, moneda, cuotas_total, cuotas_pagas, dia_venc, notas)
        VALUES ($1,$2,$3,$4,$5,$6,$7,$8) RETURNING id
        """,
        d.descripcion, d.total, d.monto_cuota, d.moneda, d.cuotas_total, d.cuotas_pagas, d.dia_venc, d.notas,
    )
    return {"status": "ok", "id": str(row["id"])}
