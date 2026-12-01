"""Packaged feature probe exercises real crypto and Word parsing without network."""
import socket


def test_workflow_probe_roundtrips_spanish_with_network_disabled(monkeypatch):
    from desktop.workflow_probe import probe

    def blocked(*args, **kwargs):
        raise AssertionError('Unexpected network access')
    monkeypatch.setattr(socket.socket, 'connect', blocked)
    assert probe() == {'protected_mapping': True, 'word_restoration': True}
