"""Contratos fechados para planejamento de leitura e simulação."""
from __future__ import annotations

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator

from intencoes import interpretar
from roteamento import ParametrosConsulta, SimulacaoAporte, SimulacaoPrazo, periodo, normalizar

Ferramenta = Literal["metas", "dividas", "divida-taxa", "orcamento", "saldo", "receitas",
                     "despesas", "comparacao", "simulacao", "categorias", "recorrentes"]
Campo = Literal["objetivo", "valor_meta", "valor_atual", "contribuicao", "criterio",
                "primeiro", "segundo", "confirmacao"]
PERGUNTAS = {
    "objetivo": "Qual é o objetivo? Escolha orçamento, metas, dívidas, comparar ou simular meta.",
    "valor_meta": "Qual é o valor da meta em reais?",
    "valor_atual": "Quanto já está guardado em reais? Informe 0 se ainda não começou.",
    "contribuicao": "Qual é o prazo ou aporte mensal? Use “6 meses” ou “aporte 200”.",
    "criterio": "Qual indicador deseja comparar? Saldo, receitas ou despesas?",
    "primeiro": "Qual é o primeiro período? Por exemplo, janeiro de 2026.",
    "segundo": "Qual é o segundo período? Por exemplo, fevereiro de 2026.",
    "confirmacao": "Confirma o plano? Responda “confirmar”, corrija os parâmetros ou cancele.",
}
MOEDA = r"(?:r\$ ?)?(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d{1,2})?"


class Contrato(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class Restricoes(Contrato):
    prioridade: Ferramenta | None = None
    limite_mensal: float | None = Field(default=None, gt=0, le=1e9)


class Objetivo(Contrato):
    consultas: tuple[ParametrosConsulta, ...] = Field(default=(), max_length=4)
    tipo: Literal["aberto", "simulacao", "comparacao", "consultas"] = "aberto"
    valor_meta: float | None = Field(default=None, gt=0, le=1e9)
    valor_atual: float | None = Field(default=None, ge=0, le=1e9)
    aporte: float | None = Field(default=None, ge=.01, le=1e9)
    meses: int | None = Field(default=None, ge=1, le=1200, strict=True)
    criterio: Literal["saldo", "receitas", "despesas"] | None = None
    primeiro: str | None = Field(default=None, max_length=80)
    segundo: str | None = Field(default=None, max_length=80)
    restricoes: Restricoes = Restricoes()
    referencia: date = Field(default_factory=date.today)
    experimental: bool = False

    @model_validator(mode="after")
    def conferir(self):
        if self.aporte and self.meses:
            raise ValueError("Escolha prazo ou aporte.")
        if self.tipo != "simulacao" and any(v is not None for v in (
                self.valor_meta, self.valor_atual, self.aporte, self.meses, self.restricoes.limite_mensal)):
            raise ValueError("Valores incompatíveis.")
        if self.tipo != "comparacao" and (self.criterio or self.primeiro or self.segundo):
            raise ValueError("Comparação incompatível.")
        if self.tipo != "consultas" and self.restricoes.prioridade:
            raise ValueError("Prioridade exige várias consultas.")
        if (self.tipo == "consultas") != bool(self.consultas):
            raise ValueError("Consultas ausentes ou incompatíveis.")
        if self.aporte and self.restricoes.limite_mensal and self.aporte > self.restricoes.limite_mensal:
            raise ValueError("Aporte acima do limite.")
        for item in [self.primeiro, self.segundo]:
            if item:
                periodo(item, self.referencia)
        if self.primeiro and self.segundo and periodo(self.primeiro, self.referencia) == periodo(self.segundo, self.referencia):
            raise ValueError("Períodos iguais.")
        return self

    def faltam(self) -> tuple[Campo, ...]:
        if self.tipo == "aberto":
            return ("objetivo",)
        if self.tipo == "simulacao":
            campos = [k for k in ("valor_meta", "valor_atual") if getattr(self, k) is None]
            if not self.aporte and not self.meses:
                campos.append("contribuicao")
            return tuple(campos)
        if self.tipo == "comparacao":
            return tuple(k for k in ("criterio", "primeiro", "segundo") if not getattr(self, k))
        return ()

    def parametros(self):
        if self.faltam():
            return ()
        if self.tipo == "comparacao":
            return (ParametrosConsulta(operacao="comparacao", criterio=self.criterio,
                    segundo_periodo=periodo(self.segundo, self.referencia),
                    **periodo(self.primeiro, self.referencia).model_dump()),)
        if self.tipo == "simulacao":
            base = dict(valor_meta=self.valor_meta, valor_atual=self.valor_atual)
            sim = (SimulacaoPrazo(**base, aporte_mensal=self.aporte) if self.aporte
                   else SimulacaoAporte(**base, meses_restantes=self.meses))
            return (ParametrosConsulta(operacao="simulacao", simulacao=sim),)
        return self.consultas


class Etapa(Contrato):
    id: int = Field(ge=1, le=4, strict=True)
    ferramenta: Ferramenta
    argumentos: ParametrosConsulta
    depende: tuple[StrictInt, ...] = Field(default=(), max_length=3)

    @model_validator(mode="after")
    def conferir(self):
        if self.argumentos.operacao != self.ferramenta or self.argumentos.explicar:
            raise ValueError("Operação não autorizada.")
        return self


class Plano(Contrato):
    etapas: tuple[Etapa, ...] = Field(min_length=1, max_length=4)

    @model_validator(mode="after")
    def conferir(self):
        anteriores = set()
        for e in self.etapas:
            if e.id in anteriores or not set(e.depende) <= anteriores or len(set(e.depende)) != len(e.depende):
                raise ValueError("Dependência ausente, repetida ou cíclica.")
            anteriores.add(e.id)
        if len({e.argumentos for e in self.etapas}) != len(self.etapas):
            raise ValueError("Etapa repetida.")
        return self


def construir(obj: Objetivo, pessoal=False):
    prioridade = obj.restricoes.prioridade
    itens = sorted(obj.parametros(), key=lambda p: p.operacao != prioridade)
    if prioridade and (not itens or itens[0].operacao != prioridade):
        raise ValueError("Prioridade fora do plano.")
    if pessoal and any(p.operacao in ("dividas", "divida-taxa", "metas") for p in itens):
        raise ValueError("Cadastro sintético indisponível.")
    return Plano(etapas=tuple(Etapa(id=i, ferramenta=p.operacao, argumentos=p,
                                   depende=(1,) if prioridade and i > 1 else ())
                              for i, p in enumerate(itens, 1)))


class Referencia(Contrato):
    id: StrictInt = Field(ge=1, le=4)
    ferramenta: Ferramenta
    depende: list[StrictInt] = Field(max_length=3)


class Proposta(Contrato):
    """Plano simbólico sem argumentos financeiros livres."""
    etapas: list[Referencia] = Field(min_length=1, max_length=4)

    def vincular(self, base: Plano):
        autorizadas = {e.id: e for e in base.etapas}
        if sorted(e.id for e in self.etapas) != sorted(autorizadas):
            raise ValueError("Cobertura ou referência inválida.")
        etapas = []
        for ref in self.etapas:
            e = autorizadas[ref.id]
            if ref.ferramenta != e.ferramenta or tuple(ref.depende) != e.depende:
                raise ValueError("Ferramenta ou dependência não autorizada.")
            etapas.append(e)
        return Plano(etapas=tuple(etapas))


def dinheiro(t):
    if not re.fullmatch(MOEDA, t):
        raise ValueError("Valor inválido.")
    return float(t.removeprefix("r$").replace(".", "").replace(",", "."))


def iniciar(texto, experimental=False):
    t = normalizar(texto).rstrip("?.!")
    base = dict(experimental=experimental)
    if not t:
        return Objetivo(**base)
    if m := re.fullmatch(rf"(?:(?:simular|simule) )?(?:uma )?meta(?: de ({MOEDA}))?(?: com ({MOEDA}) guardados)?|simular|simulacao", t):
        return Objetivo(**base, tipo="simulacao", valor_meta=dinheiro(m[1]) if m[1] else None,
                        valor_atual=dinheiro(m[2]) if m[2] else None)
    if ";" not in t and (m := re.fullmatch(
        r"(?:compare|comparar|comparacao)(?: (?:o |as )?(saldo|receitas|despesas))?(?: (.+?))?", t
    )):
        dados = dict(tipo="comparacao", criterio=m[1])
        if m[2]:
            partes = re.split(" com | versus ", m[2], maxsplit=1)
            dados["primeiro"] = partes[0]
            if len(partes) == 2:
                dados["segundo"] = partes[1]
        return Objetivo(**base, **dados)
    campos = re.split(r" *; *", t)
    opcoes = {}
    consultas = []
    for parte in campos:
        if m := re.fullmatch(r"(prioridade|limite) (.+)", parte):
            if m[1] in opcoes:
                raise ValueError("Restrições contraditórias.")
            opcoes[m[1]] = m[2]
            continue
        p = interpretar(parte, conteudos=[]).parametros
        if p and p.simulacao and len(campos) == 1:
            s = p.simulacao
            return Objetivo(**base, tipo="simulacao", valor_meta=s.valor_meta, valor_atual=s.valor_atual,
                            aporte=getattr(s, "aporte_mensal", None), meses=getattr(s, "meses_restantes", None))
        if p and p.operacao == "indicadores":
            consultas.extend(ParametrosConsulta(operacao=i, inicio=p.inicio, fim=p.fim) for i in p.indicadores)
        elif p:
            consultas.append(p)
        else:
            for trecho in parte.split(" e "):
                trecho = re.sub(r"^(?:meu |minhas )?", "", trecho)
                trecho = re.sub(r"^(orcamento|metas|dividas|saldo|receitas|despesas|divida-taxa)\b", r"/\1", trecho)
                p = interpretar(trecho, conteudos=[]).parametros
                if not p:
                    raise ValueError("Objetivo não reconhecido.")
                consultas.append(p)
    if "limite" in opcoes:
        raise ValueError("Use limite durante a simulação.")
    return Objetivo(**base, tipo="consultas", consultas=tuple(consultas),
                    restricoes=Restricoes(prioridade=opcoes.get("prioridade")))


def atualizar(obj, texto):
    t = normalizar(texto).rstrip("?.!")
    if obj.tipo == "aberto":
        return iniciar(t, obj.experimental)
    dados = obj.model_dump()
    if t.startswith("prioridade "):
        dados["restricoes"]["prioridade"] = t[11:]
    elif t.startswith("limite "):
        dados["restricoes"]["limite_mensal"] = dinheiro(t[7:])
    elif obj.tipo == "simulacao":
        if m := re.fullmatch(r"(?:corrigir )?(meta|guardado|guardados|aporte|prazo) (.+)", t):
            campo, t = m.groups()
        else:
            campo = next(iter(obj.faltam()), "")
        if campo in ("meta", "valor_meta"):
            dados["valor_meta"] = dinheiro(t)
        elif campo in ("guardado", "guardados", "valor_atual"):
            dados["valor_atual"] = dinheiro(t)
        elif campo in ("prazo", "contribuicao") and re.fullmatch(r"\d+ meses?", t):
            dados.update(meses=int(t.split()[0]), aporte=None)
        elif campo == "aporte":
            dados.update(aporte=dinheiro(t), meses=None)
        else:
            raise ValueError("Informe prazo ou aporte.")
    elif obj.tipo == "comparacao":
        m = re.fullmatch("(?:corrigir )?(criterio|primeiro|segundo) (.+)", t)
        campo, valor = m.groups() if m else (next(iter(obj.faltam()), ""), t)
        dados[campo] = valor
    else:
        raise ValueError("Mude a prioridade ou o objetivo.")
    return Objetivo.model_validate(dados)
