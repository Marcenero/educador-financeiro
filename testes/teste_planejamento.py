from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import uuid4

import pytest
from fastapi import HTTPException

import conversas_http as http
import dialogos
from dialogos import Dialogo, RevisaoInvalida
from fluxo import Contexto, Solicitacao
from planos import Proposta, Plano, construir, iniciar


def turno(d, t, ctx=None, cliente="CLI-0001"):
    pedido = Solicitacao(modo="demonstracao", cliente_id=cliente, pergunta=t)
    return d.processar(pedido, ctx or Contexto(), d.revisao)


def teste_checkpoint_correcao_reenvio_e_limite():
    d = Dialogo()
    primeiro = turno(d, "/plano meta de 1200")
    assert primeiro.progresso.pendencias == ("valor_atual", "contribuicao")
    assert d.motor.get_state(d.config).next == ("aguardar",)
    anterior = d.revisao
    turno(d, "100")
    with pytest.raises(RevisaoInvalida):
        d.processar(Solicitacao(modo="demonstracao", cliente_id="CLI-0001", pergunta="100"), Contexto(), anterior)
    turno(d, "corrigir guardado 200")
    turno(d, "limite 200")
    assert turno(d, "aporte 300").progresso.pendencias == ("contribuicao",)
    assert turno(d, "4 meses").progresso.pendencias == ("confirmacao",)
    final = turno(d, "confirmar")
    assert final.resposta.ferramentas[0].dados["aporte_mensal_necessario"] == 250
    assert "ultrapassa" in final.resposta.texto
    assert d.revisao is d.motor is None


def teste_contexto_cancelar_mudar_reiniciar():
    d = Dialogo()
    turno(d, "/plano")
    turno(d, "comparar despesas")
    turno(d, "janeiro de 2026")
    assert turno(d, "janeiro de 2026").progresso.pendencias == ("segundo",)
    with pytest.raises(RevisaoInvalida):
        turno(d, "fevereiro de 2026", cliente="CLI-0002")
    with pytest.raises(RevisaoInvalida):
        turno(d, "fevereiro de 2026", Contexto(modelo="outro"))
    assert turno(d, "/plano meta").progresso.objetivo.primeiro is None
    assert turno(d, "reiniciar").progresso.pendencias == ("objetivo",)
    assert turno(d, "cancelar").progresso.estado == "cancelado"
    assert d.motor is None


def teste_limite_de_perguntas():
    d = Dialogo()
    turno(d, "/plano")
    for _ in range(dialogos.LIMITE - 1):
        r = turno(d, "???")
    assert r.progresso.estado == "cancelado" and d.motor is None


@pytest.mark.parametrize("pedido", ["metas e metas", "saldo e transferir dinheiro",
    "dividas; prioridade metas", "metas e dívidas; prioridade metas; prioridade dívidas",
    "saldo e receitas e despesas e metas e dívidas", "comparar despesas janeiro de 2026 com janeiro de 2026"])
def teste_rejeita_antes_de_executar(monkeypatch, pedido):
    monkeypatch.setattr(dialogos, "executar_consulta", lambda *a: pytest.fail("execução indevida"))
    assert turno(Dialogo(), "/plano " + pedido).progresso.estado == "recusado"


def teste_dependencias_e_ciclos():
    plano = construir(iniciar("metas e dívidas; prioridade dívidas"))
    assert plano.etapas[0].ferramenta == "dividas"
    etapas = [e.model_dump(exclude={"argumentos"}) for e in plano.etapas]
    assert Proposta(etapas=etapas).vincular(plano) == plano
    for proposta in (etapas[:1], etapas*2, etapas[::-1], [etapas[0], dict(etapas[1], ferramenta="saldo")]):
        with pytest.raises(ValueError):
            Proposta(etapas=proposta).vincular(plano)
    invalido = plano.model_dump(mode="json")
    invalido["etapas"][0]["depende"] = [2]
    with pytest.raises(ValueError):
        Plano.model_validate(invalido)
    with pytest.raises(ValueError):
        Proposta.model_validate_json('{"ids":[1,2],"ferramenta":"pagar"}', strict=True)


@pytest.mark.parametrize("falha", ["offline", "adulterado"])
def teste_fallback_nao_executa_proposta_invalida(monkeypatch, falha):
    def propor(base, tag, chamadas):
        if falha == "offline":
            raise OSError()
        chamadas.append(1)
        return construir(iniciar("dividas"))
    monkeypatch.setattr(dialogos, "_gerar", propor)
    d, ctx = Dialogo(), Contexto(modelo="teste:1", suporta_ferramentas=True)
    assert not turno(d, "/plano-ia saldo", ctx).resposta.ferramentas
    retorno = turno(d, "confirmar", ctx)
    assert retorno.progresso.origem == "fallback"
    assert [f.nome for f in retorno.resposta.ferramentas] == ["saldo"]
    assert retorno.resposta.ferramentas[0].dados["saldo"] == 9548.39


def teste_resultado_numerico_inconsistente(monkeypatch):
    original = dialogos.executar_consulta
    def adulterar(pedido, p, ctx):
        resultado = original(pedido, p, ctx)
        if p.operacao == "saldo":
            resultado["dados"]["saldo"] += 1
        return resultado
    monkeypatch.setattr(dialogos, "executar_consulta", adulterar)
    d = Dialogo()
    turno(d, "/plano receitas e despesas e saldo")
    final = turno(d, "confirmar")
    assert final.progresso.estado == "parcial"
    assert final.progresso.realizadas == (1, 2)
    assert final.resposta.ferramentas[-1].dados is None


def teste_parcial_e_dependencia(monkeypatch):
    original = dialogos.executar_consulta
    def consultar(pedido, p, ctx):
        if p.operacao == "saldo":
            return {"dados": {"saldo": 99}, "fontes": ("fonte falsa",)}
        return original(pedido, p, ctx)
    monkeypatch.setattr(dialogos, "executar_consulta", consultar)
    for sufixo, esperado in [("", "parcial"), ("; prioridade saldo", "falhou")]:
        d = Dialogo()
        turno(d, "/plano saldo e dividas" + sufixo)
        r = turno(d, "confirmar")
        assert r.progresso.estado == esperado
        assert not r.resposta.ferramentas[0].dados
        assert len(r.resposta.ferramentas) == (1 if sufixo else 2)


def teste_concorrencia_expiracao_e_reenvio(monkeypatch):
    dono = uuid4().hex
    escopo = http.EscopoConversa(modo="demonstracao", cliente_id="CLI-0001")
    cid = http.criar(dono, escopo).id
    d = http._CONVERSAS[cid].dialogo
    def enviar(pedido):
        return http.enviar(dono, cid, pedido, lambda *a: pytest.fail("rota inesperada"))
    inicio = enviar(http.PedidoTurno(id=uuid4(), pergunta="/plano metas e dividas"))
    pedido = http.PedidoTurno(id=uuid4(), pergunta="confirmar", revisao=inicio.planejamento.revisao)
    entrou, soltar = Event(), Event()
    original = dialogos.executar_consulta
    def lento(*args):
        entrou.set()
        assert soltar.wait(5)
        return original(*args)
    monkeypatch.setattr(dialogos, "executar_consulta", lento)
    with ThreadPoolExecutor(1) as pool:
        futuro = pool.submit(enviar, pedido)
        try:
            assert entrou.wait(5)
            with pytest.raises(HTTPException) as erro:
                enviar(pedido)
            assert erro.value.status_code == 409
        finally:
            soltar.set()
        concluido = futuro.result()
        assert enviar(pedido) == concluido
    enviar(http.PedidoTurno(id=uuid4(), pergunta="/plano meta"))
    assert d.motor
    http._CONVERSAS[cid].acesso -= http._INATIVIDADE + 1
    with pytest.raises(HTTPException):
        http.ler(dono, cid)
    assert d.motor is None


def teste_avaliacao_offline():
    from avaliacao_planos import avaliar, corpus
    assert len(set(c["id"] for c in corpus())) == len(corpus())
    r = avaliar()["estrategias"]["Interativo"]["metricas"]
    assert r["integral"] == r["positivos"] == 5
    assert r["acertos"] == r["numeros"] == 7
    assert r["abstencao"] == 3 and r["retido"] == 2
    assert r["chamadas"] == r["suposicao"] == r["omissoes"] == 0
