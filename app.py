import json
from pathlib import Path

from flask import Flask, Blueprint, jsonify, request
from flasgger import Swagger
import hashlib
import re

app = Flask(__name__)
app.json.ensure_ascii = False

swagger = Swagger(app)
main = Blueprint("main", __name__)

DATA_FILE = Path(__file__).with_name("data.json")
VERIFY_TOKEN = "TUSUR-KARTASHOV-20261215-0E124160"


def load_competitions() -> list[dict]:
    with DATA_FILE.open(encoding="utf-8") as file:
        return json.load(file)

def save_competitions(competitions: list[dict]) -> None:
    with DATA_FILE.open(mode="w", encoding="utf-8") as file:
        json.dump(competitions, file, ensure_ascii=False, indent=4)

def load_active_competitions() -> list[dict]:
    return [
        competition
        for competition in load_competitions()
        if not competition.get("is_deleted", False)
    ]

def validate_competition(data) -> str | None:
    if not isinstance(data, dict):
        return "Ожидается JSON-объект"

    for field in ("name", "sport", "city"):
        value = data.get(field)

        if not isinstance(value, str) or not value.strip():
            return f"Поле {field} должно быть непустой строкой"

    for field in ("year", "participants"):
        value = data.get(field)

        if type(value) is not int or value <= 0:
            return f"Поле {field} должно быть положительным целым числом"

    prize_fund = data.get("prize_fund")

    if type(prize_fund) not in (int, float) or prize_fund < 0:
        return "Призовой фонд должен быть неотрицательным числом"

    return None


@main.route("/competitions", methods=["GET"])
def get_competitions():
    """
    Получить список соревнований.
    ---
    tags:
      - Соревнования
    parameters:
      - name: sort
        in: query
        type: string
        required: false
        enum: [id, name, sport, city, year, participants, prize_fund]
        description: Поле для сортировки по возрастанию
    responses:
      200:
        description: Список соревнований
      400:
        description: Неизвестное поле сортировки
    """
    competitions = load_active_competitions()
    sort_field = request.args.get("sort")

    if sort_field is not None:
        allowed_fields = (
            "id", "name", "sport", "city",
            "year", "participants", "prize_fund"
        )

        if sort_field not in allowed_fields:
            return jsonify({"error": "Неизвестное поле сортировки"}), 400

        competitions = sorted(
            competitions,
            key=lambda competition: competition[sort_field]
        )

    return jsonify(competitions)

@main.route("/competitions/<int:competition_id>", methods=["GET"])
def get_competition(competition_id: int):
    """
    Получить соревнование по ID.
    ---
    tags:
      - Соревнования
    parameters:
      - name: competition_id
        in: path
        type: integer
        required: true
        description: Идентификатор соревнования
    responses:
      200:
        description: Найденное соревнование
      404:
        description: Соревнование не найдено
    """
    competitions = load_active_competitions()

    for competition in competitions:
        if competition["id"] == competition_id:
            return jsonify(competition)

    return jsonify({"error": "Соревнование не найдено"}), 404

@main.route("/competitions/stats", methods=["GET"])
def get_statistics():
    """
    Получить статистику по числовым полям.
    ---
    tags:
      - Соревнования
    responses:
      200:
        description: Минимум, максимум и среднее
    """
    competitions = load_active_competitions()
    numeric_fields = ("year", "participants", "prize_fund")
    statistics = {}

    for field in numeric_fields:
        values = []

        for competition in competitions:
            values.append(competition[field])

        if not values:
            statistics[field] = {
                "min": None,
                "max": None,
                "average": None
            }
        else:
            statistics[field] = {
                "min": min(values),
                "max": max(values),
                "average": sum(values) / len(values)
            }

    return jsonify(statistics)

@main.route("/competitions", methods=["POST"])
def add_competition():
    """
    Добавить соревнование.
    ---
    tags:
      - Соревнования
    parameters:
      - name: competition
        in: body
        required: true
        schema:
          type: object
          required: [name, sport, city, year, participants, prize_fund]
          properties:
            name:
              type: string
              example: Гири Сибири
            sport:
              type: string
              example: Гиревой спорт
            city:
              type: string
              example: Омск
            year:
              type: integer
              example: 2027
            participants:
              type: integer
              example: 111
            prize_fund:
              type: number
              example: 1000000
    responses:
      201:
        description: Соревнование добавлено
      400:
        description: Некорректные данные
    """
    data = request.get_json(silent=True)
    error = validate_competition(data)

    if error is not None:
        return jsonify({"error": error}), 400

    competitions = load_competitions()

    new_id = max(
        (competition["id"] for competition in competitions),
        default=0
    ) + 1

    competition = {
        "id": new_id,
        "name": data["name"],
        "sport": data["sport"],
        "city": data["city"],
        "year": data["year"],
        "participants": data["participants"],
        "prize_fund": data["prize_fund"]
    }

    competitions.append(competition)
    save_competitions(competitions)

    return jsonify(competition), 201

@main.route("/competitions/<int:competition_id>", methods=["DELETE"])
def delete_competition(competition_id: int):
    """
    Удалить соревнование по ID с подтверждением.
    ---
    tags:
      - Соревнования
    parameters:
      - name: competition_id
        in: path
        type: integer
        required: true
        description: Идентификатор соревнования
      - name: confirm
        in: query
        type: boolean
        required: false
        default: false
        description:  true для подтверждения удаления
    responses:
      200:
        description: Соревнование помечено как удаленное
      400:
        description: Требуется подтверждение удаления
      404:
        description: Соревнование не найдено
    """
    competitions = load_competitions()

    for competition in competitions:
        if (
            competition["id"] == competition_id
            and not competition.get("is_deleted", False)
        ):
            confirmed = request.args.get("confirm", "").lower() == "true"

            if not confirmed:
                return jsonify({
                    "error": "Для удаления передайте confirm=true"
                }), 400

            competition["is_deleted"] = True
            save_competitions(competitions)

            return jsonify({
                "message": "Соревнование помечено как удалённое",
                "id": competition_id
            })

    return jsonify({"error": "Соревнование не найдено"}), 404

@main.route("/competitions/<int:competition_id>", methods=["PUT"])
def update_competition(competition_id: int):
    """
    Обновить соревнование по ID.
    ---
    tags:
      - Соревнования
    parameters:
      - name: competition_id
        in: path
        type: integer
        required: true
        description: Идентификатор соревнования
      - name: competition
        in: body
        required: true
        schema:
          type: object
          required: [name, sport, city, year, participants, prize_fund]
          properties:
            name:
              type: string
              example: Гири Сибири
            sport:
              type: string
              example: Гиревой спорт
            city:
              type: string
              example: Омск
            year:
              type: integer
              example: 2027
            participants:
              type: integer
              example: 150
            prize_fund:
              type: number
              example: 1200000
    responses:
      200:
        description: Соревнование обновлено
      400:
        description: Некорректные данные
      404:
        description: Соревнование не найдено
    """
    data = request.get_json(silent=True)
    error = validate_competition(data)

    if error is not None:
        return jsonify({"error": error}), 400

    competitions = load_competitions()

    for competition in competitions:
        if (
            competition["id"] == competition_id
            and not competition.get("is_deleted", False)
        ):
            competition.update({
                "name": data["name"],
                "sport": data["sport"],
                "city": data["city"],
                "year": data["year"],
                "participants": data["participants"],
                "prize_fund": data["prize_fund"]
            })

            save_competitions(competitions)
            return jsonify(competition)

    return jsonify({"error": "Соревнование не найдено"}), 404

def normalize_text(text: str) -> str:
    lines = [line.strip() for line in text.split("\n")]
    lines = [line for line in lines if line]
    lines = [re.sub(r"\s+", " ", line) for line in lines]
    return "\n".join(lines)

@app.after_request
def add_verify_hash(response):
    if (
        request.method == "GET"
        and re.fullmatch(r"/competitions/\d+", request.path)
        and response.status_code == 200
    ):
        body = response.get_data(as_text=True)
        normalized = normalize_text(body)

        response.headers["X-Verify-Hash"] = hashlib.sha256(
            normalized.encode("utf-8")
        ).hexdigest()

    return response

app.register_blueprint(main)