"""Yerel RabbitMQ laboratuvarı. Sıfır kayıp iddiası yoktur.

Bağlantı MDORM_RABBIT_URL veya laboratuvar sır dosyasından okunur.
İkisi de yoksa test atlanır. Atlama geçti sayılmaz. Yapılandırılmış broker
ulaşılamazsa test atlanır. Atlama geçti sayılmaz.
"""

import pytest
from ulid import ULID

from mdorm.rabbit_lab import read_connection


def test_laboratuvar_yoksa_baglanti_yok(monkeypatch, tmp_path):
    monkeypatch.delenv("MDORM_RABBIT_URL", raising=False)
    monkeypatch.delenv("MDORM_RABBIT_SECRET", raising=False)
    monkeypatch.setattr("mdorm.rabbit_lab.secret_candidates", lambda root=None: [tmp_path / "yok.env"])
    assert read_connection() is None


def _channel():
    url = read_connection()
    if not url:
        pytest.skip(
            "RabbitMQ laboratuvarı yapılandırılmadı. MDORM_RABBIT_URL veya lab/rabbitmq/secrets/connection.env yok. Atlama geçti sayılmaz."
        )
    pika = pytest.importorskip("pika", reason="pika yok. RabbitMQ laboratuvarı atlandı. Atlama geçti sayılmaz.")
    try:
        connection = pika.BlockingConnection(pika.URLParameters(url))
    except Exception as exc:
        pytest.skip(f"RabbitMQ kapalı veya erişilmiyor: {type(exc).__name__}. Atlama geçti sayılmaz.")
    return connection, connection.channel()


def test_teslim_yineleme_dlq_ve_onaysiz_yeniden():
    token = str(ULID())
    main = f"mdorm.lab.{token}"
    dead = f"mdorm.lab.dlq.{token}"
    exchange = f"mdorm.lab.dlx.{token}"
    connection, channel = _channel()
    channel.exchange_declare(exchange, exchange_type="direct")
    channel.queue_declare(dead)
    channel.queue_bind(dead, exchange, routing_key="dead")
    channel.queue_declare(main, arguments={"x-dead-letter-exchange": exchange, "x-dead-letter-routing-key": "dead"})
    channel.basic_publish("", main, body=b'{"id":"olay-1"}')
    method, _props, body = channel.basic_get(main, auto_ack=False)
    assert body == b'{"id":"olay-1"}'
    channel.basic_nack(method.delivery_tag, requeue=False)
    dead_method, dead_body = None, None
    for _ in range(10):
        dead_method, _props, dead_body = channel.basic_get(dead, auto_ack=False)
        if dead_body is not None:
            break
        connection.process_data_events(time_limit=0.2)
    assert dead_body == b'{"id":"olay-1"}'
    channel.basic_ack(dead_method.delivery_tag)
    channel.basic_publish("", main, body=dead_body)
    replay, _props, replay_body = channel.basic_get(main, auto_ack=True)
    assert replay_body == dead_body
    assert channel.basic_get(main, auto_ack=True) == (None, None, None)
    channel.basic_publish("", main, body=b'{"id":"kirik"}')
    taken, _props, taken_body = channel.basic_get(main, auto_ack=False)
    assert taken_body == b'{"id":"kirik"}'
    connection.close()
    connection, channel = _channel()
    again, _props, again_body = channel.basic_get(main, auto_ack=True)
    assert again_body == b'{"id":"kirik"}'
    connection.close()
