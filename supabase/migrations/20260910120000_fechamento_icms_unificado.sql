-- Migracao de schema para um banco JA' existente (Supabase em producao).
--
-- Fechamento de ICMS unificado (pedido do Victor, 10/09/2026): ate' aqui `conc_apuracao_linha`
-- so' guardava o lado contabilidade (vindo da Previa Dime). Duas colunas novas, pra dar pra
-- comparar contabilidade x empresa e pra sobreviver ao ciclo de reimportacao:
--
--   1. conc_apuracao_linha.origem (contabilidade|empresa, default 'contabilidade' - as linhas
--      que ja' existem sao todas do lado contabilidade, entao o default preserva o dado atual
--      sem precisar de backfill manual) - agora convivem dois jogos de linha por periodo, um
--      por lado.
--   2. conc_apuracao_linha.valor_manual (numerico, nulo por padrao) - valor corrigido a mao numa
--      linha `editavel`; quando preenchido, vale mais que `valor` (o derivado do documento) e
--      nao e' apagado quando a competencia e' reimportada (diferente de `valor`, que e'
--      recalculado do zero a cada reimportacao).
--
-- O indice unico de (periodo_id, grupo, ordem) precisa virar (periodo_id, origem, grupo, ordem),
-- porque agora duas linhas podem ter o mesmo grupo/ordem (uma de cada origem).
--
-- Tabela ja' tem dado (a competencia de 07/2026, se ja' foi importada) - o ALTER com DEFAULT
-- preenche as linhas existentes automaticamente como 'contabilidade', que e' exatamente o que
-- elas sao hoje. Idempotente (IF NOT EXISTS / DROP ... IF EXISTS antes de recriar): pode rodar
-- mais de uma vez sem problema. Nao precisa parar o sistema pra rodar.
--
-- Como rodar: cole este arquivo inteiro no SQL Editor do Supabase e execute. Ou, se preferir
-- pela linha de comando com o Supabase CLI ja' logado no projeto:
--   supabase db push

ALTER TABLE conc_apuracao_linha ADD COLUMN IF NOT EXISTS origem VARCHAR(15) NOT NULL DEFAULT 'contabilidade';
ALTER TABLE conc_apuracao_linha ADD COLUMN IF NOT EXISTS valor_manual NUMERIC(15,2);
ALTER TABLE conc_apuracao_linha DROP CONSTRAINT IF EXISTS ck_concapur_origem;
ALTER TABLE conc_apuracao_linha ADD CONSTRAINT ck_concapur_origem CHECK (origem in ('contabilidade','empresa'));

-- ix_concapur_unico foi criado originalmente como UNIQUE CONSTRAINT (nao como indice solto),
-- entao o Postgres recusa DROP INDEX direto nele (erro 2BP01: "cannot drop index ... because
-- constraint ... requires it") - precisa dropar a constraint primeiro. O DROP INDEX que sobra
-- e' so' uma rede de seguranca pro caso de, num outro ambiente, ele ja' existir como indice puro.
ALTER TABLE conc_apuracao_linha DROP CONSTRAINT IF EXISTS ix_concapur_unico;
DROP INDEX IF EXISTS ix_concapur_unico;
CREATE UNIQUE INDEX IF NOT EXISTS ix_concapur_unico ON conc_apuracao_linha (periodo_id, origem, grupo, ordem);
