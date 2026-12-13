import app as app_module
import routes.admin as rota_admin
import routes.auth as rota_auth
import routes.checkin as rota_checkin
import routes.conta as rota_conta
import routes.reservas as rota_reservas
from cachelib import FileSystemCache
from services.booking_api import Resposta

from tests.test_auth_routes import AuthAPIFalsa

ECRA = {
    "sala_id": 1, "sala": "Sala 1", "capacidade": 4, "estado": "aguarda_checkin",
    "url": "https://h:8443/checkin/1?t=SR1.1.20261202101030.abc",
    "expira_em": "2026-12-02T10:10:30", "renovar_em_segundos": 30,
    "reserva": {"inicio": "10:00", "fim": "11:00", "check_in": False}, "proxima": None,
}


class AuthAPIAdmin(AuthAPIFalsa):
    def eu(self, token: str) -> dict[str, object]:
        return {**super().eu(token), "perfil": "administrador"}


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

    def ecras(self):
        return [dict(ECRA)]

    def vivo(self, _caminho):
        return True


def criar_cliente(tmp_path, monkeypatch, auth=AuthAPIFalsa):
    for modulo in (rota_auth, rota_conta, app_module):
        monkeypatch.setattr(modulo, "AuthAPI", lambda _url: auth())
    for modulo in (rota_checkin, rota_admin, rota_reservas):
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


def test_estudante_nao_ve_estado_nem_ecras(tmp_path, monkeypatch):
    client = criar_cliente(tmp_path, monkeypatch)
    entrar(client)
    assert client.get("/estado").status_code == 404
    assert client.get("/admin/estado").status_code == 404
    assert client.get("/admin/ecras").status_code == 404
    assert client.get("/admin/ecras/1").status_code == 404


def test_administrador_ve_estado_e_ecras(tmp_path, monkeypatch):
    client = criar_cliente(tmp_path, monkeypatch, auth=AuthAPIAdmin)
    entrar(client)
    estado = client.get("/admin/estado")
    assert estado.status_code == 200 and b"Estado do sistema" in estado.data
    ecras = client.get("/admin/ecras")
    assert ecras.status_code == 200 and b"/admin/ecras/1" in ecras.data
    assert b'href="/admin/estado"' in ecras.data
    ecra = client.get("/admin/ecras/1")
    assert ecra.status_code == 200 and b"<svg" in ecra.data


def test_admin_sem_sessao_vai_para_login(tmp_path, monkeypatch):
    client = criar_cliente(tmp_path, monkeypatch)
    r = client.get("/admin/estado")
    assert r.status_code == 302 and r.headers["Location"].endswith("/login")
