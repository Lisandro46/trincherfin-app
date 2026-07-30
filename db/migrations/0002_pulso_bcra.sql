-- Pulso financiero: perfil fiscal y última lectura personal del BCRA.
-- CUIT/CUIL/CDI y respuesta normalizada permanecen cifrados con pgcrypto.

CREATE TABLE public.bcra_profiles (
    id                         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    profile_key                TEXT NOT NULL DEFAULT 'owner' UNIQUE
                               CHECK (profile_key = 'owner'),
    identification_ciphertext  BYTEA NOT NULL,
    identification_last4       TEXT NOT NULL
                               CHECK (identification_last4 ~ '^[0-9]{4}$'),
    consent_at                 TIMESTAMPTZ NOT NULL,
    created_at                 TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at                 TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE public.bcra_snapshots (
    profile_id          UUID PRIMARY KEY
                        REFERENCES public.bcra_profiles(id) ON DELETE CASCADE,
    payload_ciphertext  BYTEA NOT NULL,
    fetched_at          TIMESTAMPTZ NOT NULL
);
