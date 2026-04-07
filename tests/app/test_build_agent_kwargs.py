from __future__ import annotations

import code_agent.app as app_module


def test_build_agent_kwargs_assembles_all_optional_components(make_config, monkeypatch) -> None:
    config = make_config(
        extra_create_kwargs={"temperature": 0.2},
        extra_subagents=["extra-subagent"],
    )
    backend = object()
    store = object()
    checkpointer = object()
    seed_calls: list[tuple[object, object]] = []

    monkeypatch.setattr(app_module, "build_policy_backend", lambda cfg: backend)
    monkeypatch.setattr(app_module, "build_system_prompt", lambda cfg: "SYSTEM")
    monkeypatch.setattr(
        app_module,
        "build_memory_paths",
        lambda cfg: ["/memories/project.md"],
    )
    monkeypatch.setattr(
        app_module,
        "build_middlewares",
        lambda cfg, built_backend: ["middleware", built_backend],
    )
    monkeypatch.setattr(app_module, "build_store", lambda cfg, strict=False: store)
    monkeypatch.setattr(
        app_module,
        "seed_store_memory",
        lambda store_obj, cfg: seed_calls.append((store_obj, cfg)),
    )
    monkeypatch.setattr(app_module, "build_checkpointer", lambda cfg, strict=False: checkpointer)
    monkeypatch.setattr(app_module, "build_builtin_tools", lambda cfg: ["builtin"])
    monkeypatch.setattr(app_module, "load_mcp_tools", lambda cfg, strict=False: ["mcp"])
    monkeypatch.setattr(app_module, "build_extract_memory_tool", lambda cfg: "extract")
    monkeypatch.setattr(app_module, "build_web_search_tool", lambda: "web")
    monkeypatch.setattr(app_module, "build_fetch_url_tool", lambda: "fetch")
    monkeypatch.setattr(app_module, "build_http_request_tool", lambda: "http")
    monkeypatch.setattr(app_module, "load_skills", lambda cfg: ["skill-mount"])
    monkeypatch.setattr(app_module, "build_default_subagents", lambda cfg: ["default-subagent"])

    kwargs = app_module.build_agent_kwargs(config, strict_runtime_imports=True)

    assert kwargs["model"] == "test-model"
    assert kwargs["system_prompt"] == "SYSTEM"
    assert kwargs["backend"] is backend
    assert kwargs["memory"] == ["/memories/project.md"]
    assert kwargs["interrupt_on"] == config.interrupt_on
    assert kwargs["middleware"] == ["middleware", backend]
    assert kwargs["store"] is store
    assert kwargs["checkpointer"] is checkpointer
    assert kwargs["tools"] == ["builtin", "mcp", "extract", "web", "fetch", "http"]
    assert kwargs["skills"] == ["skill-mount"]
    assert kwargs["subagents"] == ["default-subagent", "extra-subagent"]
    assert kwargs["temperature"] == 0.2
    assert seed_calls == [(store, config)]


def test_build_agent_kwargs_omits_empty_optional_components(make_config, monkeypatch) -> None:
    config = make_config(enable_default_subagents=False)
    backend = object()

    monkeypatch.setattr(app_module, "build_policy_backend", lambda cfg: backend)
    monkeypatch.setattr(app_module, "build_system_prompt", lambda cfg: "SYSTEM")
    monkeypatch.setattr(app_module, "build_memory_paths", lambda cfg: [])
    monkeypatch.setattr(
        app_module,
        "build_middlewares",
        lambda cfg, built_backend: [],
    )
    monkeypatch.setattr(app_module, "build_store", lambda cfg, strict=False: None)
    monkeypatch.setattr(app_module, "seed_store_memory", lambda store_obj, cfg: None)
    monkeypatch.setattr(app_module, "build_checkpointer", lambda cfg, strict=False: None)
    monkeypatch.setattr(app_module, "build_builtin_tools", lambda cfg: [])
    monkeypatch.setattr(app_module, "load_mcp_tools", lambda cfg, strict=False: [])
    monkeypatch.setattr(app_module, "build_extract_memory_tool", lambda cfg: None)
    monkeypatch.setattr(app_module, "build_web_search_tool", lambda: None)
    monkeypatch.setattr(app_module, "build_fetch_url_tool", lambda: None)
    monkeypatch.setattr(app_module, "build_http_request_tool", lambda: None)
    monkeypatch.setattr(app_module, "load_skills", lambda cfg: [])
    monkeypatch.setattr(app_module, "build_default_subagents", lambda cfg: [])

    kwargs = app_module.build_agent_kwargs(config)

    assert kwargs["backend"] is backend
    assert kwargs["memory"] == []
    assert "store" not in kwargs
    assert "checkpointer" not in kwargs
    assert "tools" not in kwargs
    assert "skills" not in kwargs
    assert "subagents" not in kwargs
