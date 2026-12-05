"""Contrato de leitura de linguagem. As transições continuam nos respectivos fluxos."""

from typing import Literal

from pydantic import BaseModel, Field, ValidationError


def literal_quote(quote, sources):
    return isinstance(quote, str) and bool(quote.strip()) and any(quote in source for source in sources)


class Proposal(BaseModel):
    acao: str = Field(min_length=1, max_length=80)
    trecho: str = Field(min_length=1, max_length=500)

    @classmethod
    def grounded(cls, raw, sources):
        try:
            proposal = cls.model_validate(raw)
        except ValidationError:
            return None
        return proposal if literal_quote(proposal.trecho, sources) else None


class Interpretation(BaseModel):
    fato: str
    origem: Literal["modelo", "regra_local"]
    evidencias: tuple[str, ...]
    pergunta_pendente: str | None
    acao_sugerida: str | None
    sujeito: Literal["pessoa atendida", "terceiro", "desconhecido"] = "desconhecido"
    polaridade: Literal["afirmativa", "negativa", "desconhecida"] = "desconhecida"
    temporalidade: Literal["atual", "passada", "hipotética", "desconhecida"] = "desconhecida"
    confirmacao: Literal["a esclarecer", "interpretada"] = "interpretada"


def reading(fact, *, model, quotes, question=None, suggestion=None):
    result = Interpretation(fato=fact, origem="modelo" if model else "regra_local",
                            evidencias=tuple(quotes), pergunta_pendente=question, acao_sugerida=suggestion)
    # Os atributos descrevem o significado do código emitido pelo classificador.
    # Identidade do autor do turno não estabelece quem apresentou o sintoma.
    if fact in {"sinal_alarme", "urgencia", "avaliacao_upa", "sem_sinal_alarme"}:
        result.sujeito = "pessoa atendida"
        result.polaridade = "negativa" if fact == "sem_sinal_alarme" else "afirmativa"
        result.temporalidade = "atual"
    elif fact == "alarme_terceiro":
        result.sujeito = "terceiro"
    elif fact == "alarme_passado":
        result.temporalidade = "passada"
    elif fact == "alarme_hipotetico":
        result.temporalidade = "hipotética"
    if fact.startswith("alarme_") or fact in {"incompleta", "inconclusivo", "esclarecer_barreiras"}:
        result.confirmacao = "a esclarecer"
    return result.model_dump(mode="json")
