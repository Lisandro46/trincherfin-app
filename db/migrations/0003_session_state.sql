-- Revocación de sesiones del panel: epoch global embebido y firmado en el token.
-- Cerrar sesión incrementa el epoch y todos los tokens emitidos antes quedan
-- inválidos de inmediato (antes el logout solo borraba la cookie del navegador).

CREATE TABLE public.session_state (
    state_key   TEXT PRIMARY KEY DEFAULT 'owner'
                CHECK (state_key = 'owner'),
    epoch       INTEGER NOT NULL DEFAULT 1
                CHECK (epoch > 0),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Fila única del dueño: la API falla cerrado si no existe.
INSERT INTO public.session_state (state_key) VALUES ('owner');
