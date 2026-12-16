from __future__ import annotations

import json
import re
from time import perf_counter
from typing import Any

from langchain.agents import create_agent
from langchain.agents.middleware import (
    ModelCallLimitMiddleware,
    ToolCallLimitMiddleware,
    ToolCallRequest,
    wrap_tool_call,
)
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from pydantic import BaseModel

from auditoria import registrar_interacao
from formatacao import formatar_dados
from ferramentas.toolkit import criar_ferramentas_cliente
from memoria import (
    CHECKPOINTER,
    criar_configuracao,
    criar_thread_temporaria,
    guardar_turno,
    ler_historico,
)
from model_config import criar_modelo_ollama, modelo_efetivo
from prompts import (
    SYSTEM_PROMPT,
    SYSTEM_PROMPT_VISITANTE,
)
from roteamento import intervalos_explicitos, normalizar
from seguranca import (
    ErroSeguranca,
    validar_entrada_usuario,
    validar_entrada_visitante,
    validar_saida_agente,
)

class ErroAgenteFinanceiro(RuntimeError):
    """Erro ao criar ou executar o agente financeiro."""


class ChamadaFerramenta(BaseModel):
    nome: str
    argumentos: dict[str, Any]
    sucesso: bool
    dados: dict[str, Any] | None = None


class ContadorModelo(BaseCallbackHandler):
    def __init__(self) -> None:
        self.total = 0

    def on_chat_model_start(self, *args, **kwargs) -> None:
        self.total += 1


@wrap_tool_call
def conferir_argumentos(request: ToolCallRequest, handler):
    """Vincula argumentos interpretados aos parâmetros do turno atual."""
    pergunta = next(mensagem.text for mensagem in reversed(request.state["messages"]) if isinstance(mensagem, HumanMessage))
    chamada = request.tool_call
    args = chamada["args"]
    motivo = None
    periodos = intervalos_explicitos(pergunta)
    intervalo = (args.get("data_inicial"), args.get("data_final"))
    nome = chamada["name"]
    aceita_datas = request.tool is not None and "data_inicial" in request.tool.args
    datas_validas = all(isinstance(data, str) for data in intervalo)
    if ((aceita_datas and periodos) or any(intervalo)) and (not datas_validas or intervalo not in periodos):
        motivo = "Informe um dos intervalos explícitos da pergunta nos dois argumentos de data."
    elif (categoria := args.get("categoria")) and (
        not isinstance(categoria, str) or not re.search(rf"(?<!\w){re.escape(normalizar(categoria))}(?!\w)", normalizar(pergunta))
    ):
        motivo = "Use uma categoria citada na pergunta."
    elif nome in {"simular_conclusao_de_meta", "calcular_aporte_para_meta"}:
        motivo = "Use o simulador determinístico de aportes da interface."
    elif nome == "consultar_produtos_educativos":
        valores = {float(valor.replace(",", ".")) for valor in re.findall(r"R\$\s*([0-9]{1,9}(?:[.,][0-9]{1,2})?)(?![\d.,])", pergunta)}
        aporte = args.get("aporte_disponivel")
        if type(aporte) not in {int, float} or aporte not in valores:
            motivo = "Use um aporte informado na pergunta no formato R$ 1000,00."
    if motivo:
        return ToolMessage(content=motivo, tool_call_id=chamada["id"], name=nome, status="error")
    return handler(request)


def criar_agente_financeiro(
    cliente_id: str,
    modelo: str | None = None,
    planejamento: bool = False,
    *,
    fabrica_modelo=None,
):
    """Cria um agente com memória e ferramentas do cliente"""
    if not cliente_id or not cliente_id.strip():
        raise ValueError("cliente_id deve ser informado.")

    middleware = [ModelCallLimitMiddleware(run_limit=8), ToolCallLimitMiddleware(run_limit=8)]
    if planejamento:
        middleware.append(conferir_argumentos)
    return create_agent(
        model=(fabrica_modelo or criar_modelo_ollama)(modelo),
        tools=criar_ferramentas_cliente(cliente_id),
        system_prompt=SYSTEM_PROMPT,
        name=f"finguia-{cliente_id.lower()}",
        checkpointer=CHECKPOINTER,
        middleware=middleware,
    )

def criar_agente_visitante(modelo: str | None = None):
    """Cria um agente educativo sem acesso aos dados dos clientes."""
    return create_agent(
        model=criar_modelo_ollama(modelo),
        tools=[],
        system_prompt=SYSTEM_PROMPT_VISITANTE,
        name="finguia-visitante",
        checkpointer=CHECKPOINTER,
        middleware=[
            ModelCallLimitMiddleware(run_limit=8),
        ],
    )

def executar_pergunta(
    cliente_id: str,
    pergunta: str,
    thread_id: str | None = None,
    *,
    modelo: str | None = None,
    telemetria: dict[str, Any] | None = None,
    fabrica_modelo=None,
) -> str:
    """Executa uma pergunta com memória vinculada ao cliente."""
    if not cliente_id or not cliente_id.strip():
        raise ValueError("cliente_id deve ser informado.")
    cliente_id = cliente_id.strip().upper()
    opcoes = {"fabrica_modelo": fabrica_modelo} if fabrica_modelo else {}
    return _executar(
        criar_agente=lambda: criar_agente_financeiro(cliente_id, modelo, telemetria is not None, **opcoes),
        perfil_id=cliente_id,
        tipo_perfil="cliente",
        pergunta=pergunta,
        thread_id=thread_id,
        validador_entrada=lambda texto: validar_entrada_usuario(
            pergunta=texto,
            cliente_id=cliente_id,
        ),
        cliente_id_seguranca=cliente_id,
        modelo=modelo,
        telemetria=telemetria,
    )


def executar_pergunta_visitante(
    pergunta: str,
    thread_id: str | None = None,
    *,
    modelo: str | None = None,
) -> str:
    """Executa uma pergunta educativa com memória de visitante."""
    return _executar(
        criar_agente=lambda: criar_agente_visitante(modelo),
        perfil_id="VISITANTE",
        tipo_perfil="visitante",
        pergunta=pergunta,
        thread_id=thread_id,
        validador_entrada=validar_entrada_visitante,
        cliente_id_seguranca="VISITANTE",
        modelo=modelo,
    )

def _executar(
    *,
    criar_agente,
    perfil_id: str,
    tipo_perfil: str,
    pergunta: str,
    thread_id: str | None,
    validador_entrada,
    cliente_id_seguranca: str,
    modelo: str | None = None,
    telemetria: dict[str, Any] | None = None,
) -> str:
    inicio = perf_counter()
    resultado: dict[str, Any] | None = None
    execucao = criar_thread_temporaria(perfil_id)
    chave = (thread_id.strip(), perfil_id, modelo_efetivo(modelo)) if thread_id and thread_id.strip() else None
    contador = ContadorModelo()
    status = "erro"
    resposta_validada = None
    erro_auditoria = None
    chamadas = ()

    try:
        pergunta_validada = validador_entrada(pergunta)
        humano = HumanMessage(content=pergunta_validada, id=execucao)
        historico = ler_historico(chave) if chave else []
        config = criar_configuracao(execucao)
        config["callbacks"] = [contador]
        resposta_agente = criar_agente().invoke({"messages": [*historico, humano]}, config=config)
        mensagens = resposta_agente.get("messages", [])
        for indice, mensagem in enumerate(mensagens):
            if isinstance(mensagem, HumanMessage) and mensagem.id == humano.id:
                resultado = {"messages": mensagens[indice + 1:]}
                break
        if resultado is None:
            raise ErroAgenteFinanceiro("O agente não retornou o turno atual.")
        if telemetria is not None:
            chamadas = _chamadas_ferramentas(resultado)
        resposta_final = (
            formatar_resultados_ferramentas(resultado)
            if telemetria is not None
            else extrair_resposta_final(resultado)
        )

        resposta_validada = validar_saida_agente(
            resposta=resposta_final,
            resultado=resultado,
            cliente_id=cliente_id_seguranca,
        )

        if chave and not ha_consulta_sem_resultado(chamadas):
            guardar_turno(chave, humano, AIMessage(content=resposta_validada))
        status = "sucesso"
        return resposta_validada

    except ErroSeguranca as erro:
        status = "bloqueado"
        erro_auditoria = str(erro)
        raise

    except ErroAgenteFinanceiro as erro:
        erro_auditoria = str(erro)
        raise

    except Exception as erro:
        erro_auditoria = f"{type(erro).__name__}: {erro}"
        raise ErroAgenteFinanceiro(
            "Não foi possível executar o agente: "
            f"{erro}"
        ) from erro
    finally:
        CHECKPOINTER.delete_thread(execucao)
        if telemetria is not None:
            telemetria.update(chamadas_llm=contador.total, resultado=resultado, ferramentas=chamadas)
        else:
            registrar_interacao(
                perfil_id=perfil_id,
                tipo_perfil=tipo_perfil,
                thread_id=thread_id or execucao,
                pergunta=pergunta,
                status=status,
                duracao_ms=_duracao_ms(inicio),
                resposta=resposta_validada,
                resultado=resultado,
                erro=erro_auditoria,
                rota="agente" if tipo_perfil == "cliente" else "llm",
                chamadas_llm=contador.total,
            )

def extrair_resposta_final(
    resultado: dict[str, Any],
) -> str:
    """Retorna a última resposta textual não vazia do modelo."""
    mensagens = resultado.get("messages", [])

    if not mensagens:
        raise ErroAgenteFinanceiro(
            "O agente não retornou nenhuma mensagem."
        )

    mensagem = mensagens[-1]
    if isinstance(mensagem, AIMessage) and not mensagem.tool_calls:
        resposta = _converter_conteudo_em_texto(
            mensagem.content
        )
        if resposta:
            return resposta

    raise ErroAgenteFinanceiro(
        "O agente não produziu uma resposta textual final."
    )


def formatar_resultados_ferramentas(resultado: dict[str, Any]) -> str:
    blocos = []
    argumentos = {chamada["id"]: chamada["args"]
                  for mensagem in resultado["messages"] if isinstance(mensagem, AIMessage)
                  for chamada in mensagem.tool_calls}
    for mensagem in resultado["messages"]:
        dados = _dados_da_ferramenta(mensagem)
        if dados is None:
            continue
        titulo = (mensagem.name or "Resultado").replace("_", " ").capitalize()
        args = argumentos.get(mensagem.tool_call_id, {})
        if args.get("data_inicial") and args.get("data_final"):
            dados = {"recorte_solicitado": f"{args['data_inicial']} a {args['data_final']}", **dados}
        blocos.append(f"**{titulo}**\n\n{formatar_dados(dados)}")
    if not blocos:
        raise ErroAgenteFinanceiro("Nenhuma consulta retornou dados verificáveis. Indique a consulta e o período desejados.")
    return "\n\n".join(dict.fromkeys(blocos))


def _dados_da_ferramenta(mensagem) -> dict[str, Any] | None:
    if not isinstance(mensagem, ToolMessage) or mensagem.status == "error":
        return None
    try:
        dados = json.loads(mensagem.content) if isinstance(mensagem.content, str) else mensagem.content
    except json.JSONDecodeError:
        return None
    return dados if isinstance(dados, dict) and dados.get("fonte") else None


def _chamadas_ferramentas(resultado: dict[str, Any]) -> tuple[ChamadaFerramenta, ...]:
    mensagens = resultado["messages"]
    executadas = {mensagem.tool_call_id: dados for mensagem in mensagens
                  if (dados := _dados_da_ferramenta(mensagem)) is not None}
    return tuple(
        ChamadaFerramenta(nome=chamada["name"], argumentos=chamada["args"],
                          sucesso=chamada["id"] in executadas, dados=executadas.get(chamada["id"]))
        for mensagem in mensagens if isinstance(mensagem, AIMessage)
        for chamada in mensagem.tool_calls
    )


def ha_consulta_sem_resultado(chamadas: tuple[ChamadaFerramenta, ...]) -> bool:
    for indice, chamada in enumerate(chamadas):
        if chamada.sucesso:
            continue
        informados = {chave: valor for chave, valor in chamada.argumentos.items() if valor is not None}
        recuperada = any(
            seguinte.sucesso and seguinte.nome == chamada.nome
            and all(seguinte.argumentos.get(chave) == valor for chave, valor in informados.items())
            for seguinte in chamadas[indice + 1:]
        )
        if not recuperada:
            return True
    return False

def _converter_conteudo_em_texto(
    conteudo: Any,
) -> str:
    """Converte o conteúdo de uma mensagem para texto."""
    if isinstance(conteudo, str):
        return conteudo.strip()

    if isinstance(conteudo, list):
        partes: list[str] = []

        for bloco in conteudo:
            if isinstance(bloco, str):
                texto = bloco.strip()
            elif isinstance(bloco, dict):
                texto = str(
                    bloco.get("text", "")
                ).strip()
            else:
                texto=""

            if texto:
                partes.append(texto)

        return "\n".join(partes).strip()

    return ""

def _duracao_ms(inicio: float) -> int:
    return round((perf_counter() - inicio) * 1000)
