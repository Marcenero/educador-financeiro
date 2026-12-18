from io import BytesIO
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

import api
import dados_pessoais
import fluxo
from importacao import MAX_BYTES


PESSOAL = "/v1/pessoal"
CSV = (
    "Dia;Montante;Histórico;Categoria\n"
    "05/01/2026;100,00;Receita sintética;Serviços\n"
    "06/01/2026;-15,50;Café sintético;Alimentação\n"
    "06/01/2026;-15,50;Café sintético;Alimentação\n"
).encode()


@pytest.fixture
def cliente():
    dados_pessoais._SESSOES.clear()
    with TestClient(api.app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as cliente:
        yield cliente
    dados_pessoais._SESSOES.clear()


def _sessao(cliente):
    dono = {"X-FinGuia-Sessao": uuid4().hex * 2}
    emissao = cliente.post(f"{PESSOAL}/sessao", headers=dono)
    assert emissao.status_code == 201
    return {**dono, "X-FinGuia-Pessoal": emissao.json()["token"]}


def _enviar(cliente, sessao, conteudo=CSV, formato="csv"):
    return cliente.post(f"{PESSOAL}/arquivo", content=conteudo, headers={
        **sessao, "Content-Type": "application/octet-stream", "X-FinGuia-Formato": formato,
    })


def _previa(cliente, sessao, rascunho, mapa=None):
    return cliente.post(f"{PESSOAL}/previa", headers=sessao, json={
        "rascunho_id": rascunho, "colunas": mapa or {
            "data": "Dia", "valor": "Montante", "descricao": "Histórico", "categoria": "Categoria",
        },
    })


def _confirmar(cliente, sessao, previa):
    return cliente.post(f"{PESSOAL}/confirmacao", headers=sessao, json={"previa_id": previa})


def _xlsx(valor):
    livro = Workbook()
    aba = livro.active
    aba.append(["Data", "Valor", "Descrição"])
    aba.append(["07/01/2026", valor, "Amostra sintética XLSX"])
    arquivo = BytesIO()
    livro.save(arquivo)
    livro.close()
    return arquivo.getvalue()


def teste_fluxo_csv_com_mapeamento_confirmacao_paginacao_e_isolamento(cliente):
    sessao, outra = _sessao(cliente), _sessao(cliente)
    arquivo = _enviar(cliente, sessao)
    assert arquivo.status_code == 201
    rascunho = arquivo.json()["id"]
    assert arquivo.json()["sugeridas"]["valor"] == "Montante"
    assert "data" in arquivo.json()["obrigatorios"]
    assert _previa(cliente, outra, rascunho).status_code == 409
    assert _previa(cliente, sessao, rascunho, {"data": "Dia", "valor": "Dia"}).status_code == 422
    previa = _previa(cliente, sessao, rascunho).json()
    assert previa["possiveis_duplicatas"] == 2
    assert previa["amostra"][1]["valor"] == 15.5
    assert previa["amostra"][1]["tipo"] == "saida"
    assert cliente.get(f"{PESSOAL}/estado", headers=sessao).json()["dataset_id"] is None
    estado = _confirmar(cliente, sessao, previa["id"]).json()
    assert _confirmar(cliente, sessao, previa["id"]).json() == estado
    assert estado["rascunho_id"] is None and estado["movimentacoes"] == 3
    id_dados = {"dataset_id": estado["dataset_id"]}
    painel = cliente.post(f"{PESSOAL}/painel", headers=sessao, json=id_dados)
    assert painel.status_code == 200, painel.text
    assert painel.headers["Cache-Control"] == "no-store"
    assert painel.json()["resumo"]["saldo"] == 69
    categoria = cliente.post(f"{PESSOAL}/categoria", headers=sessao, json={**id_dados, "categoria": "Alimentação"})
    assert categoria.json()["valor_total"] == 31
    lista = cliente.post(f"{PESSOAL}/transacoes", headers=sessao, json={
        **id_dados, "inicio": "2026-01-06", "descricao": "cafe", "categoria": "Alimentação",
        "tipo": "saida", "tamanho": 1, "pagina": 2, "ordem": "valor", "direcao": "asc",
    }).json()
    assert lista["total"] == 2 and lista["despesas"] == 31
    assert lista["itens"][0]["linha"] == 3 and lista["itens"][0]["possivel_duplicidade"]
    assert cliente.post(f"{PESSOAL}/painel", headers=outra, json=id_dados).status_code == 409
    falsificada = {**sessao, "X-FinGuia-Sessao": outra["X-FinGuia-Sessao"]}
    assert cliente.post(f"{PESSOAL}/painel", headers=falsificada, json=id_dados).status_code == 401
    assert cliente.get(f"{PESSOAL}/estado", headers={"X-FinGuia-Sessao": sessao["X-FinGuia-Sessao"]}).status_code == 422
    assert cliente.get("/v1/clientes/CLI-0001/painel").json()["resumo"]["saldo"] == 9548.39


def teste_revisao_paginada_privada_atualiza_indicadores(cliente):
    a, b = _sessao(cliente), _sessao(cliente)
    conteudo = (CSV + b"07/01/2026;-12;Supermercdo;\n" * 13 +
                b"08/01/2026;-8;TED conta;\n09/01/2026;-3;Cinema;Sem categoria\n")
    arquivo = _enviar(cliente, a, conteudo).json()["id"]
    previa = _previa(cliente, a, arquivo).json()
    assert previa["amostra"][0]["categoria"] == "Serviços"
    assert previa["amostra"][3]["origem"] == "similaridade"
    assert previa["pendentes"] == 1 and previa["paginas"] == 2
    rota = f"{PESSOAL}/revisao"
    pedido = {"previa_id": previa["id"], "pagina": 2}
    pagina = cliente.post(rota, headers=a, json=pedido).json()
    assert pagina["amostra"][-1]["origem"] == "arquivo"
    assert pagina["amostra"][1]["revisao"]
    pedido["correcao"] = {"linha": 17, "categoria": "  Cursos  "}
    assert cliente.post(rota, headers=b, json=pedido).status_code == 409
    assert cliente.post(rota, headers=a, json={**pedido, "correcao": {"linha": 17, "categoria": " "}}).status_code == 422
    nova = cliente.post(rota, headers=a, json=pedido).json()
    assert nova["amostra"][1]["origem"] == "manual" and nova["pendentes"] == 0
    assert _confirmar(cliente, a, previa["id"]).status_code == 409
    assert _previa(cliente, a, arquivo).json()["id"] == nova["id"]
    assert _confirmar(cliente, a, nova["id"]).status_code == 200
    assert cliente.post(rota, headers=a, json={"previa_id": nova["id"]}).status_code == 409
    painel = cliente.post(f"{PESSOAL}/painel", headers=a, json={"dataset_id": nova["id"]}).json()
    assert painel["categorias"]["cursos"] == 8
    assert painel["categorias"]["alimentacao"] == 187
    assert painel["resumo"]["saldo"] == -98


def teste_xlsx_valido_e_recusa_de_conteudo_e_tamanho(cliente):
    sessao = _sessao(cliente)
    assert _enviar(cliente, sessao, b"x" * (MAX_BYTES + 1)).status_code == 413
    assert _enviar(cliente, sessao, b"arquivo falso", "xlsx").status_code == 422
    assert _enviar(cliente, sessao, _xlsx("=1+1"), "xlsx").status_code == 422
    invalido = _enviar(cliente, sessao, b"Data,Valor\n2026-01-01,lixo")
    assert invalido.status_code == 201
    erro = _previa(cliente, sessao, invalido.json()["id"], {"data": "Data", "valor": "Valor"})
    assert erro.status_code == 422 and "Movimentação 1" in erro.json()["detail"]
    valido = _enviar(cliente, sessao, _xlsx(19.50), "xlsx")
    assert valido.status_code == 201
    previa = _previa(cliente, sessao, valido.json()["id"], {
        "data": "Data", "valor": "Valor", "descricao": "Descrição",
    })
    assert previa.json()["amostra"][0]["valor"] == 19.50
    assert _confirmar(cliente, sessao, previa.json()["id"]).status_code == 200


def teste_plano_pessoal_isolado_e_descartado(cliente, monkeypatch):
    monkeypatch.setattr("dialogos._gerar", lambda *a: pytest.fail("Envio pessoal"))
    sessao = _sessao(cliente)
    previa = _previa(cliente, sessao, _enviar(cliente, sessao).json()["id"]).json()
    dataset = _confirmar(cliente, sessao, previa["id"]).json()["dataset_id"]
    def enviar(texto, revisao=None):
        return cliente.post(f"{PESSOAL}/conversa", headers=sessao, json={
            "dataset_id": dataset, "id": str(uuid4()), "pergunta": texto, "revisao": revisao})
    assert enviar("/plano metas").json()["planejamento"]["estado"] == "recusado"
    rev = enviar("/plano-ia saldo e despesas").json()["planejamento"]["revisao"]
    assert enviar("confirmar", str(uuid4())).status_code == 409
    resposta = enviar("confirmar", rev).json()["resposta"]
    assert resposta["chamadas_llm"] == 0 and resposta["ferramentas"][0]["dados"]["saldo"] == 69
    rev = enviar("/plano meta").json()["planejamento"]["revisao"]
    assert cliente.delete(f"{PESSOAL}/conversa", params={"dataset_id": dataset}, headers=sessao).status_code == 204
    assert enviar("100", rev).status_code == 409


def teste_assistente_sem_modelo_e_descarte_em_troca_de_dataset(cliente, monkeypatch):
    sessao = _sessao(cliente)
    previa = _previa(cliente, sessao, _enviar(cliente, sessao).json()["id"]).json()
    dataset = _confirmar(cliente, sessao, previa["id"]).json()["dataset_id"]
    def proibir(*args, **kwargs):
        raise AssertionError("Chamou modelo com dados pessoais")
    monkeypatch.setattr(fluxo, "criar_modelo_ollama", proibir)
    monkeypatch.setattr(fluxo, "executar_pergunta", proibir)
    for pergunta, rota in [("/saldo", "direta"), ("/explicar saldo", "esclarecimento"),
                            ("/agente consulte CLI-0001", "bloqueada"), ("O que é liquidez?", "conhecimento")]:
        retorno = cliente.post(f"{PESSOAL}/conversa", headers=sessao, json={
            "dataset_id": dataset, "id": str(uuid4()), "pergunta": pergunta,
        })
        assert retorno.status_code == 200
        resposta = retorno.json()["resposta"]
        assert resposta["rota"] == rota and resposta["chamadas_llm"] == 0
        if rota == "direta":
            assert resposta["dados"]["saldo"] == 69
    novo = _previa(cliente, sessao, _enviar(cliente, sessao).json()["id"]).json()
    assert len(cliente.get(f"{PESSOAL}/conversa", params={"dataset_id": dataset}, headers=sessao).json()) == 4
    assert _confirmar(cliente, sessao, novo["id"]).status_code == 200
    assert cliente.get(f"{PESSOAL}/conversa", params={"dataset_id": dataset}, headers=sessao).status_code == 409
    assert cliente.get(f"{PESSOAL}/conversa", params={"dataset_id": novo["id"]}, headers=sessao).json() == []
    assert cliente.delete(f"{PESSOAL}/dados", headers=sessao).status_code == 204
    assert cliente.get(f"{PESSOAL}/estado", headers=sessao).json()["dataset_id"] is None


def teste_expiracao_descarta_rascunho_e_revoga_sessao(cliente, monkeypatch):
    tempo = [100.]
    monkeypatch.setattr(dados_pessoais, "monotonic", lambda: tempo[0])
    monkeypatch.setattr("api_pessoal.monotonic", lambda: tempo[0])
    sessao = _sessao(cliente)
    assert _enviar(cliente, sessao).status_code == 201
    assert cliente.get(f"{PESSOAL}/estado", headers=sessao).json()["segundos_restantes"] == dados_pessoais.VIDA_RASCUNHO
    tempo[0] += dados_pessoais.VIDA_RASCUNHO + 1
    dados_pessoais.expirar()
    assert cliente.get(f"{PESSOAL}/estado", headers=sessao).json()["rascunho_id"] is None
    novo = _previa(cliente, sessao, _enviar(cliente, sessao).json()["id"]).json()
    assert _confirmar(cliente, sessao, novo["id"]).status_code == 200
    tempo[0] += dados_pessoais.INATIVIDADE - 1
    assert cliente.get(f"{PESSOAL}/estado", headers=sessao).json()["segundos_restantes"] == 1
    tempo[0] += 2
    dados_pessoais.expirar()
    assert cliente.get(f"{PESSOAL}/estado", headers=sessao).status_code == 401
    assert not dados_pessoais._SESSOES


def teste_erro_de_contrato_nao_repete_dados_ou_credencial(cliente):
    marcador = "identificador-sintetico-invalido"
    retorno = cliente.post(f"{PESSOAL}/conversa", headers={
        **_sessao(cliente), "X-FinGuia-Pessoal": marcador,
    }, json={"pergunta": marcador, "dataset_id": marcador})
    assert retorno.status_code == 422
    assert marcador not in retorno.text
    assert retorno.headers["Cache-Control"] == "no-store"


def teste_duas_importacoes_ativas_nao_compartilham_historico_ou_exclusao(cliente):
    a, b = _sessao(cliente), _sessao(cliente)
    ids = []
    for sessao, arquivo in [(a, CSV), (b, CSV.replace(b"100,00", b"500,00"))]:
        previa = _previa(cliente, sessao, _enviar(cliente, sessao, arquivo).json()["id"]).json()
        ids.append(_confirmar(cliente, sessao, previa["id"]).json()["dataset_id"])
    pedido = {"id": str(uuid4()), "dataset_id": ids[0], "pergunta": "/saldo"}
    assert cliente.post(f"{PESSOAL}/conversa", headers=a, json=pedido).status_code == 200
    params = {"dataset_id": ids[0]}
    for metodo in (cliente.get, cliente.delete):
        assert metodo(f"{PESSOAL}/conversa", headers=b, params=params).status_code == 409
    assert len(cliente.get(f"{PESSOAL}/conversa", headers=a, params=params).json()) == 1
    assert cliente.delete(f"{PESSOAL}/dados", headers=a).status_code == 204
    assert cliente.post(f"{PESSOAL}/painel", headers=b, json={"dataset_id": ids[1]}).json()["resumo"]["saldo"] == 469


def teste_periodo_pessoal_com_esclarecimento_e_limpeza(cliente):
    sessao = _sessao(cliente)
    previa = _previa(cliente, sessao, _enviar(cliente, sessao).json()["id"]).json()
    dataset = _confirmar(cliente, sessao, previa["id"]).json()["dataset_id"]
    params = {"dataset_id": dataset}
    rota = f"{PESSOAL}/conversa"

    def enviar(pergunta):
        return cliente.post(rota, headers=sessao, json={**params, "id": str(uuid4()), "pergunta": pergunta}).json()

    assert enviar("/saldo de 2026-01-06 a")["resposta"]["status"] == "esclarecimento"
    assert enviar("de 2026-01-06 a 2026-01-06")["resposta"]["dados"]["saldo"] == -31
    assert cliente.delete(rota, params=params, headers=sessao).status_code == 204
    assert cliente.get(rota, params=params, headers=sessao).json() == []
    assert enviar("/saldo")["resposta"]["dados"]["saldo"] == 69


def teste_transacoes_sinteticas_e_simuladores(cliente):
    lista = cliente.post("/v1/clientes/CLI-0001/transacoes", json={"tamanho": 2, "tipo": "saida"})
    assert lista.status_code == 200, lista.text
    assert len(lista.json()["itens"]) == 2
    assert lista.json()["receitas"] == 0
    prazo = cliente.post("/v1/simulador/prazo", json={"valor_meta": 1200, "valor_atual": 200, "aporte_mensal": 300})
    assert prazo.json()["meses_estimados"] == 4
    aporte = cliente.post("/v1/simulador/aporte", json={"valor_meta": 1200, "valor_atual": 200, "meses_restantes": 4})
    assert aporte.json()["aporte_mensal_necessario"] == 250
