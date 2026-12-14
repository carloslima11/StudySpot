import app as app_module
import routes.auth as rota_auth
import routes.checkin as rota_checkin
import routes.conta as rota_conta
import routes.reservas as rota_reservas
from cachelib import FileSystemCache
from services.booking_api import Resposta

from tests.test_auth_routes import AuthAPIFalsa

class BookingAPIFalsa:
    pedidos: list = []
    resposta = Resposta(200, {"mensagem": "Check-in registado.", "ja_feito": False,
                              "reserva": {"inicio": "2026-12-02T10:00:00",
                                          "fim": "2026-12-02T11:00:00"}})

    def __init__(self, _url, _token=None):
        pass

    def salas(self):
        return [{"id": 1, "nome": "Sala 1"}]

    def checkin(self, sala_id, token):
        BookingAPIFalsa.pedidos.append((sala_id, token))
        return self.resposta

    def vivo(self, _caminho):
        return True


def criar_cliente(tmp_path, monkeypatch, auth=AuthAPIFalsa):
    for modulo in (rota_auth, rota_conta, app_module):
        monkeypatch.setattr(modulo, "AuthAPI", lambda _url: auth())
    for modulo in (rota_checkin, rota_reservas):
        monkeypatch.setattr(modulo, "BookingAPI", BookingAPIFalsa)
    BookingAPIFalsa.pedidos = []
    app = app_module.create_app({
        "TESTING": True,
        "SECRET_KEY": "test-key-not-for-production",
        "SESSION_TYPE": "cachelib",
        "SESSION_CACHELIB": FileSystemCache(cache_dir=str(tmp_path)),
        "SESSION_COOKIE_SECURE": False,
    })
    return app.test_client()


def entrar(client):
    client.post("/login", data={"email": "teste@example.com",
                                "password": "Palavra-passe-de-teste"})
    return client.post("/verificar", data={"codigo": "123456"})


def test_checkin_sem_sessao_volta_ao_qr_depois_do_login(tmp_path, monkeypatch):
    client = criar_cliente(tmp_path, monkeypatch)
    r = client.get("/checkin/1?t=SR1.1.2.abc")
    assert r.status_code == 302 and r.headers["Location"].endswith("/login")
    fim = entrar(client)
    assert fim.headers["Location"] == "/checkin/1?t=SR1.1.2.abc"
    pagina = client.get(fim.headers["Location"])
    assert b"Fazer check-in" in pagina.data
    assert BookingAPIFalsa.pedidos == []


def test_checkin_confirmado_chama_servico(tmp_path, monkeypatch):
    client = criar_cliente(tmp_path, monkeypatch)
    entrar(client)
    r = client.post("/checkin/1", data={"t": "SR1.1.2.abc"})
    assert r.status_code == 200
    assert "Check-in registado.".encode() in r.data
    assert BookingAPIFalsa.pedidos == [(1, "SR1.1.2.abc")]


def test_checkin_recusado_mostra_motivo(tmp_path, monkeypatch):
    client = criar_cliente(tmp_path, monkeypatch)
    monkeypatch.setattr(BookingAPIFalsa, "resposta",
                        Resposta(400, {"detail": "Este código QR é de outra sala."}))
    entrar(client)
    r = client.post("/checkin/1", data={"t": "SR1.2.2.abc"})
    assert "Este código QR é de outra sala.".encode() in r.data


def test_destino_apos_login_so_aceita_checkin():
    assert rota_auth.destino_seguro("/checkin/1?t=x")
    assert not rota_auth.destino_seguro("https://mal.example/checkin/1")
    assert not rota_auth.destino_seguro("/checkin//mal.example")
    assert not rota_auth.destino_seguro(None)
