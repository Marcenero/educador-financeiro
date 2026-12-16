from pathlib import Path
import sys

from agent import ChamadaFerramenta
from fluxo import Resposta

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.medir_metricas import Caso, FerramentaEsperada, avaliar, resumir


def teste_avaliacao_compara_campo_sinal_e_status():
    caso = Caso("sinal", "/saldo", "direta", esperado={"saldo": -25.0})
    respostas = [
        Resposta(texto="Saldo positivo; outro valor -25,00", rota="direta", dados={"saldo": 25.0}),
        Resposta(texto="Saldo -25,00", rota="direta", status="erro", dados={"saldo": -25}),
        Resposta(texto="Saldo -25,00", rota="direta", dados={"saldo": -25}),
    ]
    resumo = resumir([avaliar(caso, resposta) for resposta in respostas])
    assert resumo["numericos"] == {"acertos": 1, "total": 3}
    assert resumo["casos_aprovados"] == 1
    assert resumo["percentual_resolvido_sem_llm"] == 33.33


def teste_planejamento_confere_argumentos_e_valores_de_cada_chamada():
    nome = "consultar_gasto_de_categoria"
    jan = {"data_inicial": "2026-01-01", "data_final": "2026-01-31", "categoria": "alimentacao"}
    fev = {"data_inicial": "2026-02-01", "data_final": "2026-02-28", "categoria": "alimentacao"}
    caso = Caso("categoria em dois períodos", "/agente alimentação", "agente", chamadas_minimas=1,
                ferramentas=(FerramentaEsperada(nome, jan, {"valor_total": 25}),
                             FerramentaEsperada(nome, fev, {"valor_total": 50})))
    janeiro = ChamadaFerramenta(nome=nome, argumentos={**jan, "categoria": "Alimentação"},
                               dados={"valor_total": 25}, sucesso=True)
    fevereiro = ChamadaFerramenta(nome=nome, argumentos=fev, dados={"valor_total": 50}, sucesso=True)
    resposta = Resposta(texto="Resposta", rota="agente", chamadas_llm=2, ferramentas=(janeiro, fevereiro))
    assert not avaliar(caso, resposta).falhas
    incompleta = resposta.model_copy(update={"ferramentas": (janeiro, janeiro)})
    medicao = avaliar(caso, incompleta)
    assert medicao.acertos_numericos == 1 and medicao.total_numericos == 2
    assert any("argumentos" in falha for falha in medicao.falhas)
    assert "ferramenta bem-sucedida fora do plano esperado" in medicao.falhas
