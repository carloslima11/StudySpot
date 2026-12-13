import json
from datetime import datetime, time, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings, get_settings
from app.deps import administrador_atual, get_repo, utilizador_atual
from app.ecra_checkin import (calcular_ecras, estado_ecra, processar_checkin_ecra,
                              topico_ecra, topico_ecra_evento, url_checkin)
from app.main import app
from app.qr_checkin import TokenInvalido, gerar_token_sala, validar_token_sala

SEGREDO = b"segredo-de-teste"
AGORA = datetime(2026, 12, 2, 10, 5, 12)
ANTECEDENCIA = timedelta(minutes=15)


def _reserva(id_, sala_id, inicio, fim, utilizador_id=7, check_in_em=None, estado="confirmada"):
    return SimpleNamespace(id=id_, sala_id=sala_id, utilizador_id=utilizador_id, inicio=inicio,
                           fim=fim, n_pessoas=2, estado=estado, check_in_em=check_in_em)


class RepoCheckin:
    def __init__(self, reservas):
        self.reservas = reservas
        self._salas = [SimpleNamespace(id=1, nome="Sala 1", capacidade=4, abertura=time(8),
                                       fecho=time(22), ativa=True),
                       SimpleNamespace(id=2, nome="Sala 2", capacidade=6, abertura=time(8),
                                       fecho=time(22), ativa=False)]

    def salas(self):
        return self._salas

    def reservas_ativas_nos_dias(self, dias):
        return [r for r in self.reservas if r.inicio.date() in dias]

    def reserva_atual_na_sala(self, uid, sala_id, quando, antecedencia):
        return next((r for r in sorted(self.reservas, key=lambda r: r.inicio)
                     if r.utilizador_id == uid and r.sala_id == sala_id
                     and r.estado == "confirmada"
                     and r.inicio <= quando + antecedencia and r.fim > quando), None)

    def registar_checkin(self, reserva_id, sala_id, quando, antecedencia):
        r = next((r for r in self.reservas if r.id == reserva_id), None)
        if r is None or r.estado != "confirmada" or r.fim <= quando:
            return None
        if r.check_in_em is None:
            r.check_in_em = quando
        return r


def test_token_sala_e_deterministico_dentro_da_janela():
    a = gerar_token_sala(SEGREDO, 1, AGORA)
    b = gerar_token_sala(SEGREDO, 1, AGORA + timedelta(seconds=10))
    c = gerar_token_sala(SEGREDO, 1, AGORA + timedelta(seconds=30))
    assert a.texto == b.texto
    assert a.texto != c.texto
    assert a.expira_em == datetime(2026, 12, 2, 10, 10, 30)


def test_token_sala_valida_e_rejeita():
    token = gerar_token_sala(SEGREDO, 1, AGORA).texto
    validar_token_sala(SEGREDO, token, 1, AGORA + timedelta(minutes=5))
    with pytest.raises(TokenInvalido, match="outra sala"):
        validar_token_sala(SEGREDO, token, 2, AGORA)
    with pytest.raises(TokenInvalido, match="expirou"):
        validar_token_sala(SEGREDO, token, 1, AGORA + timedelta(minutes=6))
    with pytest.raises(TokenInvalido, match="inválido"):
        validar_token_sala(b"outro", token, 1, AGORA)
    with pytest.raises(TokenInvalido, match="desconhecido"):
        validar_token_sala(SEGREDO, "SS1.1.2.3", 1, AGORA)


def test_checkin_ecra_regista_e_e_idempotente():
    r = _reserva(1, 1, datetime(2026, 12, 2, 10, 0), datetime(2026, 12, 2, 11, 0))
    repo = RepoCheckin([r])
    token = gerar_token_sala(SEGREDO, 1, AGORA).texto
    res = processar_checkin_ecra(repo, 7, 1, token, SEGREDO, AGORA, ANTECEDENCIA)
    assert res.ok and not res.ja_feito and r.check_in_em == AGORA
    outra = processar_checkin_ecra(repo, 7, 1, token, SEGREDO, AGORA + timedelta(minutes=1),
                                   ANTECEDENCIA)
    assert outra.ok and outra.ja_feito and r.check_in_em == AGORA


def test_checkin_ecra_sem_reserva_ou_de_outro_utilizador():
    r = _reserva(1, 1, datetime(2026, 12, 2, 10, 0), datetime(2026, 12, 2, 11, 0),
                 utilizador_id=8)
    repo = RepoCheckin([r])
    token = gerar_token_sala(SEGREDO, 1, AGORA).texto
    res = processar_checkin_ecra(repo, 7, 1, token, SEGREDO, AGORA, ANTECEDENCIA)
    assert not res.ok and res.codigo_http == 404 and r.check_in_em is None


def test_checkin_ecra_abre_15_minutos_antes():
    r = _reserva(1, 1, datetime(2026, 12, 2, 10, 30), datetime(2026, 12, 2, 11, 0))
    repo = RepoCheckin([r])
    cedo = datetime(2026, 12, 2, 10, 10)
    token = gerar_token_sala(SEGREDO, 1, cedo).texto
    assert processar_checkin_ecra(repo, 7, 1, token, SEGREDO, cedo, ANTECEDENCIA).codigo_http == 404
    a_tempo = datetime(2026, 12, 2, 10, 16)
    token = gerar_token_sala(SEGREDO, 1, a_tempo).texto
    assert processar_checkin_ecra(repo, 7, 1, token, SEGREDO, a_tempo, ANTECEDENCIA).ok


def test_checkin_ecra_token_invalido_da_400():
    repo = RepoCheckin([])
    res = processar_checkin_ecra(repo, 7, 1, "SR1.1.x.y", SEGREDO, AGORA, ANTECEDENCIA)
    assert not res.ok and res.codigo_http == 400


def test_estado_ecra_livre_aguarda_e_ocupada():
    sala = SimpleNamespace(id=1, nome="Sala 1", capacidade=4)
    args = (AGORA, SEGREDO, "https://exemplo:8443/", timedelta(seconds=30),
            timedelta(minutes=5), ANTECEDENCIA)
    proxima = _reserva(2, 1, datetime(2026, 12, 2, 14, 0), datetime(2026, 12, 2, 15, 0))
    livre = estado_ecra(sala, [proxima], *args)
    assert livre["estado"] == "livre" and livre["reserva"] is None
    assert livre["proxima"] == {"inicio": "14:00", "fim": "15:00"}
    assert livre["url"].startswith("https://exemplo:8443/checkin/1?t=SR1.1.")
    atual = _reserva(1, 1, datetime(2026, 12, 2, 10, 0), datetime(2026, 12, 2, 11, 0))
    assert estado_ecra(sala, [atual, proxima], *args)["estado"] == "aguarda_checkin"
    atual.check_in_em = AGORA
    ocupada = estado_ecra(sala, [atual, proxima], *args)
    assert ocupada["estado"] == "ocupada"
    assert ocupada["reserva"] == {"inicio": "10:00", "fim": "11:00", "check_in": True}


def test_calcular_ecras_ignora_salas_inativas():
    settings = Settings(checkin_url_base="https://x")
    ecras = calcular_ecras(RepoCheckin([]), AGORA, SEGREDO, settings)
    assert [e["sala_id"] for e in ecras] == [1]


def test_topicos_e_url():
    assert topico_ecra(3) == "studyspot/salas/3/ecra"
    assert topico_ecra_evento(3) == "studyspot/salas/3/ecra/evento"
    assert url_checkin("https://h/", 3, "SR1.3.1.ab") == "https://h/checkin/3?t=SR1.3.1.ab"


class RedisSessao:
    def __init__(self, perfil):
        self.valor = json.dumps({
            "utilizador_id": 5, "perfil": perfil,
            "expira_em": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()})

    def get(self, _chave):
        return self.valor

    def expire(self, _chave, _segundos):
        return True

    def delete(self, _chave):
        return 1


def test_administrador_atual_exige_perfil():
    assert administrador_atual(redis=RedisSessao("administrador"),
                               authorization="Bearer t") == 5
    with pytest.raises(HTTPException) as erro:
        administrador_atual(redis=RedisSessao("estudante"), authorization="Bearer t")
    assert erro.value.status_code == 403


@pytest.fixture
def cliente():
    reserva = _reserva(1, 1, datetime(2026, 12, 2, 10, 0), datetime(2026, 12, 2, 11, 0))
    repo = RepoCheckin([reserva])
    app.dependency_overrides[get_repo] = lambda: repo
    app.dependency_overrides[utilizador_atual] = lambda: 7
    app.dependency_overrides[administrador_atual] = lambda: 1
    app.dependency_overrides[get_settings] = lambda: Settings(
        checkin_segredo=SecretStr(SEGREDO.decode()), checkin_url_base="https://x")
    try:
        yield TestClient(app), reserva
    finally:
        app.dependency_overrides.clear()


def test_rota_checkin(cliente, monkeypatch):
    c, reserva = cliente
    monkeypatch.setattr("app.routes.bookings.agora", lambda: AGORA)
    token = gerar_token_sala(SEGREDO, 1, AGORA).texto
    r = c.post("/api/reservas/checkin", json={"sala_id": 1, "token": token})
    assert r.status_code == 200
    assert r.json()["mensagem"] == "Check-in registado."
    assert reserva.check_in_em == AGORA
    r = c.post("/api/reservas/checkin", json={"sala_id": 2, "token": token})
    assert r.status_code == 400


def test_rota_ecras(cliente, monkeypatch):
    c, _ = cliente
    monkeypatch.setattr("app.routes.bookings.agora", lambda: AGORA)
    r = c.get("/api/salas/ecras")
    assert r.status_code == 200
    assert r.json()[0]["estado"] == "aguarda_checkin"
