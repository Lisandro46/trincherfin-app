# TrincherFin 💰

App de **finanzas personales** self-hosted: registrás ingresos y gastos desde
Telegram, se cargan solos desde tus mails, y ves todo en un panel web con
gráficos, presupuestos, tenencias de inversión valorizadas y un módulo de
contexto de mercado (dólar, bonos, BCRA).

Proyecto personal, pensado para correr en tu propio servidor con Docker. Un solo
usuario, tus datos en tu base, sin terceros.

![CI](https://github.com/Lisandro46/trincherfin-app/actions/workflows/ci.yml/badge.svg)

> ⚠️ Es una herramienta personal, **no** un asesor financiero. Las cotizaciones
> y estimaciones son informativas y con demora; no constituyen recomendación de
> inversión.

---

## Qué hace

- **📱 Bot de Telegram** — cargás escribiendo normal: `nafta 8000 efectivo`.
  Comandos para ver el día, el mes, saldos, deudas y presupuestos. Manda un
  resumen automático semanal y mensual.
- **🤖 Ingesta automática desde mails** — un robot lee tu Gmail por IMAP y
  registra los movimientos de remitentes conocidos, sin que toques nada.
- **📊 Panel web** — tablero con balance, categorías, saldo por cuenta, tarjetas,
  presupuestos con alertas, y análisis dinámico con export a CSV.
- **💵 Conversor y evolución del dólar** — pasás de pesos a dólares con la punta
  correcta de cada cotización, y ves la evolución histórica (oficial, blue, MEP,
  CCL) en un gráfico con zoom por arrastre.
- **💰 Ahorro** — registrás tenencias (dólares, plazo fijo, bonos, fondos) y la
  app las valoriza con datos de mercado, mostrando rendimiento en $ y %.
- **📡 Pulso financiero** — dólar, Merval, acciones, bonos (con gráfico de
  evolución), variables del BCRA, Central de Deudores y noticias.

---

## Arquitectura

```
   Telegram (cel) ─┐
   Panel web ──────┼──▶  API (FastAPI) ──▶ PostgreSQL
   Robot de mails ─┘
```

| Servicio  | Qué hace                                             | Puerto |
|-----------|------------------------------------------------------|--------|
| `postgres`| Base de datos (PostgreSQL 16)                        | interno|
| `migrate` | Aplica y valida la cadena de migraciones             | —      |
| `api`     | REST (FastAPI): movimientos, resumen, pulso, ahorro  | 8010   |
| `bot`     | Bot de Telegram (polling)                            | —      |
| `mailbot` | Ingesta determinista desde Gmail/IMAP                | —      |
| `web`     | Panel estático (nginx) + Chart.js                    | 8011   |

**Stack:** PostgreSQL 16 · FastAPI + asyncpg · python-telegram-bot ·
panel HTML/JS vanilla con Chart.js · todo en Docker Compose. HTTPS con Caddy.

---

## Decisiones de diseño que vale la pena mirar

Más allá de las features, el foco estuvo en hacerlo **robusto y seguro**:

- **Migraciones con contrato de esquema.** Cadena SQL inmutable con checksums
  SHA-256; la API no arranca si la base está atrasada, adelantada o con drift
  estructural. El runner valida columnas, constraints, índices y vistas contra
  un contrato declarado. Ver [`api/migrations.py`](api/migrations.py).
- **Ingesta de mails fail-closed.** El robot no confía en el filtro IMAP: exige
  el `From` exacto y un resultado **DMARC alineado** emitido por Gmail antes de
  interpretar un correo. Deduplicación por referencia estable: correr el robot
  dos veces nunca duplica. Ver [`services/mailbot/mailbot.py`](services/mailbot/mailbot.py).
- **Sesiones web sin exponer la clave.** El navegador nunca guarda la API key:
  se cambia por una cookie `HttpOnly` `Secure` `SameSite=Strict` firmada con
  HMAC. El logout **revoca de verdad** (epoch en la base): un token robado deja
  de servir al instante.
- **Datos sensibles cifrados en la base.** El CUIT/CUIL y la lectura de la
  Central de Deudores se guardan cifrados con `pgcrypto` (AES-256), nunca en el
  navegador ni en las URLs ni en los logs.
- **Fuentes externas endurecidas.** Allowlist fija de hosts, sin seguir
  redirecciones, con topes de tamaño y parseo de RSS que rechaza XXE.
- **CSP estricta y todo local.** El panel no depende de CDNs: Chart.js se sirve
  desde el propio repo con su hash verificado.
- **Idempotencia de cargas.** Cada movimiento lleva una referencia única; una
  reingesta exacta devuelve `duplicado`, y si cambian los datos contables
  devuelve `409 colisión` sin pisar nada.

---

## Puesta en marcha

Necesitás un servidor (o tu PC) con **Docker**.

```bash
git clone https://github.com/Lisandro46/trincherfin-app.git
cd trincherfin-app
cp .env.example .env
nano .env                 # completá claves, token del bot y tu Gmail
docker compose up -d postgres migrate api bot web
curl http://localhost:8010/health     # → {"ok":true,...}
```

Después:

- **Bot:** creá un bot con [@BotFather](https://t.me/BotFather), poné el token y
  tu `chat_id` en el `.env`, y escribile `super 15000 tarjeta`.
- **Panel:** entrá a `http://IP_DEL_SERVER:8011`, cargá la URL de la API y tu
  API key una vez (después se usa una cookie segura).
- **Robot de mails** (opcional): generá una *contraseña de aplicación* de Gmail,
  completala en el `.env` y levantá el servicio `mailbot`.
- **Dominio + HTTPS** (opcional): hay un bloque de Caddy listo en
  [`Caddyfile`](Caddyfile) para publicarlo cifrado en tu dominio.

---

## Tests

```bash
python -m pytest             # backend (API, bot, mailbot, migraciones, pulso)
npm --prefix web test        # frontend (lógica de cliente, sin build)
```

El CI corre todo esto en cada push, más `pip-audit` y la validación del
`docker compose`.

---

## Personalización

Está pensado para un uso personal, así que hay cosas atadas a un país y a un
dueño que vas a querer ajustar:

- Los remitentes que entiende el robot de mails (`REGLAS`, `CONCEPTOS`, `PROPIOS`
  en `services/mailbot/mailbot.py`) están armados para bancos y servicios
  argentinos. Cambialos por los tuyos.
- Las fuentes del Pulso (dólar, BYMA, BCRA) son de Argentina.
- La zona horaria es `America/Argentina/Buenos_Aires`.

---

## Licencia

MIT — ver [LICENSE](LICENSE). Usalo, forkealo, aprendé de él.
