from agent_rr.ingest import load_session
from agent_rr.store import TraceStore


def test_roundtrip(tmp_path, sample_trace_path):
    session = load_session(sample_trace_path)
    store = TraceStore(tmp_path / "traces.db")
    sid = store.save_session(session)
    loaded = store.load_session(sid)
    assert loaded.source == session.source
    assert len(loaded.events) == len(session.events)
    assert loaded.events[0].kind == session.events[0].kind
    store.close()


def test_list_sessions(tmp_path, sample_trace_path):
    session = load_session(sample_trace_path)
    store = TraceStore(tmp_path / "traces.db")
    store.save_session(session)
    store.save_session(session)
    assert len(store.list_sessions()) == 2
    store.close()
