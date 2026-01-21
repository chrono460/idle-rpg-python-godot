import pytest
import json
from pathlib import Path
from app.config_loader import ConfigLoader
from app.models.config_models import GameConfig
from pydantic import ValidationError

def test_load_valid_file(tmp_path):
    # Create a valid config file
    config_data = {
        "attributes": [{"id": "a", "type": "primary", "name": "A"}],
        "formulas": [],
        "entities": []
    }
    p = tmp_path / "valid.json"
    p.write_text(json.dumps(config_data), encoding='utf-8')

    loader = ConfigLoader()
    loader.load_from_file(str(p))
    assert len(loader.config.attributes) == 1
    assert loader.config.attributes[0].id == "a"

def test_load_invalid_schema(tmp_path):
    # Missing required 'id' in attribute
    config_data = {
        "attributes": [{"type": "primary", "name": "A"}],
        "formulas": [],
        "entities": []
    }
    p = tmp_path / "invalid.json"
    p.write_text(json.dumps(config_data), encoding='utf-8')

    loader = ConfigLoader()
    with pytest.raises(ValidationError):
        loader.load_from_file(str(p))

def test_file_not_found():
    loader = ConfigLoader()
    with pytest.raises(FileNotFoundError):
        loader.load_from_file("non_existent.json")
