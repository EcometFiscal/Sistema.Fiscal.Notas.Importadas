-- Migracao de schema para um banco JA' existente (Supabase em producao) - 16/12/2026.
--
--   1. parceiro: dados cadastrais lidos do XML (IE, endereco, bairro, municipio, CEP, telefone,
--      e-mail). Toda NF-e de entrada ou saida importada passa a cadastrar/completar o cliente
--      ou fornecedor, inclusive as que ficam fora da apuracao.
--   2. arquivo_importado: resumo e conteudo do XML de cada nota do pacote, para a tela
--      "Notas importadas" listar tudo (inclusive as ignoradas) e permitir incluir manualmente
--      uma nota na apuracao, com quem incluiu e por que.
--   3. Preenche o resumo das linhas antigas de arquivo_importado a partir da nota lancada
--      (as ignoradas antigas nao tem XML guardado - reimportar o pacote resolve).
--
-- Idempotente (IF NOT EXISTS). NAO mexe em nota, nota_item nem em valores da apuracao.
-- Como rodar: cole no SQL Editor do Supabase e execute (ou: supabase db push), ANTES de
-- publicar a versao nova. Alternativa: python -m scripts.migrar_cadastro_notas_importadas

ALTER TABLE parceiro ADD COLUMN IF NOT EXISTS ie VARCHAR(20);
ALTER TABLE parceiro ADD COLUMN IF NOT EXISTS endereco TEXT;
ALTER TABLE parceiro ADD COLUMN IF NOT EXISTS bairro VARCHAR(80);
ALTER TABLE parceiro ADD COLUMN IF NOT EXISTS municipio VARCHAR(80);
ALTER TABLE parceiro ADD COLUMN IF NOT EXISTS cep VARCHAR(8);
ALTER TABLE parceiro ADD COLUMN IF NOT EXISTS telefone VARCHAR(20);
ALTER TABLE parceiro ADD COLUMN IF NOT EXISTS email VARCHAR(160);

ALTER TABLE arquivo_importado ADD COLUMN IF NOT EXISTS data_emissao DATE;
ALTER TABLE arquivo_importado ADD COLUMN IF NOT EXISTS cfop VARCHAR(4);
ALTER TABLE arquivo_importado ADD COLUMN IF NOT EXISTS valor_total NUMERIC(15, 2);
ALTER TABLE arquivo_importado ADD COLUMN IF NOT EXISTS emitente VARCHAR(160);
ALTER TABLE arquivo_importado ADD COLUMN IF NOT EXISTS destinatario VARCHAR(160);
ALTER TABLE arquivo_importado ADD COLUMN IF NOT EXISTS parceiro_id INTEGER
    REFERENCES parceiro(id) ON DELETE SET NULL;
ALTER TABLE arquivo_importado ADD COLUMN IF NOT EXISTS xml TEXT;
ALTER TABLE arquivo_importado ADD COLUMN IF NOT EXISTS incluida_em TIMESTAMP;
ALTER TABLE arquivo_importado ADD COLUMN IF NOT EXISTS incluida_por VARCHAR(60);
ALTER TABLE arquivo_importado ADD COLUMN IF NOT EXISTS justificativa_inclusao TEXT;

CREATE INDEX IF NOT EXISTS ix_arquivo_importado_chave_acesso ON arquivo_importado (chave_acesso);

UPDATE arquivo_importado a
   SET data_emissao = COALESCE(a.data_emissao, n.data_emissao, n.data_mov),
       cfop         = COALESCE(a.cfop, n.cfop),
       valor_total  = COALESCE(a.valor_total, n.valor_total),
       parceiro_id  = COALESCE(a.parceiro_id, n.parceiro_id)
  FROM nota n
 WHERE a.nota_id = n.id
   AND a.data_emissao IS NULL;
