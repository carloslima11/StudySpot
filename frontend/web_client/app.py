import logging
from collections.abc import Mapping
from typing import Any

from flask import Flask, abort, flash, redirect, render_template, request, session, url_for
from flask_session import Session
from redis.exceptions import RedisError
from werkzeug.exceptions import HTTPException

from config import Config
from routes.admin import admin_bp
from routes.ajuda import ajuda_bp
from routes.auth import auth_bp
from routes.checkin import checkin_bp
from routes.conta import conta_bp
from routes.reservas import reservas_bp
from services.auth_api import AuthAPI, AuthAPIError, AuthServiceUnavailable

logger = logging.getLogger(__name__)


def create_app(config_overrides: Mapping[str, Any] | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)
    if config_overrides:
        app.config.update(config_overrides)
    if not app.config["SECRET_KEY"]:
        raise RuntimeError("WEB_SECRET_KEY tem de estar configurada.")

    Session(app)
    app.register_blueprint(auth_bp)
    app.register_blueprint(conta_bp)
    app.register_blueprint(reservas_bp)
    app.register_blueprint(checkin_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(ajuda_bp)

    @app.before_request
    def validar_sessao_central():
        token = session.get("token_sessao")
        if not token or request.endpoint in {"auth.logout", "static"}:
            return None
        try:
            utilizador = AuthAPI(app.config["AUTH_API_URL"]).eu(token)
        except AuthAPIError as exc:
            if exc.status_code == 401:
                session.clear()
                if request.endpoint == "checkin.checkin":
                    session["apos_login"] = request.full_path
                flash("A sessão expirou. Inicia sessão novamente.", "erro")
                return redirect(url_for("auth.login"))
            abort(503)
        except AuthServiceUnavailable:
            abort(503)
        session["utilizador_id"] = utilizador["utilizador_id"]
        session["utilizador_email"] = utilizador["email"]
        session["perfil"] = utilizador["perfil"]
        return None

    def pagina_erro(codigo: int, titulo: str, mensagem: str, acao: str, destino: str) -> tuple[str, int]:
        return render_template("erro.html", codigo=codigo, titulo=titulo, mensagem=mensagem,
                               acao=acao, destino=destino), codigo

    def indisponivel() -> tuple[str, int]:
        return pagina_erro(503, "Serviço indisponível",
                           "O serviço está temporariamente indisponível. "
                           "Tenta novamente dentro de instantes.",
                           "Tentar outra vez", request.path)

    @app.errorhandler(404)
    def nao_encontrada(_erro: HTTPException) -> tuple[str, int]:
        return pagina_erro(404, "Página não encontrada",
                           "O endereço que abriste não existe ou deixou de existir.",
                           "Ir para o início", url_for("auth.dashboard"))

    @app.errorhandler(405)
    def metodo_nao_permitido(_erro: HTTPException) -> tuple[str, int]:
        return pagina_erro(405, "Ação não permitida",
                           "Esta página não aceita este tipo de pedido.",
                           "Ir para o início", url_for("auth.dashboard"))

    @app.errorhandler(500)
    def erro_interno(_erro: HTTPException) -> tuple[str, int]:
        logger.error("Erro interno no cliente web.")
        return pagina_erro(500, "Algo correu mal",
                           "Ocorreu um erro inesperado. Tenta novamente dentro de instantes.",
                           "Ir para o início", url_for("auth.dashboard"))

    @app.errorhandler(503)
    def servico_indisponivel(erro: HTTPException) -> tuple[str, int]:
        logger.warning("Pedido web indisponível: %s", erro.name)
        return indisponivel()

    @app.errorhandler(RedisError)
    def redis_indisponivel(_erro: RedisError) -> tuple[str, int]:
        logger.warning("Pedido web indisponível: falha no Redis.")
        return indisponivel()

    return app


if __name__ == "__main__":
    create_app().run(debug=True)
