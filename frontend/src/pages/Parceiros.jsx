import React, { useEffect, useState } from 'react'
import { api } from '../api'

// Clientes e fornecedores. Toda NF-e importada (entrada ou saida, utilizada ou nao) cadastra ou
// completa a contraparte com os dados do XML; aqui da' para conferir, corrigir e criar a mao.
const VAZIO = { nome: '', cnpj: '', ie: '', uf: '', municipio: '', bairro: '', endereco: '',
                cep: '', telefone: '', email: '', papel: 'cliente', exterior: false, pais: '' }
const PAPEL = { cliente: 'cliente', fornecedor: 'fornecedor', ambos: 'cliente e fornecedor' }

export const docFormatado = (d) => {
  if (!d) return '—'
  if (d.length === 14) return d.replace(/(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})/, '$1.$2.$3/$4-$5')
  if (d.length === 11) return d.replace(/(\d{3})(\d{3})(\d{3})(\d{2})/, '$1.$2.$3-$4')
  return d
}

export default function Parceiros() {
  const [lista, setLista] = useState([])
  const [q, setQ] = useState('')
  const [papel, setPapel] = useState('')
  const [form, setForm] = useState(null)
  const [erro, setErro] = useState(null)

  const carregar = () => api.parceiros(q, { papel, limite: 1000 }).then(setLista)
  useEffect(() => { carregar() }, [papel])

  async function salvar(e) {
    e.preventDefault(); setErro(null)
    const corpo = Object.fromEntries(Object.entries(form).filter(([k]) => k !== 'id')
      .map(([k, v]) => [k, v === '' ? null : v]))
    try {
      if (form.id) await api.editarParceiro(form.id, corpo)
      else await api.criarParceiro(corpo)
      setForm(null); carregar()
    } catch (ex) {
      const d = ex.corpo?.detail
      setErro(d?.mensagem || (Array.isArray(d) ? d.map((x) => x.msg).join('; ') : 'Não foi possível salvar.'))
    }
  }

  const campo = (nome, rotulo, extra = {}) => (
    <div><label>{rotulo}</label>
      <input value={form[nome] ?? ''} onChange={(e) => setForm({ ...form, [nome]: e.target.value })} {...extra} /></div>
  )

  return (
    <>
      <div className="cartao">
        <h2>Clientes e fornecedores</h2>
        <p className="ajuda">
          Toda nota de entrada ou saída importada cadastra ou completa o cliente/fornecedor com os
          dados do XML, inclusive as notas que ficaram fora da apuração. Esse cadastro aparece na
          escolha do parceiro em Lançar nota.
        </p>
        <div className="grade g3" style={{ marginBottom: 16 }}>
          <div>
            <label>Buscar</label>
            <input value={q} onChange={(e) => setQ(e.target.value)}
                   onKeyDown={(e) => e.key === 'Enter' && carregar()}
                   placeholder="nome, CNPJ/CPF ou município · enter" />
          </div>
          <div>
            <label>Tipo</label>
            <select value={papel} onChange={(e) => setPapel(e.target.value)}>
              <option value="">todos</option><option value="cliente">clientes</option>
              <option value="fornecedor">fornecedores</option>
            </select>
          </div>
          <div style={{ display: 'flex', alignItems: 'flex-end' }}>
            <button type="button" className="leve" onClick={() => { setForm({ ...VAZIO }); setErro(null) }}>
              + novo cadastro
            </button>
          </div>
        </div>
        <div className="rolagem">
          <table>
            <thead><tr>
              <th>Nome</th><th>CNPJ/CPF</th><th>IE</th><th>Município/UF</th><th>Tipo</th><th>Origem</th><th></th>
            </tr></thead>
            <tbody>
              {lista.map((p) => (
                <tr key={p.id}>
                  <td>{p.nome}</td>
                  <td className="num">{docFormatado(p.cnpj)}</td>
                  <td className="num">{p.ie || '—'}</td>
                  <td>{[p.municipio, p.uf].filter(Boolean).join(' / ') || (p.exterior ? 'exterior' : '—')}</td>
                  <td>{PAPEL[p.papel] || '—'}</td>
                  <td>{p.status === 'do_xml' ? 'XML' : 'manual/planilha'}</td>
                  <td className="dir">
                    <button className="leve" onClick={() => { setForm({ ...VAZIO, ...p }); setErro(null) }}>editar</button>
                  </td>
                </tr>
              ))}
              {!lista.length && <tr><td colSpan={7} className="vazio">nenhum cadastro encontrado</td></tr>}
            </tbody>
          </table>
        </div>
      </div>

      {form && (
        <form className="cartao" onSubmit={salvar}>
          <h2>{form.id ? `Editar ${form.nome}` : 'Novo cadastro'}</h2>
          <div className="grade g3">
            {campo('nome', 'Nome / razão social', { required: true })}
            {campo('cnpj', 'CNPJ ou CPF')}
            {campo('ie', 'Inscrição estadual')}
          </div>
          <div className="grade g4" style={{ marginTop: 14 }}>
            {campo('endereco', 'Endereço')}
            {campo('bairro', 'Bairro')}
            {campo('municipio', 'Município')}
            {campo('uf', 'UF', { maxLength: 2 })}
          </div>
          <div className="grade g4" style={{ marginTop: 14 }}>
            {campo('cep', 'CEP')}
            {campo('telefone', 'Telefone')}
            {campo('email', 'E-mail')}
            <div><label>Tipo</label>
              <select value={form.papel || ''} onChange={(e) => setForm({ ...form, papel: e.target.value })}>
                <option value="cliente">cliente</option><option value="fornecedor">fornecedor</option>
                <option value="ambos">cliente e fornecedor</option>
              </select></div>
          </div>
          {erro && <div className="aviso erro"><b>Não salvou</b>{erro}</div>}
          <div style={{ display: 'flex', gap: 10, marginTop: 14 }}>
            <button className="acao">Salvar</button>
            <button type="button" className="leve" onClick={() => setForm(null)}>cancelar</button>
          </div>
        </form>
      )}
    </>
  )
}
