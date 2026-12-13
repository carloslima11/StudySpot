from datetime import datetime

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for

from services.booking_api import BookingAPI, ErroAPI, ServicoIndisponivel

checkin_bp = Blueprint("checkin", __name__)


def _nome_sala(cliente: BookingAPI, sala_id: int) -> str:
    try:
        salas = {s["id"]: s for s in cliente.salas()}
    except (ServicoIndisponivel, ErroAPI):
        return f"Sala {sala_id}"
    return salas.get(sala_id, {}).get("nome", f"Sala {sala_id}")


@checkin_bp.route("/checkin/<int:sala_id>", methods=["GET", "POST"])
def checkin(sala_id: int):
    token = (request.form.get("t") or request.args.get("t") or "").strip()
    if not session.get("token_sessao"):
        session["apos_login"] = url_for("checkin.checkin", sala_id=sala_id, t=token or None)
        flash("Inicia sessão para fazeres o check-in.", "info")
        return redirect(url_for("auth.login"))
    cliente = BookingAPI(current_app.config["BOOKING_API_URL"], session["token_sessao"])
    sala = _nome_sala(cliente, sala_id)
    if not token:
        return render_template("checkin.html", ativo="minhas", sala=sala, sala_id=sala_id,
                               token="", resultado={"ok": False,
                                                    "mensagem": "O endereço não tem código. "
                                                                "Lê outra vez o QR do ecrã da sala."})
    if request.method == "GET":
        return render_template("checkin.html", ativo="minhas", sala=sala, sala_id=sala_id,
                               token=token, resultado=None)
    try:
        r = cliente.checkin(sala_id, token)
    except ServicoIndisponivel as exc:
        resultado = {"ok": False, "mensagem": str(exc), "repetir": True}
    else:
        if r.ok:
            reserva = r.dados["reserva"]
            resultado = {"ok": True, "mensagem": r.dados["mensagem"],
                         "ja_feito": r.dados["ja_feito"],
                         "inicio": datetime.fromisoformat(reserva["inicio"]),
                         "fim": datetime.fromisoformat(reserva["fim"])}
        else:
            resultado = {"ok": False, "mensagem": r.detalhe,
                         "repetir": r.estado_http >= 500}
    return render_template("checkin.html", ativo="minhas", sala=sala, sala_id=sala_id,
                           token=token, resultado=resultado)
