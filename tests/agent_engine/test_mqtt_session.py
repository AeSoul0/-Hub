"""
@file tests/agent_engine/test_mqtt_session.py
@description The MQTT session of the home devices (M15, Z10), on a fake paho
client: the broker settings reach the client, a state is asked and read, and
a refused, unreachable or silent broker is a clear error.
"""

from __future__ import annotations

import threading
from types import SimpleNamespace

import pytest

from app.home import mqtt


class _Reason:
    def __init__(self, failure):
        self.is_failure = failure

    def __str__(self):
        return "Not authorized"


class FakeClient:
    """paho's Client, answering as the test says: accept, refuse, or stay silent."""

    def __init__(self, answer="accept", state=None):
        self.answer, self.state = answer, state
        self.calls = []
        self.on_connect = self.on_message = None

    def username_pw_set(self, username, password):
        self.calls.append(("auth", username, password))

    def tls_set_context(self, context):
        self.calls.append(("tls", context is not None))

    def connect(self, host, port, keepalive):
        self.calls.append(("connect", host, port))
        if self.answer == "unreachable":
            raise OSError("Connection refused")

    def loop_start(self):
        def answer():
            if self.answer == "silent":
                return
            self.on_connect(self, None, None, _Reason(self.answer == "refuse"), None)

        threading.Thread(target=answer).start()

    def subscribe(self, topic, qos):
        self.calls.append(("subscribe", topic))

    def publish(self, topic, payload, qos):
        self.calls.append(("publish", topic, payload))
        if self.state is not None:
            self.on_message(self, None, SimpleNamespace(payload=self.state.encode("utf-8")))

    def disconnect(self):
        self.calls.append(("disconnect",))

    def loop_stop(self):
        self.calls.append(("loop_stop",))


@pytest.fixture
def client(monkeypatch):
    """The real _client, on a fake paho Client the test configures."""
    from paho.mqtt import client as paho

    monkeypatch.setenv("AEHUB_MQTT_URL", "mqtts://broker.local:8883")
    monkeypatch.setenv("AEHUB_MQTT_USERNAME", "home")
    monkeypatch.setenv("AEHUB_MQTT_PASSWORD", "pw")

    def use(**kwargs):
        fake = FakeClient(**kwargs)
        monkeypatch.setattr(paho, "Client", lambda version: fake)
        return fake

    return use


def test_a_state_is_asked_and_read(client):
    fake = client(state='{"state": "ON"}')
    assert (
        mqtt.request_state("home/lamp", "home/lamp/get", '{"state": ""}', timeout=2)
        == '{"state": "ON"}'
    )
    assert fake.calls[:3] == [
        ("auth", "home", "pw"),
        ("tls", True),
        ("connect", "broker.local", 8883),
    ]
    assert ("subscribe", "home/lamp") in fake.calls
    assert ("publish", "home/lamp/get", '{"state": ""}') in fake.calls
    assert fake.calls[-2:] == [("disconnect",), ("loop_stop",)]


def test_no_answer_to_a_state_is_none(client):
    client()
    assert mqtt.request_state("home/lamp", "home/lamp/get", "{}", timeout=0.2) is None


def test_the_broker_is_checked(client):
    client()
    mqtt.check_broker(timeout=2)


@pytest.mark.parametrize(
    "answer, message",
    [
        ("refuse", "The broker refused the connection: Not authorized."),
        ("unreachable", "Broker unreachable: Connection refused"),
        ("silent", "The broker did not answer in time."),
    ],
)
def test_a_broker_that_does_not_accept_is_a_clear_error(client, answer, message):
    client(answer=answer)
    with pytest.raises(mqtt.MqttError) as error:
        mqtt.check_broker(timeout=0.2)
    assert str(error.value) == message


def test_the_real_client_takes_the_login_and_tls(monkeypatch):
    monkeypatch.setenv("AEHUB_MQTT_URL", "mqtts://broker.local:8883")
    monkeypatch.setenv("AEHUB_MQTT_USERNAME", "home")
    monkeypatch.setenv("AEHUB_MQTT_PASSWORD", "pw")
    paho = mqtt._client(mqtt.broker())
    assert paho._username == b"home"
    assert paho._ssl_context is not None


def test_a_published_command_reaches_paho_with_the_settings(monkeypatch):
    from paho.mqtt import publish as paho_publish

    monkeypatch.setenv("AEHUB_MQTT_URL", "mqtt://192.168.1.10")
    monkeypatch.delenv("AEHUB_MQTT_USERNAME", raising=False)
    sent = []
    monkeypatch.setattr(
        paho_publish, "single", lambda topic, **kwargs: sent.append((topic, kwargs))
    )
    mqtt.set_publisher(None)

    mqtt.publish("home/lamp/set", '{"state": "ON"}')

    [(topic, options)] = sent
    assert topic == "home/lamp/set"
    assert options["payload"] == '{"state": "ON"}'
    assert (options["hostname"], options["port"], options["auth"], options["tls"]) == (
        "192.168.1.10",
        1883,
        None,
        None,
    )
