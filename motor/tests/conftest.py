"""Piezas comunes de las pruebas. Solo datos inventados."""

from __future__ import annotations

import socket

import pytest

from aula_motor import grupos
from aula_motor.db import conectar


@pytest.fixture
def conn():
    c = conectar(":memory:")
    yield c
    c.close()


@pytest.fixture
def grupo(conn):
    return grupos.sembrar_ejemplo(conn)


def puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def puerto_responde(puerto: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", puerto)) == 0
