import React, { useEffect, useRef, useState } from 'react'
import { api, kg, rs, pct, data as fdata } from '../api'

// Todas as NF-e que ja' entraram por pacote, inclusive as que o sistema deixou de fora da
// apuracao - com a opcao de incluir manualmente uma nota ignorada.
const SITUACOES = [
  ['', 'todas'],
  ['ignorada', 'não utilizadas (ignoradas)'],
  ['pendente', 'com pendência'],
  ['importada,complementada', 'utilizadas'],
  ['incluida', 'incluídas manualmente'],
  ['duplicada', 'duplicadas'],
  ['erro', 'com erro'],
]
const CORES = { importada: 'e', complementada: 's', incluida: 'e', duplicada: '',
                pendente: 'acerto', erro: 'cancelada', ignorada: '' }
const ROTULO = { importada: 'utilizada', complementada: 'complementada', incluida: 'incluída à mão',
                 duplicada: 'duplicada', pendente: 'pendência', erro: 'erro', ignorada: 'não utilizada' }

function Inclusao({ arquivo, aoFechar, aoIncluir }) {
  const [detalhe, setDetalhe] = useState(null)
  const caixa = useRef(null)
  const [blocos, setBlocos] = useState([])
  const [justificativa, setJustificativa] = useState('')
  const [bloco, setBloco] = useState('')
  const [erro, setErro] = useState(null)
  const [enviando, setEnviando] = useState(false)

  useEffect(() => {
    setDetalhe(null); setErro(null); setJustificativa(''); setBloco('')
    api.arquivoImportado(arquivo.id).then(setDetalhe)
      .catch((ex) => setErro(ex.corpo?.detail?.mensagem || 'Não foi possível carregar os itens da nota.'))
    api.blocos().then((b) => setBlocos(b.blocos)).catch(() => {})
    // O painel abre acima da lista: leva a tela ate' ele, senao o clique parece nao fazer nada.
    caixa.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [arquivo.id])

  async function incluir() {
    setEnviando(true); setErro(null)
    try {
      await api.incluirArquivo(arquivo.id, { justificativa, bloco: bloco || null })
      aoIncluir()
    } catch (ex) {
      setErro(ex.corpo?.detail?.mensagem || 'Não foi possível incluir a nota.')
    } finally {
      setEnviando(false)
    }
  }

  return (
    <div className="cartao" ref={caixa} style={{ outline: '2px solid var(--laranja-border)' }}>
      <h2>Incluir NF {arquivo.numero} · {arquivo.tipo === 'S' ? 'saída' : arquivo.tipo === 'E' ? 'entrada' : '—'}
        {' '}· {fdata(arquivo.data_emissao)}</h2>
      <p className="ajuda">
        {arquivo.emitente} → {arquivo.destinatario}
        {detalhe?.natureza_operacao ? ` · ${detalhe.natureza_operacao}` : ''}
      </p>
      {arquivo.motivo && (
        <div className="aviso alerta"><b>Por que não foi utilizada</b>{arquivo.motivo}</div>
      )}
      {!detalhe && !erro && <p className="ajuda">carregando os itens da nota…</p>}
      {detalhe?.itens?.length > 0 && (
        <div className="rolagem">
          <table>
            <thead><tr>
              <th>Item</th><th>Descrição</th><th>NCM</th><th>CFOP</th><th>Origem</th><th>CST</th>
              <th className="dir">Qtd</th><th className="dir">Valor</th><th className="dir">Alíq.</th>
            </tr></thead>
            <tbody>
              {detalhe.itens.map((i) => (
                <tr key={i.numero}>
                  <td className="num">{i.numero}</td><td>{i.descricao}</td>
                  <td className="num">{i.ncm || '—'}</td><td className="num">{i.cfop || '—'}</td>
                  <td className="num">{i.origem ?? '—'}</td><td className="num">{i.cst || '—'}</td>
                  <td className="dir num">{kg(i.quantidade)} {i.unidade || ''}</td>
                  <td className="dir num">{rs(i.valor)}</td>
                  <td className="dir num">{i.aliquota != null ? pct(i.aliquota * 100) : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="grade g2" style={{ marginTop: 14 }}>
        <div>
          <label>Motivo da inclusão (fica registrado com seu usuário)</label>
          <textarea rows={2} value={justificativa} onChange={(e) => setJustificativa(e.target.value)}
                    placeholder="ex.: mercadoria importada, XML veio com origem 0 por erro do fornecedor" />
        </div>
        <div>
          <label>Bloco do TTD (só se o NCM não tiver regra na tabela)</label>
          <select value={bloco} onChange={(e) => setBloco(e.target.value)}>
            <option value="">automático, pela tabela do TTD</option>
            {blocos.map((b) => (
              <option key={b.bloco} value={b.bloco}>{b.bloco} · {b.descricao}</option>
            ))}
          </select>
          <p className="ajuda" style={{ marginTop: 6 }}>
            Saídas e devoluções entram na apuração pelo bloco; entradas alimentam o estoque.
          </p>
        </div>
      </div>
      {erro && <div className="aviso erro"><b>Não incluiu</b>{erro}</div>}
      <div style={{ display: 'flex', gap: 10, marginTop: 14 }}>
        <button type="button" className="acao" disabled={enviando || justificativa.trim().length < 5}
                onClick={incluir}>
          {enviando ? 'Incluindo…' : 'Incluir no estoque e na apuração'}
        </button>
        <button type="button" className="leve" onClick={aoFechar}>fechar</button>
      </div>
    </div>
  )
}

export default function NotasImportadas({ recarga, aoMudar }) {
  const [linhas, setLinhas] = useState([])
  const [filtro, setFiltro] = useState({ situacao: 'ignorada', tipo: '', q: '', de: '', ate: '' })
  const [aberta, setAberta] = useState(null)
  const [msg, setMsg] = useState(null)
  const [carregando, setCarregando] = useState(false)

  const carregar = () => {
    const p = { limite: 500 }
    for (const k of ['situacao', 'tipo', 'q', 'de', 'ate']) if (filtro[k]) p[k] = filtro[k]
    setCarregando(true)
    api.arquivosImportados(p).then(setLinhas).finally(() => setCarregando(false))
  }
  useEffect(carregar, [recarga, filtro.situacao, filtro.tipo, filtro.de, filtro.ate])

  return (
    <>
      {aberta && (
        <Inclusao arquivo={aberta} aoFechar={() => setAberta(null)}
                  aoIncluir={() => {
                    setMsg(`NF ${aberta.numero} entrou no estoque e na apuração. A inclusão aparece em Pendências para conferência.`)
                    setAberta(null); carregar(); aoMudar?.()
                  }} />
      )}
      <div className="cartao">
        <h2>Notas importadas</h2>
        <p className="ajuda">
          Todas as NF-e que vieram nos pacotes, uma linha por nota. As não utilizadas ficaram fora
          do estoque e da apuração. Abra uma delas para ver o motivo e, se for o caso, incluí-la
          manualmente.
        </p>
        <div className="grade g4" style={{ marginBottom: 16 }}>
          <div>
            <label>Situação</label>
            <select value={filtro.situacao} onChange={(e) => setFiltro({ ...filtro, situacao: e.target.value })}>
              {SITUACOES.map(([v, r]) => <option key={v} value={v}>{r}</option>)}
            </select>
          </div>
          <div>
            <label>Operação</label>
            <select value={filtro.tipo} onChange={(e) => setFiltro({ ...filtro, tipo: e.target.value })}>
              <option value="">todas</option><option value="E">entradas</option><option value="S">saídas</option>
            </select>
          </div>
          <div className="grade g2">
            <div><label>De</label>
              <input type="date" value={filtro.de} onChange={(e) => setFiltro({ ...filtro, de: e.target.value })} /></div>
            <div><label>Até</label>
              <input type="date" value={filtro.ate} onChange={(e) => setFiltro({ ...filtro, ate: e.target.value })} /></div>
          </div>
          <div>
            <label>Buscar</label>
            <input value={filtro.q} onChange={(e) => setFiltro({ ...filtro, q: e.target.value })}
                   onKeyDown={(e) => e.key === 'Enter' && carregar()}
                   placeholder="número, nome, chave ou motivo · enter" />
          </div>
        </div>
        {msg && <div className="aviso ok"><b>Nota incluída</b>{msg}</div>}
        <div className="rolagem">
          <table>
            <thead><tr>
              <th>Emissão</th><th>Op.</th><th>NF</th><th>CFOP</th><th>Parceiro</th>
              <th className="dir">Valor</th><th>Situação</th><th>Motivo</th><th></th>
            </tr></thead>
            <tbody>
              {linhas.map((l) => (
                <tr key={l.id} style={aberta?.id === l.id ? { background: 'var(--laranja-bg)' } : undefined}>
                  <td className="num">{fdata(l.data_emissao)}</td>
                  <td>{l.tipo === 'S' ? 'saída' : l.tipo === 'E' ? 'entrada' : '—'}</td>
                  <td className="num">{l.numero ?? '—'}</td>
                  <td className="num">{l.cfop || '—'}</td>
                  <td>{l.parceiro || (l.tipo === 'S' ? l.destinatario : l.emitente) || '—'}</td>
                  <td className="dir num">{l.valor_total != null ? rs(l.valor_total) : '—'}</td>
                  <td><span className={`etiq ${CORES[l.situacao] ?? ''}`}>{ROTULO[l.situacao] || l.situacao}</span></td>
                  <td style={{ maxWidth: 360, fontSize: 13 }}>
                    {l.situacao === 'incluida'
                      ? `por ${l.incluida_por}: ${l.justificativa_inclusao}` : (l.motivo || '')}
                  </td>
                  <td className="dir">
                    {l.pode_incluir && (
                      <button type="button" className="leve" onClick={() => { setAberta(l); setMsg(null) }}>
                        {aberta?.id === l.id ? 'aberta acima ↑' : 'incluir…'}
                      </button>
                    )}
                    {!l.pode_incluir && l.nota_id == null && !l.tem_xml &&
                      ['ignorada', 'pendente'].includes(l.situacao) && (
                      <span className="ajuda" title="Importada antes desta versão: o XML não ficou guardado. Importe o pacote de novo.">
                        reimporte o pacote
                      </span>
                    )}
                  </td>
                </tr>
              ))}
              {!linhas.length && (
                <tr><td colSpan={9} className="vazio">
                  {carregando ? 'carregando…' : 'nenhuma nota encontrada com esses filtros'}
                </td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </>
  )
}
