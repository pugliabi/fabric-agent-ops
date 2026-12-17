from agent_ops import resources

IDS = {"WORKSPACE_ID": "ws-1", "DATABASE_ID": "db-1", "SEMANTIC_MODEL_ID": "sm-1", "PIPELINE_ID": "pl-1"}


def test_app_source_is_copied_with_ids_filled_in(tmp_path):
    resources.render_app(tmp_path, IDS)
    config = (tmp_path / "rayfin/rayfin.yml").read_text("utf-8")
    assert "itemId: db-1" in config and "itemId: sm-1" in config and "{{" not in config
    assert "/items/pl-1/jobs" in (tmp_path / "rayfin/functions/src/function_app.ts").read_text("utf-8")


def test_app_source_leaves_jsx_braces_and_build_output_alone(tmp_path):
    resources.render_app(tmp_path, IDS)
    assert "style={{ width" in (tmp_path / "src/charts.tsx").read_text("utf-8")
    assert not (tmp_path / "node_modules").exists() and not (tmp_path / "rayfin/functions/dist").exists()


def test_rendering_again_keeps_installed_packages_and_deployment_state(tmp_path):
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "rayfin").mkdir()
    (tmp_path / "rayfin/.deployments.json").write_text("{}")
    resources.render_app(tmp_path, IDS)
    assert (tmp_path / "node_modules").exists() and (tmp_path / "rayfin/.deployments.json").exists()
