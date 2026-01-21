# Idle RPG Engine

A configuration-driven, modular ECS engine for Idle RPGs, built with Python (FastAPI) and Godot.

## **Architecture**

This project follows a strict **ECS (Entity-Component-System)** architecture:

*   **app/ecs**: Core framework (Entity, Component, System, World).
*   **app/components**: Data containers (e.g., `AttributeComponent`).
*   **app/systems**: Logic processors (e.g., `AttributeCalculationSystem`).
*   **app/models**: Pydantic models for configuration and data validation.
*   **data/**: JSON configuration files defining attributes, formulas, and entities.

## **Getting Started**

### **Prerequisites**

*   Python 3.10+
*   `pip install -r requirements.txt`

### **Running the Server**

The server entry point is `app/main.py`.

```bash
python3 -m app.main
```

The server will start on `http://127.0.0.1:8000`.
WebSocket endpoint: `ws://127.0.0.1:8000/ws/{user_id}`

### **Running Tests**

Run the test suite with `pytest`:

```bash
python3 -m pytest tests/
```

## **Configuration**

The game logic is driven by `data/game_config.json`. You can define:
*   **Attributes**: Primary (base stats) and Secondary (calculated stats).
*   **Formulas**: Expressions to calculate secondary attributes (e.g., `hp_max = str * 10`).
*   **Entities**: Templates for creating new entities.

## **Recent Updates**