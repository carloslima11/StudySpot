from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Callable, Optional
from urllib.parse import quote

from app.checkin_mqtt import TOPICO_BASE
from app.qr_checkin import TokenInvalido, gerar_token_sala, validar_token_sala

log = logging.getLogger("studyspot.ecra")


@dataclass(frozen=True)
class ResultadoCheckinEcra:
    ok: bool
    codigo_http: int
    mensagem: str
    reserva: Any = None
    ja_feito: bool = False


def topico_ecra(sala_id: int) -> str:
    return f"{TOPICO_BASE}/{sala_id}/ecra"


def topico_ecra_evento(sala_id: int) -> str:
    return f"{topico_ecra(sala_id)}/evento"


def url_checkin(url_base: str, sala_id: int, token: str) -> str:
    return f"{url_base.rstrip('/')}/checkin/{sala_id}?t={quote(token, safe='.')}"


def processar_checkin_ecra(repo, utilizador_id: int, sala_id: int, token: str, segredo: bytes,
                           agora: datetime, antecedencia: timedelta) -> ResultadoCheckinEcra:
    try:
        validar_token_sala(segredo, token, sala_id, agora)
    except TokenInvalido as exc:
        return ResultadoCheckinEcra(False, 400, str(exc))
    reserva = repo.reserva_atual_na_sala(utilizador_id, sala_id, agora, antecedencia)
    if reserva is None:
        return ResultadoCheckinEcra(
            False, 404, "Não tens nenhuma reserva nesta sala para agora. "
                        "O check-in abre 15 minutos antes do início.")
    ja_feito = reserva.check_in_em is not None
    reserva = repo.registar_checkin(reserva.id, sala_id, agora, antecedencia)
    if reserva is None:
        return ResultadoCheckinEcra(False, 409, "A reserva já não aceita check-in.")
    mensagem = "O check-in já tinha sido feito." if ja_feito else "Check-in registado."
    return ResultadoCheckinEcra(True, 200, mensagem, reserva, ja_feito)


def _intervalo(reserva) -> dict[str, str]:
    return {"inicio": reserva.inicio.strftime("%H:%M"), "fim": reserva.fim.strftime("%H:%M")}


def estado_ecra(sala, reservas_do_dia: list, agora: datetime, segredo: bytes, url_base: str,
                periodo: timedelta, validade: timedelta,
                antecedencia: timedelta) -> dict[str, Any]:
    token = gerar_token_sala(segredo, sala.id, agora, periodo, validade)
    da_sala = sorted((r for r in reservas_do_dia
                      if r.sala_id == sala.id and r.estado == "confirmada" and r.fim > agora),
                     key=lambda r: r.inicio)
    atual = next((r for r in da_sala if r.inicio - antecedencia <= agora), None)
    proxima = next((r for r in da_sala if r is not atual and r.inicio > agora), None)
    if atual is None:
        estado = "livre"
    elif atual.check_in_em is None:
        estado = "aguarda_checkin"
    else:
        estado = "ocupada"
    return {
        "sala_id": sala.id,
        "sala": sala.nome,
        "capacidade": sala.capacidade,
        "estado": estado,
        "url": url_checkin(url_base, sala.id, token.texto),
        "expira_em": token.expira_em.isoformat(),
        "renovar_em_segundos": int(periodo.total_seconds()),
        "reserva": None if atual is None else {**_intervalo(atual),
                                               "check_in": atual.check_in_em is not None},
        "proxima": None if proxima is None else _intervalo(proxima),
        "atualizado_em": agora.replace(microsecond=0).isoformat(),
    }


def calcular_ecras(repo, agora: datetime, segredo: bytes, settings) -> list[dict[str, Any]]:
    salas = [s for s in repo.salas() if s.ativa]
    reservas = repo.reservas_ativas_nos_dias({agora.date()})
    return [estado_ecra(s, reservas, agora, segredo, settings.checkin_url_base,
                        timedelta(seconds=settings.ecra_periodo_segundos),
                        timedelta(seconds=settings.ecra_validade_segundos),
                        timedelta(minutes=settings.antecedencia_checkin_minutos))
            for s in salas]


def publicar_ecras(fabrica_sessao, publicador, agora: datetime, segredo: bytes, settings,
                   sala_id: Optional[int] = None) -> int:
    from app.repo_sql import RepositorioSQL
    with fabrica_sessao() as sessao:
        ecras = calcular_ecras(RepositorioSQL(sessao), agora, segredo, settings)
    publicados = 0
    for ecra in ecras:
        if sala_id is not None and ecra["sala_id"] != sala_id:
            continue
        if publicador.publicar(topico_ecra(ecra["sala_id"]), ecra, retain=True):
            publicados += 1
    return publicados


async def ciclo_ecras(fabrica_sessao, publicador, agora: Callable[[], datetime],
                      segredo: bytes, settings) -> None:
    while True:
        try:
            if publicador.ligado:
                await asyncio.to_thread(publicar_ecras, fabrica_sessao, publicador, agora(),
                                        segredo, settings)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("falha a publicar o estado dos ecrãs; nova tentativa no próximo ciclo")
        await asyncio.sleep(settings.ecra_periodo_segundos)
