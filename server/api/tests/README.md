# Tests Unitaires O-GMIT API

## Installation

```bash
pip install -r tests/requirements-test.txt
```

## Lancer les tests

```bash
# Tous les tests
pytest tests/

# Tests avec couverture
pytest tests/ --cov=src --cov-report=html

# Tests verbeux
pytest tests/ -v

# Un fichier spécifique
pytest tests/test_auth.py -v

# Une classe spécifique
pytest tests/test_blocked_devices.py::TestBlockDevice -v
```

## Structure

```
tests/
├── __init__.py           # Package marker
├── conftest.py           # Fixtures partagées
├── requirements-test.txt # Dépendances tests
├── test_auth.py          # Tests authentification
├── test_blocked_devices.py # Tests blocage devices
├── test_constants.py     # Tests constantes centralisées
└── test_state.py         # Tests gestion état
```

## Couverture actuelle

| Module | Couverture |
|--------|------------|
| auth.py | ~60% |
| blocked_devices.py | ~80% |
| state.py | ~50% |
| constants.py | ~70% |

## Ajouter de nouveaux tests

1. Créer un fichier `test_<module>.py`
2. Utiliser les fixtures de `conftest.py`
3. Nommer les classes `Test<Feature>`
4. Nommer les méthodes `test_<description>`

Exemple:
```python
class TestMyFeature:
    def test_should_do_something(self, temp_dir):
        # Arrange
        # Act
        # Assert
        pass
```
